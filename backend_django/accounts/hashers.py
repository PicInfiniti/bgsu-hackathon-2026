"""Reads passwords imported from the FastAPI version ("scrypt$n$salt$hex"), so people can keep signing in.
Django re-saves each one as Argon2 the first time that person signs in (this hasher is not the preferred one)."""
import hashlib
import hmac

from django.contrib.auth.hashers import BasePasswordHasher


class FastApiScryptHasher(BasePasswordHasher):
    algorithm = 'ffscrypt'

    def verify(self, password, encoded):
        try:
            _, _, n, salt, digest = encoded.split('$')
            got = hashlib.scrypt(password.encode('utf-8'), salt=bytes.fromhex(salt), n=int(n), r=8, p=1, maxmem=64 * 1024 * 1024, dklen=32)
        except (ValueError, TypeError):
            return False
        return hmac.compare_digest(got.hex(), digest)

    def encode(self, password, salt):
        raise NotImplementedError('Only used to read imported passwords; new passwords use Argon2.')

    def decode(self, encoded):
        _, _, n, salt, digest = encoded.split('$')
        return {'algorithm': self.algorithm, 'hash': digest, 'salt': salt, 'n': int(n)}

    def safe_summary(self, encoded):
        return {'algorithm': self.algorithm, 'note': 'imported; becomes Argon2 at next sign-in'}

    def must_update(self, encoded):
        return True
