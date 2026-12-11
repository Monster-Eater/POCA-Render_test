"""Run with ENCRYPTION_KEY set; test DB migrations use that key."""
import json
from cryptography.fernet import Fernet
from django.contrib.auth import get_user_model
from django.core.exceptions import ImproperlyConfigured
from django.db import connection, IntegrityError, transaction
from django.test import TestCase, override_settings
from .models import AccountSettings, Alert, Case, CaseEntry, Officer, Record, Review, SheetRow
from .key_guard import verify_key
from .encryption import encrypt_text, decrypt_text

class EncryptionTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='encryption-test')
        self.case = Case.objects.create(fir='SAMPLE-FIR-ABC', title='Confidential title sample', circle='ACC')
        self.row = SheetRow.objects.create(sheet='poca', circle='ACC', values={'B':'Confidential sample', 'F':'0012345678901'}, created_by=self.user)

    def raw(self, table, field, pk):
        with connection.cursor() as cursor:
            quote = connection.ops.quote_name
            cursor.execute(f'SELECT {quote(field)} FROM {quote(table)} WHERE id = %s', [pk])
            return cursor.fetchone()[0]

    def test_workbook_encrypted_read_write_and_values(self):
        raw = self.raw('registry_sheetrow', 'values', self.row.pk)
        if isinstance(raw, str): raw = json.loads(raw)
        self.assertEqual(set(raw), {'encrypted'})
        self.assertNotIn('0012345678901', raw['encrypted'])
        self.row.refresh_from_db()
        self.assertEqual(self.row.values['F'], '0012345678901')
        self.assertEqual(SheetRow.objects.values_list('values', flat=True).get(pk=self.row.pk), self.row.values)
        SheetRow.objects.filter(pk=self.row.pk).update(values={'B':'Revised sample'})
        self.row.refresh_from_db()
        self.assertEqual(self.row.values, {'B':'Revised sample'})

    def test_legacy_fields_and_binary(self):
        rec = Record.objects.create(case=self.case, name='Sample secret name', category='PO', notes='Secret notes', submitted_by=self.user)
        self.assertNotEqual(self.raw('registry_case','fir',self.case.pk),self.case.fir)
        self.assertNotEqual(self.raw('registry_record','name',rec.pk),rec.name)
        Record.objects.filter(pk=rec.pk).update(notes='Updated secret')
        rec.refresh_from_db()
        self.assertEqual(rec.notes,'Updated secret')
        preferences = AccountSettings.objects.create(user=self.user,photo=b'test photo bytes')
        self.assertNotEqual(bytes(self.raw('registry_accountsettings','photo',preferences.pk)),b'test photo bytes')
        self.assertEqual(AccountSettings.objects.values_list('photo',flat=True).get(pk=preferences.pk),b'test photo bytes')

    def test_unique_fir_preserved(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Case.objects.create(fir=self.case.fir,title='Another',circle='ACC')
        Case.objects.create(fir=self.case.fir,title='Another',circle='CBC')

    def test_wrong_key_and_randomized_ciphertext(self):
        verify_key()
        a,b=encrypt_text('sample'),encrypt_text('sample')
        self.assertNotEqual(a,b)
        self.assertEqual(decrypt_text(a),'sample')
        with override_settings(ENCRYPTION_KEY=Fernet.generate_key().decode()):
            with self.assertRaises(ImproperlyConfigured): verify_key()
            with self.assertRaises(ImproperlyConfigured): decrypt_text(a)
