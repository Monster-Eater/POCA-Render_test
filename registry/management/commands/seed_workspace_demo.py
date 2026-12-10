from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from registry.models import SheetRow, SheetAudit
from registry.sheet_engine import CIRCLES

class Command(BaseCommand):
    help='Add fictional workbook rows once, for local or authorized demo testing only.'
    @transaction.atomic
    def handle(self,*args,**kwargs):
        if SheetRow.objects.exists():
            self.stdout.write('Workbook already initialized; no rows changed.'); return
        user=get_user_model().objects.filter(is_superuser=True).first()
        if not user: raise CommandError('Create an admin account first.')
        for i,c in enumerate(CIRCLES,1):
            for j in range(1,5):
                values={'B':f'Fictional Sample {i}-{j}','C':'PO' if j%2 else 'CA','D':'General Accused','F':'NIL' if j==1 else f'00000000{i:02d}{j:03d}','M':f'DEMO-{i}-{j}/2026','N':'2026','O':c,'P':'2026-12-01','T':'Arrested' if j==4 else 'At Large','W':'YES' if j==4 else '','Y':'2026-12-08' if j==4 else '','AA':'FIA' if j==4 else ''}
                row=SheetRow.objects.create(sheet='poca',circle=c,values=values,created_by=user)
                SheetAudit.objects.create(row=row,actor=user,action='create',revision=1)
            for key,values in [('nova',{'B':f'DEMO-NOVA-{i}','C':'2026-12-01','D':f'Fictional Sample {i}-1','E':'PO','G':'NIL','I':f'DEMO-{i}-1/2026','K':c}),('misc',{'D':f'Fictional Example {i}','L':c,'J':f'DEMO-{i}/2026','O':'2026-12-01'}),('ib',{'B':c,'C':f'DEMO-{i}/2026','F':'2026-12-01','J':f'Demo Officer {i}','K':'Demo'}),('commitments',{'B':f'Fictional Example {i}','C':'PO','D':f'DEMO-{i}/2026','E':c})]:
                row=SheetRow.objects.create(sheet=key,circle=c,values=values,created_by=user); SheetAudit.objects.create(row=row,actor=user,action='create',revision=1)
        self.stdout.write(self.style.SUCCESS('Fictional workbook rows created.'))
