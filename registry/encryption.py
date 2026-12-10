"""Authenticated field encryption; key must come from the environment."""
import base64
import hashlib
import hmac
import json
from functools import lru_cache
from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import models

@lru_cache(maxsize=4)
def _cipher(key):
    try:
        return Fernet(key)
    except (ValueError, TypeError) as exc:
        raise ImproperlyConfigured('ENCRYPTION_KEY must be a valid Fernet key.') from exc

def cipher():
    key = settings.ENCRYPTION_KEY
    if not key:
        raise ImproperlyConfigured('Set ENCRYPTION_KEY before starting POCA.')
    return _cipher(key)

def encrypt_bytes(value):
    return cipher().encrypt(bytes(value))

def decrypt_bytes(value):
    try:
        return cipher().decrypt(bytes(value))
    except InvalidToken as exc:
        raise ImproperlyConfigured('Encrypted data could not be authenticated. Check the original ENCRYPTION_KEY.') from exc

def encrypt_text(value):
    return encrypt_bytes(value.encode('utf-8')).decode('ascii')

def decrypt_text(value):
    return decrypt_bytes(value.encode('ascii')).decode('utf-8')

def encrypt_json(value):
    return {'encrypted': encrypt_text(json.dumps(value, ensure_ascii=False, allow_nan=False))}

def decrypt_json(value):
    if not isinstance(value, dict) or set(value) != {'encrypted'} or not isinstance(value['encrypted'], str):
        raise ImproperlyConfigured('Invalid encrypted workbook row; check migration status.')
    return json.loads(decrypt_text(value['encrypted']))

def blind_index(domain, value):
    # Domain-separated HMAC key, separate from encryption use. Exact equality only.
    cipher()
    raw = base64.urlsafe_b64decode(settings.ENCRYPTION_KEY)
    subkey = hmac.digest(raw, b'POCA/blind-index/v1', 'sha256')
    return hmac.new(subkey, (domain + '\0' + value).encode('utf-8'), hashlib.sha256).hexdigest()

class EncryptedCharField(models.CharField):
    def get_internal_type(self):
        return 'TextField'
    def get_db_prep_save(self, value, connection):
        if hasattr(value, 'as_sql'):
            raise ValueError('SQL expressions are unsupported for encrypted fields.')
        return None if value is None else encrypt_text(self.to_python(value))
    def from_db_value(self, value, expression, connection):
        return None if value is None else decrypt_text(value)

class EncryptedTextField(models.TextField):
    def get_db_prep_save(self, value, connection):
        if hasattr(value, 'as_sql'):
            raise ValueError('SQL expressions are unsupported for encrypted fields.')
        return None if value is None else encrypt_text(self.to_python(value))
    def from_db_value(self, value, expression, connection):
        return None if value is None else decrypt_text(value)

class EncryptedJSONField(models.JSONField):
    def get_db_prep_save(self, value, connection):
        if hasattr(value, 'as_sql'):
            raise ValueError('SQL expressions are unsupported for encrypted fields.')
        return super().get_db_prep_save(None if value is None else encrypt_json(value), connection)
    def from_db_value(self, value, expression, connection):
        plain = super().from_db_value(value, expression, connection)
        return None if plain is None else decrypt_json(plain)

class EncryptedBinaryField(models.BinaryField):
    def get_db_prep_save(self, value, connection):
        if hasattr(value, 'as_sql'):
            raise ValueError('SQL expressions are unsupported for encrypted fields.')
        return super().get_db_prep_save(None if value is None else encrypt_bytes(value), connection)
    def from_db_value(self, value, expression, connection):
        return None if value is None else decrypt_bytes(value)
