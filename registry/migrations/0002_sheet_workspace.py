from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies = [('registry','0001_initial'), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(name='SheetRow', fields=[
            ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
            ('sheet',models.CharField(db_index=True,max_length=24)),('circle',models.CharField(blank=True,db_index=True,max_length=80)),
            ('values',models.JSONField(default=dict)),('revision',models.PositiveIntegerField(default=1)),('deleted',models.BooleanField(default=False)),
            ('updated_at',models.DateTimeField(auto_now=True)),('created_by',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,related_name='sheet_rows',to=settings.AUTH_USER_MODEL))],options={'ordering':['id']}),
        migrations.AddIndex(model_name='sheetrow',index=models.Index(fields=['sheet','circle','deleted'],name='sheet_scope_idx')),
        migrations.CreateModel(name='SheetAudit',fields=[('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('action',models.CharField(max_length=12)),('revision',models.PositiveIntegerField()),('created',models.DateTimeField(auto_now_add=True)),('actor',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,to=settings.AUTH_USER_MODEL)),('row',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,related_name='audit',to='registry.sheetrow'))])
    ]
