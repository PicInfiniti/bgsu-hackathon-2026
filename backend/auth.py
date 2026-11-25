"""Local accounts for coaches and players: password hashing, sessions, invites and sharing.

- Passwords are hashed with scrypt (Python standard library, memory-hard), with a random salt per password.
- A session is a random token in an httpOnly, SameSite=Strict cookie; only its SHA-256 hash is stored.
- The ROLE comes from the account, never from what the login page toggle says.
- Emails are stored encrypted (security.seal) and looked up by a hash.
- Too many failed sign-ins for one email or one address are refused for 15 minutes.
"""
import hashlib
import hmac
import json
import re
import secrets
import sqlite3
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

from .security import seal, unseal

COOKIE = 'ff_session'
SESSION_HOURS = 12
ROLES = ('coach', 'player')
TEAM = 'falcons'
SCRYPT = dict(n=2 ** 14, r=8, p=1, maxmem=64 * 1024 * 1024, dklen=32)
MAX_FAILS, WINDOW = 5, 15 * 60
EMAIL_RE = re.compile(r'^[^@\s]{1,64}@[^@\s]{1,190}\.[A-Za-z]{2,}$')
SHARE_KINDS = ('film', 'strategy')

# Demo accounts (synthetic, local only). Their password is in README.md → "Demo accounts".
DEMO_ACCOUNTS = [
    {'email': 'coach.demo@bgsu.edu', 'role': 'coach', 'player_id': None, 'name': 'Demo Coach'},
    {'email': 'jordan.demo@bgsu.edu', 'role': 'player', 'player_id': 'p02', 'name': 'Jordan Ellis'},
    {'email': 'taylor.demo@bgsu.edu', 'role': 'player', 'player_id': 'p06', 'name': 'Taylor Hayes'},
]
DEMO_PASSWORD = 'Falcons-Demo-2026'
# Quick demo sign-in: "demo" / "demo" opens the demo coach or the demo player (Jordan), following the toggle.
# Only for the synthetic demo on this computer: on only when backend/.env has DEMO_LOGIN=1. Remove it before real use.
DEMO_ALIAS = {'coach': 'coach.demo@bgsu.edu', 'player': 'jordan.demo@bgsu.edu'}


def demo_login_enabled():
    import os
    return os.environ.get('DEMO_LOGIN') == '1'


class AuthError(Exception):
    def __init__(self, message, status=401):
        super().__init__(message)
        self.status = status


def now():
    return datetime.now(timezone.utc)


def hash_password(password):
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode('utf-8'), salt=salt, **SCRYPT)
    return f"scrypt${SCRYPT['n']}${salt.hex()}${digest.hex()}"


def verify_password(password, stored):
    try:
        _, n, salt, digest = stored.split('$')
        got = hashlib.scrypt(password.encode('utf-8'), salt=bytes.fromhex(salt), **{**SCRYPT, 'n': int(n)})
    except (ValueError, AttributeError):
        return False
    return hmac.compare_digest(got.hex(), digest)


_DUMMY = None


def email_key(email):
    return hashlib.sha256(email.strip().lower().encode('utf-8')).hexdigest()


def check_password_rules(password):
    if not isinstance(password, str) or not 10 <= len(password) <= 200:
        raise AuthError('Use a password of 10 to 200 characters.', 422)


def check_email(email):
    if not isinstance(email, str) or not EMAIL_RE.match(email.strip()):
        raise AuthError('Enter a valid email address.', 422)
    return email.strip().lower()


class Limiter:
    """Failed sign-ins per key in a sliding 15-minute window (in memory)."""

    def __init__(self):
        self.fails, self.lock = {}, threading.Lock()

    def blocked(self, *keys):
        cutoff = time.monotonic() - WINDOW
        with self.lock:
            for k in keys:
                self.fails[k] = [t for t in self.fails.get(k, []) if t > cutoff]
            return any(len(self.fails[k]) >= MAX_FAILS for k in keys)

    def fail(self, *keys):
        with self.lock:
            for k in keys:
                self.fails.setdefault(k, []).append(time.monotonic())

    def clear(self, *keys):
        with self.lock:
            for k in keys:
                self.fails.pop(k, None)


class Accounts:
    def __init__(self, path):
        self.path = path
        self.limiter = Limiter()
        with self.connect() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, email_key TEXT UNIQUE NOT NULL, email TEXT NOT NULL,
                    name TEXT, password TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('coach','player')), player_id TEXT,
                    team_id TEXT NOT NULL, created_at TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1);
                CREATE TABLE IF NOT EXISTS sessions (token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL, expires_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS invites (code TEXT PRIMARY KEY, team_id TEXT NOT NULL, player_id TEXT, created_by INTEGER,
                    created_at TEXT NOT NULL, expires_at TEXT NOT NULL, revoked INTEGER NOT NULL DEFAULT 0, used_by INTEGER);
                CREATE TABLE IF NOT EXISTS shares (kind TEXT NOT NULL, item_id TEXT NOT NULL, audience TEXT NOT NULL, updated_at TEXT NOT NULL,
                    PRIMARY KEY(kind, item_id));
                CREATE TABLE IF NOT EXISTS player_notes (id INTEGER PRIMARY KEY, player_id TEXT NOT NULL, body TEXT NOT NULL, updated_at TEXT NOT NULL);
            ''')

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    # --- accounts -------------------------------------------------------
    def create_user(self, email, password, role, player_id=None, name=None, team_id=TEAM):
        email = check_email(email)
        check_password_rules(password)
        if role not in ROLES:
            raise AuthError('Unknown role.', 422)
        try:
            with self.connect() as db:
                cur = db.execute('INSERT INTO users (email_key,email,name,password,role,player_id,team_id,created_at) VALUES (?,?,?,?,?,?,?,?)',
                                 (email_key(email), seal(email), seal(name or ''), hash_password(password), role, player_id, team_id, now().isoformat()))
                return cur.lastrowid
        except sqlite3.IntegrityError:
            raise AuthError('An account with this email already exists.', 409) from None

    def seed_demo(self):
        with self.connect() as db:
            if db.execute('SELECT COUNT(*) FROM users').fetchone()[0]:
                return 0
        for a in DEMO_ACCOUNTS:
            self.create_user(a['email'], DEMO_PASSWORD, a['role'], a['player_id'], a['name'])
        return len(DEMO_ACCOUNTS)

    def _public(self, row):
        return {'id': row['id'], 'email': unseal(row['email']), 'name': unseal(row['name'] or '') or None, 'role': row['role'],
                'player_id': row['player_id'], 'team_id': row['team_id'], 'active': bool(row['active'])}

    def login(self, email, password, wanted_role=None, address='local'):
        if not isinstance(email, str) or not isinstance(password, str):
            raise AuthError('Enter your email and password.', 422)
        demo = demo_login_enabled() and email.strip().lower() == 'demo' and password == 'demo'
        if demo:
            email = DEMO_ALIAS['player' if wanted_role == 'player' else 'coach']
        key = email_key(email)
        if self.limiter.blocked('e:' + key, 'a:' + address):
            raise AuthError('Too many attempts. Wait 15 minutes and try again.', 429)
        with self.connect() as db:
            row = db.execute('SELECT * FROM users WHERE email_key = ? AND active = 1', (key,)).fetchone()
        global _DUMMY
        if row is None:
            _DUMMY = _DUMMY or hash_password(secrets.token_hex(8))
            verify_password(password, _DUMMY)  # same work either way, so timing does not reveal accounts
            ok = False
        else:
            ok = demo or verify_password(password, row['password'])
        if not ok:
            self.limiter.fail('e:' + key, 'a:' + address)
            raise AuthError('Email or password is not correct.', 401)
        self.limiter.clear('e:' + key)
        if wanted_role in ROLES and wanted_role != row['role']:
            raise AuthError(f"This account is a {row['role']} account. Choose \"I'm a {row['role'].capitalize()}\" to sign in.", 403)
        token = secrets.token_urlsafe(32)
        with self.connect() as db:
            db.execute('DELETE FROM sessions WHERE expires_at < ?', (now().isoformat(),))
            db.execute('INSERT INTO sessions VALUES (?,?,?)', (hashlib.sha256(token.encode()).hexdigest(), row['id'], (now() + timedelta(hours=SESSION_HOURS)).isoformat()))
        return token, self._public(row)

    def user_for(self, token):
        if not token or len(token) > 100:
            return None
        with self.connect() as db:
            row = db.execute('SELECT u.*, s.expires_at FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.token_hash = ? AND u.active = 1',
                             (hashlib.sha256(token.encode()).hexdigest(),)).fetchone()
        if row is None or row['expires_at'] < now().isoformat():
            return None
        return self._public(row)

    def logout(self, token):
        if token:
            with self.connect() as db:
                db.execute('DELETE FROM sessions WHERE token_hash = ?', (hashlib.sha256(token.encode()).hexdigest(),))

    def accounts(self, team_id=TEAM):
        with self.connect() as db:
            return [self._public(r) for r in db.execute('SELECT * FROM users WHERE team_id = ? ORDER BY role, id', (team_id,))]

    def link_player(self, user_id, player_id, roster_ids):
        if player_id is not None and player_id not in roster_ids:
            raise AuthError('Choose a player from the roster.', 422)
        with self.connect() as db:
            row = db.execute('SELECT role FROM users WHERE id = ?', (user_id,)).fetchone()
            if row is None:
                raise AuthError('Account not found.', 404)
            if row['role'] != 'player':
                raise AuthError('Only player accounts are linked to a roster player.', 422)
            if player_id and db.execute('SELECT 1 FROM users WHERE player_id = ? AND id != ?', (player_id, user_id)).fetchone():
                raise AuthError('Another account is already linked to this player.', 409)
            db.execute('UPDATE users SET player_id = ? WHERE id = ?', (player_id, user_id))
            db.execute('DELETE FROM sessions WHERE user_id = ?', (user_id,))  # sign them in again with the new link

    # --- invites --------------------------------------------------------
    def create_invite(self, coach_id, player_id=None, roster_ids=(), days=14):
        if player_id is not None and player_id not in roster_ids:
            raise AuthError('Choose a player from the roster.', 422)
        alphabet = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
        code = 'FALCON-' + ''.join(secrets.choice(alphabet) for _ in range(6))
        with self.connect() as db:
            db.execute('INSERT INTO invites (code,team_id,player_id,created_by,created_at,expires_at) VALUES (?,?,?,?,?,?)',
                       (code, TEAM, player_id, coach_id, now().isoformat(), (now() + timedelta(days=days)).isoformat()))
        return self.invite(code)

    def invite(self, code):
        with self.connect() as db:
            row = db.execute('SELECT * FROM invites WHERE code = ?', (code,)).fetchone()
        if row is None:
            raise AuthError('Invite not found.', 404)
        state = 'revoked' if row['revoked'] else 'used' if row['used_by'] else 'expired' if row['expires_at'] < now().isoformat() else 'open'
        return {'code': row['code'], 'player_id': row['player_id'], 'created_at': row['created_at'], 'expires_at': row['expires_at'], 'state': state}

    def invites(self):
        with self.connect() as db:
            codes = [r[0] for r in db.execute('SELECT code FROM invites WHERE team_id = ? ORDER BY created_at DESC', (TEAM,))]
        return [self.invite(c) for c in codes]

    def revoke_invite(self, code):
        self.invite(code)
        with self.connect() as db:
            db.execute('UPDATE invites SET revoked = 1 WHERE code = ?', (code,))
        return self.invite(code)

    def join(self, code, email, password, name=None, address='local'):
        if self.limiter.blocked('a:' + address):
            raise AuthError('Too many attempts. Wait 15 minutes and try again.', 429)
        code = (code or '').strip().upper() if isinstance(code, str) else ''
        try:
            invite = self.invite(code)
        except AuthError:
            self.limiter.fail('a:' + address)
            raise AuthError('This invite code is not valid. Ask your coach for a new one.', 404) from None
        if invite['state'] != 'open':
            raise AuthError(f"This invite code is {invite['state']}. Ask your coach for a new one.", 410)
        if invite['player_id']:
            with self.connect() as db:
                if db.execute('SELECT 1 FROM users WHERE player_id = ?', (invite['player_id'],)).fetchone():
                    raise AuthError('This player already has an account. Ask your coach for help.', 409)
        user_id = self.create_user(email, password, 'player', invite['player_id'], name)
        with self.connect() as db:
            db.execute('UPDATE invites SET used_by = ? WHERE code = ?', (user_id, code))
        return user_id

    # --- sharing --------------------------------------------------------
    def set_share(self, kind, item_id, audience, roster_ids):
        if kind not in SHARE_KINDS:
            raise AuthError('Unknown item type.', 422)
        if audience in (None, 'none', []):
            with self.connect() as db:
                db.execute('DELETE FROM shares WHERE kind = ? AND item_id = ?', (kind, str(item_id)))
            return None
        if audience != 'team':
            if not isinstance(audience, list) or not audience or any(p not in roster_ids for p in audience):
                raise AuthError('Share with the whole team or with players from the roster.', 422)
            audience = sorted(set(audience))
        with self.connect() as db:
            db.execute('INSERT OR REPLACE INTO shares VALUES (?,?,?,?)', (kind, str(item_id), json.dumps(audience), now().isoformat()))
        return audience

    def shares(self, kind):
        with self.connect() as db:
            return {r['item_id']: json.loads(r['audience']) for r in db.execute('SELECT * FROM shares WHERE kind = ?', (kind,))}

    def shared_with(self, kind, player_id):
        return {item for item, aud in self.shares(kind).items() if aud == 'team' or player_id in aud}

    # --- a player's own notes (encrypted) --------------------------------
    def notes(self, player_id):
        with self.connect() as db:
            return [{'id': r['id'], 'body': unseal(r['body']), 'updated_at': r['updated_at']}
                    for r in db.execute('SELECT * FROM player_notes WHERE player_id = ? ORDER BY updated_at DESC', (player_id,))]

    def save_note(self, player_id, body, note_id=None):
        if not isinstance(body, str) or not body.strip() or len(body) > 5000:
            raise AuthError('Write a note of up to 5000 characters.', 422)
        with self.connect() as db:
            if note_id is None:
                note_id = db.execute('INSERT INTO player_notes (player_id, body, updated_at) VALUES (?,?,?)', (player_id, seal(body.strip()), now().isoformat())).lastrowid
            elif not db.execute('UPDATE player_notes SET body = ?, updated_at = ? WHERE id = ? AND player_id = ?', (seal(body.strip()), now().isoformat(), note_id, player_id)).rowcount:
                raise AuthError('Note not found.', 404)
        return next(n for n in self.notes(player_id) if n['id'] == note_id)

    def delete_note(self, player_id, note_id):
        with self.connect() as db:
            if not db.execute('DELETE FROM player_notes WHERE id = ? AND player_id = ?', (note_id, player_id)).rowcount:
                raise AuthError('Note not found.', 404)
