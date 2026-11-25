"""Team chat for coaches and players, like WhatsApp/Telegram groups.

Rules (enforced here, on the server):
- You only see a chat, and its messages, while you are a member. That includes coaches.
- New group members see messages from when they joined, not older history.
- Anyone can start a 1-on-1 chat with someone on the team (unless that person blocked them).
- Whoever creates a group is its owner and can add or remove people. Anyone can leave.
- You can delete your own messages, block someone, and report a message to the coaches.
- Messages are encrypted at rest (DATA_ENCRYPTION_KEY) and are never sent to Aivana or any AI.
"""
import json
from datetime import datetime, timezone

from .security import seal, unseal

MAX_TEXT = 2000
MAX_GROUP = 60


class ChatError(Exception):
    def __init__(self, message, status=422):
        super().__init__(message)
        self.status = status


def stamp():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


class Chat:
    def __init__(self, accounts):
        self.accounts = accounts
        with accounts.connect() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS chats (id INTEGER PRIMARY KEY, kind TEXT NOT NULL CHECK(kind IN ('direct','group')),
                    name TEXT, direct_key TEXT UNIQUE, created_by INTEGER NOT NULL, created_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS chat_members (chat_id INTEGER NOT NULL, user_id INTEGER NOT NULL, owner INTEGER NOT NULL DEFAULT 0,
                    since_message INTEGER NOT NULL DEFAULT 0, last_read INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (chat_id, user_id));
                CREATE TABLE IF NOT EXISTS chat_messages (id INTEGER PRIMARY KEY, chat_id INTEGER NOT NULL, user_id INTEGER NOT NULL,
                    body TEXT NOT NULL, created_at TEXT NOT NULL, deleted INTEGER NOT NULL DEFAULT 0, attachment TEXT);
                CREATE TABLE IF NOT EXISTS chat_blocks (user_id INTEGER NOT NULL, blocked_id INTEGER NOT NULL, PRIMARY KEY (user_id, blocked_id));
                CREATE TABLE IF NOT EXISTS chat_reports (id INTEGER PRIMARY KEY, message_id INTEGER NOT NULL, reporter INTEGER NOT NULL,
                    reason TEXT, created_at TEXT NOT NULL, resolved INTEGER NOT NULL DEFAULT 0);
                CREATE INDEX IF NOT EXISTS chat_messages_by_chat ON chat_messages (chat_id, id);
            ''')
            columns = {r[1] for r in db.execute('PRAGMA table_info(chat_messages)')}
            if 'system' not in columns:  # call lines ("Video call · 3 min") are system lines, not anyone's words
                db.execute('ALTER TABLE chat_messages ADD COLUMN system INTEGER NOT NULL DEFAULT 0')

    # --- people ----------------------------------------------------------
    def people(self, me):
        """Everyone on the team you can message: name and role only (no emails)."""
        blocked = self.blocked_ids(me['id'])
        return [{'id': a['id'], 'name': a['name'] or 'Team member', 'role': a['role'], 'blocked': a['id'] in blocked}
                for a in self.accounts.accounts(me['team_id']) if a['active'] and a['id'] != me['id']]

    def _team_ids(self, me):
        return {a['id'] for a in self.accounts.accounts(me['team_id']) if a['active']}

    def blocked_ids(self, user_id):
        with self.accounts.connect() as db:
            return {r[0] for r in db.execute('SELECT blocked_id FROM chat_blocks WHERE user_id = ?', (user_id,))}

    def _blocks_between(self, db, a, b):
        return db.execute('SELECT 1 FROM chat_blocks WHERE (user_id = ? AND blocked_id = ?) OR (user_id = ? AND blocked_id = ?)', (a, b, b, a)).fetchone() is not None

    def block(self, me, other_id, on=True):
        if other_id == me['id'] or other_id not in self._team_ids(me):
            raise ChatError('Choose someone on your team.', 404)
        with self.accounts.connect() as db:
            if on:
                db.execute('INSERT OR IGNORE INTO chat_blocks VALUES (?, ?)', (me['id'], other_id))
            else:
                db.execute('DELETE FROM chat_blocks WHERE user_id = ? AND blocked_id = ?', (me['id'], other_id))

    # --- chats -----------------------------------------------------------
    def _membership(self, db, chat_id, user_id):
        row = db.execute('SELECT * FROM chat_members WHERE chat_id = ? AND user_id = ?', (chat_id, user_id)).fetchone()
        if row is None:
            raise ChatError('You are not in this chat.', 403)  # members only, coaches included
        return row

    def _last_id(self, db):
        return db.execute('SELECT COALESCE(MAX(id), 0) FROM chat_messages').fetchone()[0]

    def open_direct(self, me, other_id):
        if other_id == me['id'] or other_id not in self._team_ids(me):
            raise ChatError('Choose someone on your team.', 404)
        key = f"{min(me['id'], other_id)}:{max(me['id'], other_id)}"
        with self.accounts.connect() as db:
            if self._blocks_between(db, me['id'], other_id):
                raise ChatError('You can\'t message this person.', 403)
            row = db.execute('SELECT id FROM chats WHERE direct_key = ?', (key,)).fetchone()
            if row:
                return self.summary(me, row[0])
            chat_id = db.execute('INSERT INTO chats (kind, direct_key, created_by, created_at) VALUES (?,?,?,?)', ('direct', key, me['id'], stamp())).lastrowid
            db.executemany('INSERT INTO chat_members (chat_id, user_id) VALUES (?, ?)', [(chat_id, me['id']), (chat_id, other_id)])
        return self.summary(me, chat_id)

    def create_group(self, me, name, member_ids):
        name = name.strip() if isinstance(name, str) else ''
        if not 1 <= len(name) <= 60:
            raise ChatError('Give the group a name (up to 60 characters).')
        team = self._team_ids(me)
        members = {m for m in member_ids or [] if isinstance(m, int)} - {me['id']}
        if not members or not members <= team or len(members) + 1 > MAX_GROUP:
            raise ChatError(f'Choose 1 to {MAX_GROUP - 1} people from your team.')
        with self.accounts.connect() as db:
            chat_id = db.execute('INSERT INTO chats (kind, name, created_by, created_at) VALUES (?,?,?,?)', ('group', seal(name), me['id'], stamp())).lastrowid
            db.execute('INSERT INTO chat_members (chat_id, user_id, owner) VALUES (?, ?, 1)', (chat_id, me['id']))
            db.executemany('INSERT INTO chat_members (chat_id, user_id) VALUES (?, ?)', [(chat_id, m) for m in sorted(members)])
        return self.summary(me, chat_id)

    def add_members(self, me, chat_id, member_ids):
        team = self._team_ids(me)
        with self.accounts.connect() as db:
            mine = self._membership(db, chat_id, me['id'])
            chat = db.execute('SELECT kind FROM chats WHERE id = ?', (chat_id,)).fetchone()
            if chat['kind'] != 'group' or not mine['owner']:
                raise ChatError('Only the group owner can add people.', 403)
            new = {m for m in member_ids or [] if isinstance(m, int)} & team
            if not new:
                raise ChatError('Choose people from your team.')
            since = self._last_id(db)  # they see messages from now on, not the old history
            db.executemany('INSERT OR IGNORE INTO chat_members (chat_id, user_id, since_message, last_read) VALUES (?, ?, ?, ?)',
                           [(chat_id, m, since, since) for m in sorted(new)])
        return self.summary(me, chat_id)

    def rename(self, me, chat_id, name):
        name = name.strip() if isinstance(name, str) else ''
        if not 1 <= len(name) <= 60:
            raise ChatError('Give the group a name (up to 60 characters).')
        with self.accounts.connect() as db:
            mine = self._membership(db, chat_id, me['id'])
            chat = db.execute('SELECT kind FROM chats WHERE id = ?', (chat_id,)).fetchone()
            if chat['kind'] != 'group' or not mine['owner']:
                raise ChatError('Only the group owner can rename it.', 403)
            db.execute('UPDATE chats SET name = ? WHERE id = ?', (seal(name), chat_id))
        return self.summary(me, chat_id)

    def member_ids(self, chat_id):
        with self.accounts.connect() as db:
            return [r[0] for r in db.execute('SELECT user_id FROM chat_members WHERE chat_id = ?', (chat_id,))]

    def is_member(self, chat_id, user_id):
        with self.accounts.connect() as db:
            return db.execute('SELECT 1 FROM chat_members WHERE chat_id = ? AND user_id = ?', (chat_id, user_id)).fetchone() is not None

    def remove_member(self, me, chat_id, user_id):
        with self.accounts.connect() as db:
            mine = self._membership(db, chat_id, me['id'])
            chat = db.execute('SELECT kind FROM chats WHERE id = ?', (chat_id,)).fetchone()
            leaving = user_id == me['id']
            if chat['kind'] != 'group':
                raise ChatError('You can\'t leave a 1-on-1 chat. Block the person instead.', 422)
            if not leaving and not mine['owner']:
                raise ChatError('Only the group owner can remove people.', 403)
            db.execute('DELETE FROM chat_members WHERE chat_id = ? AND user_id = ?', (chat_id, user_id))
            if leaving and mine['owner']:  # hand the group to the longest-standing member
                nxt = db.execute('SELECT user_id FROM chat_members WHERE chat_id = ? ORDER BY since_message, user_id LIMIT 1', (chat_id,)).fetchone()
                if nxt:
                    db.execute('UPDATE chat_members SET owner = 1 WHERE chat_id = ? AND user_id = ?', (chat_id, nxt[0]))

    def _names(self, me):
        return {a['id']: (a['name'] or 'Team member', a['role']) for a in self.accounts.accounts(me['team_id'])}

    def summary(self, me, chat_id, names=None):
        names = names or self._names(me)
        with self.accounts.connect() as db:
            mine = self._membership(db, chat_id, me['id'])
            chat = db.execute('SELECT * FROM chats WHERE id = ?', (chat_id,)).fetchone()
            members = db.execute('SELECT user_id, owner FROM chat_members WHERE chat_id = ? ORDER BY owner DESC, user_id', (chat_id,)).fetchall()
            last = db.execute('SELECT * FROM chat_messages WHERE chat_id = ? AND id > ? ORDER BY id DESC LIMIT 1', (chat_id, mine['since_message'])).fetchone()
            unread = db.execute('SELECT COUNT(*) FROM chat_messages WHERE chat_id = ? AND id > ? AND user_id != ? AND deleted = 0',
                                (chat_id, max(mine['last_read'], mine['since_message']), me['id'])).fetchone()[0]
        people = [{'id': m['user_id'], 'name': names.get(m['user_id'], ('Former member', 'player'))[0], 'role': names.get(m['user_id'], ('', 'player'))[1], 'owner': bool(m['owner'])} for m in members]
        other = next((p for p in people if p['id'] != me['id']), None)
        title = unseal(chat['name']) if chat['kind'] == 'group' else (other['name'] if other else 'Chat')
        preview = None
        if last:
            att = None if last['deleted'] or not last['attachment'] else json.loads(unseal(last['attachment']))
            text = 'Message deleted' if last['deleted'] else (unseal(last['body']) or (f"Shared: {att['title']}" if att else ''))
            preview = {'text': text[:80], 'at': last['created_at'],
                       'mine': last['user_id'] == me['id']}
        return {'id': chat_id, 'kind': chat['kind'], 'title': title, 'members': people, 'owner': bool(mine['owner']),
                'unread': unread, 'last': preview}

    def chats(self, me):
        names = self._names(me)
        with self.accounts.connect() as db:
            ids = [r[0] for r in db.execute('SELECT chat_id FROM chat_members WHERE user_id = ?', (me['id'],))]
        out = [self.summary(me, c, names) for c in ids]
        return sorted(out, key=lambda c: (c['last'] or {}).get('at') or '', reverse=True)

    # --- messages --------------------------------------------------------
    def messages(self, me, chat_id, after=0, limit=200):
        names = self._names(me)
        blocked = self.blocked_ids(me['id'])
        with self.accounts.connect() as db:
            mine = self._membership(db, chat_id, me['id'])
            rows = db.execute('SELECT * FROM chat_messages WHERE chat_id = ? AND id > ? ORDER BY id DESC LIMIT ?',
                              (chat_id, max(int(after or 0), mine['since_message']), limit)).fetchall()
            if rows:
                db.execute('UPDATE chat_members SET last_read = MAX(last_read, ?) WHERE chat_id = ? AND user_id = ?', (rows[0]['id'], chat_id, me['id']))
        out = []
        for r in reversed(rows):
            if r['user_id'] in blocked:
                continue
            out.append({'system': bool(r['system']), 'id': r['id'], 'author': {'id': r['user_id'], 'name': names.get(r['user_id'], ('Former member', ''))[0]},
                        'mine': r['user_id'] == me['id'], 'deleted': bool(r['deleted']),
                        'text': None if r['deleted'] else unseal(r['body']), 'at': r['created_at'],
                        'attachment': None if r['deleted'] or not r['attachment'] else json.loads(unseal(r['attachment']))})
        return out

    def send(self, me, chat_id, text, attachment=None):
        """attachment: {'kind': 'film'|'strategy', 'id', 'title'}, already checked by the caller: the sender may open it."""
        text = text.strip() if isinstance(text, str) else ''
        if len(text) > MAX_TEXT or (not text and not attachment):
            raise ChatError(f'Write a message of up to {MAX_TEXT} characters.')
        with self.accounts.connect() as db:
            self._membership(db, chat_id, me['id'])
            chat = db.execute('SELECT kind FROM chats WHERE id = ?', (chat_id,)).fetchone()
            if chat['kind'] == 'direct':
                other = db.execute('SELECT user_id FROM chat_members WHERE chat_id = ? AND user_id != ?', (chat_id, me['id'])).fetchone()
                if other and self._blocks_between(db, me['id'], other[0]):
                    raise ChatError('You can\'t message this person.', 403)
            msg_id = db.execute('INSERT INTO chat_messages (chat_id, user_id, body, created_at, attachment) VALUES (?,?,?,?,?)',
                                (chat_id, me['id'], seal(text), stamp(), seal(json.dumps(attachment)) if attachment else None)).lastrowid
            db.execute('UPDATE chat_members SET last_read = ? WHERE chat_id = ? AND user_id = ?', (msg_id, chat_id, me['id']))
        return msg_id

    def system_line(self, chat_id, user_id, text):
        """A call line such as "Video call · 3 min" or "Missed voice call" (no call content is ever stored)."""
        with self.accounts.connect() as db:
            return db.execute('INSERT INTO chat_messages (chat_id, user_id, body, created_at, system) VALUES (?,?,?,?,1)',
                              (chat_id, user_id, seal(text), stamp())).lastrowid

    def delete(self, me, message_id):
        with self.accounts.connect() as db:
            row = db.execute('SELECT chat_id, user_id, system FROM chat_messages WHERE id = ?', (message_id,)).fetchone()
            if row is None:
                raise ChatError('Message not found.', 404)
            self._membership(db, row['chat_id'], me['id'])
            if row['user_id'] != me['id'] or row['system']:
                raise ChatError('You can only delete your own messages.', 403)
            db.execute("UPDATE chat_messages SET deleted = 1, body = '', attachment = NULL WHERE id = ?", (message_id,))  # the text is gone, not hidden

    def report(self, me, message_id, reason=''):
        with self.accounts.connect() as db:
            row = db.execute('SELECT chat_id FROM chat_messages WHERE id = ?', (message_id,)).fetchone()
            if row is None:
                raise ChatError('Message not found.', 404)
            self._membership(db, row['chat_id'], me['id'])
            db.execute('INSERT INTO chat_reports (message_id, reporter, reason, created_at) VALUES (?,?,?,?)',
                       (message_id, me['id'], seal((reason or '')[:300]), stamp()))

    def reports(self, me):
        """Coaches see messages that someone chose to report (only those), to follow up in person."""
        names = self._names(me)
        with self.accounts.connect() as db:
            rows = db.execute('''SELECT r.id, r.reason, r.created_at, r.reporter, m.user_id, m.body, m.deleted FROM chat_reports r
                                 JOIN chat_messages m ON m.id = r.message_id WHERE r.resolved = 0 ORDER BY r.id DESC''').fetchall()
        return [{'id': r['id'], 'reported_by': names.get(r['reporter'], ('?',))[0], 'author': names.get(r['user_id'], ('?',))[0],
                 'text': 'Message deleted' if r['deleted'] else unseal(r['body']), 'reason': unseal(r['reason'] or ''), 'at': r['created_at']} for r in rows]

    def resolve_report(self, report_id):
        with self.accounts.connect() as db:
            db.execute('UPDATE chat_reports SET resolved = 1 WHERE id = ?', (report_id,))


def seed_demo(chat, accounts):
    """Synthetic demo chats: the "Wide Receivers" group (coach, Jordan, Taylor) and coach <-> Jordan. Only on an empty chat table."""
    with accounts.connect() as db:
        if db.execute('SELECT COUNT(*) FROM chats').fetchone()[0]:
            return 0
    people = {a['email']: a for a in accounts.accounts()}
    coach, jordan, taylor = (people.get(e) for e in ('coach.demo@bgsu.edu', 'jordan.demo@bgsu.edu', 'taylor.demo@bgsu.edu'))
    if not (coach and jordan and taylor):
        return 0
    group = chat.create_group(coach, 'Wide Receivers', [jordan['id'], taylor['id']])
    chat.send(coach, group['id'], 'Film at 3:30 today. Bring your notebooks.')
    chat.send(jordan, group['id'], 'Got it, Coach. See you there.')
    chat.send(taylor, group['id'], 'On my way after class.')
    direct = chat.open_direct(coach, jordan['id'])
    chat.send(coach, direct['id'], 'Nice work on the slant timing yesterday. Keep it up.')
    return 2
