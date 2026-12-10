from django.db import migrations, models
from registry import encryption as enc

# Widen columns and remove plaintext uniqueness constraints before encrypting.
# All changes are performed in one migration transaction on SQLite/PostgreSQL.
FIELDS = [
    ('officer', 'name', models.CharField(max_length=100), enc.EncryptedCharField(max_length=100)),
    ('case', 'fir', models.CharField('FIR number', max_length=30), enc.EncryptedCharField('FIR number', max_length=30)),
    ('case', 'title', models.CharField(max_length=120), enc.EncryptedCharField(max_length=120)),
    ('caseentry', 'text', models.TextField(max_length=500), enc.EncryptedTextField(max_length=500)),
    ('record', 'name', models.CharField('Name', max_length=120), enc.EncryptedCharField('Name', max_length=120)),
    ('record', 'notes', models.TextField(max_length=500, blank=True), enc.EncryptedTextField(max_length=500, blank=True)),
    ('review', 'reason', models.CharField(max_length=300, blank=True), enc.EncryptedCharField(max_length=300, blank=True)),
    ('alert', 'number', models.CharField(max_length=35), enc.EncryptedCharField(max_length=35)),
    ('alert', 'follow_up', models.CharField(max_length=250, blank=True), enc.EncryptedCharField(max_length=250, blank=True)),
]

def transform(apps, schema_editor):
    enc.cipher()  # even if the database is empty
    alias = schema_editor.connection.alias
    groups = {}
    for model, field, _, _ in FIELDS:
        groups.setdefault(model, []).append(field)
    for model, fields in groups.items():
        M = apps.get_model('registry', model)
        qs = M.objects.using(alias)
        for row in qs.values('pk', *fields).iterator(chunk_size=200):
            changes = {f: enc.encrypt_text(row[f]) for f in fields}
            if model == 'case':
                changes['fir_digest'] = enc.blind_index('fir', row['fir'])
            if model == 'alert':
                changes['number_digest'] = enc.blind_index('alert', row['number'])
            qs.filter(pk=row['pk']).update(**changes)
    M = apps.get_model('registry', 'SheetRow')
    qs = M.objects.using(alias)
    for row in qs.values('pk', 'values').iterator(chunk_size=200):
        qs.filter(pk=row['pk']).update(values=enc.encrypt_json(row['values']))
    M = apps.get_model('registry', 'AccountSettings')
    qs = M.objects.using(alias)
    for row in qs.exclude(photo=None).values('pk', 'photo').iterator(chunk_size=200):
        qs.filter(pk=row['pk']).update(photo=enc.encrypt_bytes(row['photo']))
    apps.get_model('registry', 'EncryptionMarker').objects.using(alias).create(pk=1, token=enc.encrypt_text('POCA encryption v1'))
    if schema_editor.connection.vendor == 'postgresql':
        schema_editor.execute('SET CONSTRAINTS ALL IMMEDIATE')

class Migration(migrations.Migration):
    dependencies = [('registry', '0003_account_settings')]
    atomic = True
    operations = [
        migrations.RemoveConstraint('case', 'unique_circle_fir'),
        migrations.AddField('case', 'fir_digest', models.CharField(max_length=64, editable=False, null=True)),
        migrations.AddField('alert', 'number_digest', models.CharField(max_length=64, editable=False, null=True)),
        migrations.CreateModel(name='EncryptionMarker', fields=[('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')), ('token', models.TextField(editable=False))]),
        *[migrations.AlterField(model, name, models.TextField(blank=old.blank, null=old.null)) for model, name, old, new in FIELDS],
        migrations.RunPython(transform),  # intentionally irreversible; restore secured backup if needed
        *[migrations.AlterField(model, name, new) for model, name, old, new in FIELDS],
        migrations.AlterField('sheetrow', 'values', enc.EncryptedJSONField(default=dict)),
        migrations.AlterField('accountsettings', 'photo', enc.EncryptedBinaryField(null=True, blank=True, editable=False)),
        migrations.AlterField('case', 'fir_digest', models.CharField(max_length=64, editable=False)),
        migrations.AlterField('alert', 'number_digest', models.CharField(max_length=64, editable=False, unique=True)),
        migrations.AddConstraint('case', models.UniqueConstraint(fields=('fir_digest', 'circle'), name='unique_circle_fir')),
    ]
