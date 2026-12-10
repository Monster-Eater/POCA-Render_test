from django.core.management.base import BaseCommand, CommandError
from django.core.exceptions import ImproperlyConfigured
from registry.key_guard import verify_key

class Command(BaseCommand):
    help = 'Verify the original database encryption key without displaying secret data.'
    def handle(self, *args, **options):
        try:
            verify_key()
        except ImproperlyConfigured as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(self.style.SUCCESS('Database encryption key verified.'))
