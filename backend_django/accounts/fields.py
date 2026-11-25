"""EncryptedTextField: stores text encrypted with DATA_ENCRYPTION_KEY (Fernet), in the SAME format as the
FastAPI app ("enc:v1:..."), so data moved from it stays readable. It reuses backend/security.py."""
from django.db import models

from backend.security import seal, unseal


class EncryptedTextField(models.TextField):
    description = 'Text encrypted at rest with DATA_ENCRYPTION_KEY'

    def from_db_value(self, value, expression, connection):
        return unseal(value)

    def to_python(self, value):
        return unseal(value) if isinstance(value, str) else value

    def get_prep_value(self, value):
        value = super().get_prep_value(value)
        return seal(value) if value not in (None, '') else value


class EncryptedJSONField(models.TextField):
    """JSON stored as encrypted text (same format as the FastAPI version's dump()/load())."""
    description = 'JSON encrypted at rest with DATA_ENCRYPTION_KEY'

    def from_db_value(self, value, expression, connection):
        from backend.security import load
        return None if value is None else load(value)

    def to_python(self, value):
        from backend.security import load
        return load(value) if isinstance(value, str) else value

    def get_prep_value(self, value):
        from backend.security import dump
        return None if value is None else dump(value)
