"""Privacy protections for player data.

1. Encryption at rest: player names, notes, quotes and meeting records are stored encrypted
   (Fernet = AES-128-CBC + HMAC-SHA256) when DATA_ENCRYPTION_KEY is set in backend/.env.
   Values are marked "enc:v1:", so older plain rows stay readable until they are migrated
   (scripts/encrypt_existing_data.py).
2. Pseudonymization: before anything is sent to Aivana, player names, nicknames and jersey
   numbers are replaced with codes (P02a, P02b …); the answer is mapped back in code.
3. Private mode: when on (the default), the backend makes no Aivana calls at all.
"""
import json
import os
import re

PREFIX = 'enc:v1:'
_fernet = None
_fernet_key = None


def _cipher():
    """The Fernet cipher for DATA_ENCRYPTION_KEY, or None when no key is configured."""
    global _fernet, _fernet_key
    key = os.environ.get('DATA_ENCRYPTION_KEY', '').strip()
    if not key:
        return None
    if key != _fernet_key:
        from cryptography.fernet import Fernet
        _fernet, _fernet_key = Fernet(key.encode()), key
    return _fernet


def encryption_enabled():
    return _cipher() is not None


def seal(text):
    """Encrypt a text value for storage. None stays None. Without a key, text is stored as is."""
    if text is None:
        return None
    cipher = _cipher()
    if cipher is None or (isinstance(text, str) and text.startswith(PREFIX)):
        return text
    return PREFIX + cipher.encrypt(str(text).encode('utf-8')).decode('ascii')


def unseal(value):
    """Decrypt a stored value. Plain (older) values are returned unchanged."""
    if not isinstance(value, str) or not value.startswith(PREFIX):
        return value
    cipher = _cipher()
    if cipher is None:
        raise RuntimeError('This data is encrypted. Set DATA_ENCRYPTION_KEY in backend/.env to read it.')
    from cryptography.fernet import InvalidToken
    try:
        return cipher.decrypt(value[len(PREFIX):].encode('ascii')).decode('utf-8')
    except InvalidToken:
        raise RuntimeError('DATA_ENCRYPTION_KEY does not match the stored data.') from None


def dump(obj):
    """json.dumps + encryption, for JSON columns."""
    return seal(json.dumps(obj))


def load(value):
    """Decryption + json.loads, for JSON columns."""
    return json.loads(unseal(value))


# ---------------- Private mode ----------------
_private = {'on': True}


def set_private_mode(on):
    _private['on'] = bool(on)


def private_mode():
    return _private['on']


# ---------------- Pseudonymization before AI ----------------
class Pseudonymizer:
    """Replaces every player name, first/last name, nickname and jersey reference with a code,
    and maps codes back afterwards. Each exact spelling gets its own code, so mapping back
    restores the coach's original words (and quotes still match the note)."""

    def __init__(self, players):
        self.players = [p for p in players if p.get('name')]
        self.to_code, self.to_text, self.counter = {}, {}, {}
        terms = []
        for p in self.players:
            parts = p['name'].split()
            names = {p['name'], *parts}
            if p.get('nickname'):
                names.add(p['nickname'])
            for n in names:
                if len(n) >= 2:
                    terms.append((n, p))
        terms.sort(key=lambda t: -len(t[0]))  # longest first: "Jordan Ellis" before "Jordan"
        self.name_re = re.compile(r'\b(' + '|'.join(re.escape(t[0]) for t in terms) + r')\b', re.IGNORECASE) if terms else None
        owners = {}
        for n, p in terms:
            owners.setdefault(n.casefold(), {})[p['id']] = p
        # A name shared by two players (e.g. two "Jordan"s) gets a neutral code, so the model cannot pick one.
        self.owner = {k: (next(iter(v.values())) if len(v) == 1 else None) for k, v in owners.items()}
        self.by_number = {str(p['number']): p for p in self.players if p.get('number') is not None}
        self.jersey_re = re.compile(r'(#\s?|\bnumber\s|\bno\.\s?)(\d{1,2})\b', re.IGNORECASE)

    def _code(self, surface, player):
        if surface not in self.to_code:
            pid = player['id'].upper() if player else 'NAME'
            n = self.counter.get(pid, 0)
            self.counter[pid] = n + 1
            code = f'{pid}{chr(ord("a") + n % 26)}{"" if n < 26 else n // 26}'
            self.to_code[surface], self.to_text[code] = code, surface
        return self.to_code[surface]

    def mask_text(self, text):
        if not isinstance(text, str) or not text:
            return text
        if self.name_re:
            text = self.name_re.sub(lambda m: self._code(m.group(0), self.owner[m.group(0).casefold()]), text)

        def jersey(m):
            p = self.by_number.get(m.group(2))
            return self._code(m.group(0), p) if p else m.group(0)
        return self.jersey_re.sub(jersey, text)

    def mask(self, obj):
        """Mask a request body. Roster entries lose their name, nickname and number."""
        if isinstance(obj, dict):
            out = {}
            for k, v in obj.items():
                if k in ('nickname', 'number') and ('position' in obj or 'player_id' in obj or 'id' in obj):
                    continue  # identifying roster fields are not needed by the model
                out[k] = self.mask(v)
            return out
        if isinstance(obj, list):
            return [self.mask(v) for v in obj]
        if isinstance(obj, str):
            return self.mask_text(obj)
        return obj

    def unmask_text(self, text):
        if not self.to_text or not isinstance(text, str):
            return text
        pattern = re.compile(r'\b(' + '|'.join(re.escape(c) for c in sorted(self.to_text, key=len, reverse=True)) + r')\b')
        return pattern.sub(lambda m: self.to_text[m.group(0)], text)

    def unmask_json_text(self, text):
        """Map codes back inside raw JSON text (values are JSON-escaped)."""
        if not self.to_text:
            return text
        pattern = re.compile(r'\b(' + '|'.join(re.escape(c) for c in sorted(self.to_text, key=len, reverse=True)) + r')\b')
        return pattern.sub(lambda m: json.dumps(self.to_text[m.group(0)], ensure_ascii=False)[1:-1], text)

    def guidance(self):
        return ('Player names are replaced by codes such as P02a; treat each code as that player\'s name and copy codes exactly. '
                'The roster lists each player_id with its codes.')

    def roster_codes(self):
        codes = {}
        for surface, code in self.to_code.items():
            if re.match(r'P\d\d', code):
                codes.setdefault(code[:3].lower(), []).append(code)
        return codes
