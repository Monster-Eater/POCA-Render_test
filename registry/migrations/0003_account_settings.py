from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [('registry', '0002_sheet_workspace'), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [migrations.CreateModel(name='AccountSettings', fields=[
        ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
        ('theme', models.CharField(choices=[('dark', 'Dark'), ('light', 'Light'), ('slate', 'Slate teal')], default='dark', max_length=8)),
        ('photo', models.BinaryField(blank=True, editable=False, null=True)),
        ('photo_updated_at', models.DateTimeField(blank=True, editable=False, null=True)),
        ('user', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name='account_settings', to=settings.AUTH_USER_MODEL)),
    ])]
