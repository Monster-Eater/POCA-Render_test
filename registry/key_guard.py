from django.core.exceptions import ImproperlyConfigured
from django.db import DatabaseError
from django.http import HttpResponse
from .encryption import decrypt_text


def verify_key():
    from .models import EncryptionMarker
    try:
        token = EncryptionMarker.objects.values_list('token', flat=True).get(pk=1)
    except (EncryptionMarker.DoesNotExist, DatabaseError) as exc:
        raise ImproperlyConfigured('Encryption marker unavailable; run migrations with the original key.') from exc
    if decrypt_text(token) != 'POCA encryption v1':
        raise ImproperlyConfigured('Encryption key verification failed.')


class EncryptionKeyMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
        self.verified = False

    def __call__(self, request):
        # Fail closed before serving application requests with the wrong key.
        if not self.verified:
            try:
                verify_key()
            except ImproperlyConfigured:
                return HttpResponse('Database encryption verification failed. Contact administrator.', status=503)
            self.verified = True
        return self.get_response(request)
