import json
from django.test import TestCase
from django.contrib.auth import get_user_model
from django.urls import reverse
from .models import Profile, SheetRow, SheetAudit
from .sheet_engine import calculate, summaries

class WorkspaceTests(TestCase):
    def setUp(self):
        U=get_user_model()
        self.acc=U.objects.create_user('testacc',password='fictional-test-pass')
        Profile.objects.create(user=self.acc,role='circle',circle='ACC')
        self.director=U.objects.create_user('testdirector',password='fictional-test-pass')
        Profile.objects.create(user=self.director,role='director')
        self.other=SheetRow.objects.create(sheet='poca',circle='CBC',values={'B':'Other fictional row','O':'CBC'},created_by=self.acc)
        self.url=reverse('workspace_api',args=['poca'])
        self.client.force_login(self.acc)
    def post(self,changes): return self.client.post(self.url,json.dumps({'changes':changes}),content_type='application/json')
    def test_scope_and_write(self):
        self.assertEqual(self.client.get(self.url).json()['rows'],[])
        scoped_page = self.client.get(reverse('workspace', args=['poca']), {'circle': 'CBC'})
        self.assertNotContains(scoped_page, 'Other fictional row')
        response=self.post([{'action':'create','values':{'B':'Fictional','C':'PO','M':'manual FIR','T':'At Large','F':'NIL'}}])
        self.assertEqual(response.status_code,200)
        r=response.json()['rows'][0]; self.assertEqual(r['values']['O'],'ACC'); self.assertEqual(r['values']['G'],'CNIC Missing')
        self.assertEqual(SheetAudit.objects.count(),1)
        self.assertEqual(self.post([{'action':'update','id':self.other.pk,'revision':1,'values':{'B':'no'}}]).status_code,400)
        self.assertEqual(self.post([{'action':'update','id':r['id'],'revision':0,'values':{'B':'no'}}]).status_code,400)
        self.assertEqual(self.post([{'action':'update','id':r['id'],'revision':1,'values':{'G':'fake'}}]).status_code,400)
        self.assertEqual(self.post([{'action':'update','id':r['id'],'revision':1,'values':{'O':'CBC'}}]).status_code,400)
    def test_director_has_all_circle_read_only_register_access(self):
        self.client.force_login(self.director)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual([row['id'] for row in response.json()['rows']], [self.other.pk])
        self.assertFalse(response.json()['editable'])
        self.assertEqual(self.post([{'action':'delete','id':self.other.pk,'revision':1}]).status_code,403)
        self.assertEqual(self.client.get(reverse('workspace_edit', args=['poca', self.other.pk])).status_code,403)
    def test_nova_calculation(self):
        rows=calculate('nova',[{'id':i,'circle':'ACC','values':{'G':'0000000000001','Q':'YES'}} for i in (1,2)])
        self.assertEqual(summaries('nova',rows)['rows'][-1],['TOTAL',2,1,1,1])
