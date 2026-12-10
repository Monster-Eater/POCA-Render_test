import io
import json
import zipfile
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from .models import Profile, SheetRow

class ExportTests(TestCase):
    def setUp(self):
        U=get_user_model()
        self.user=U.objects.create_user('export_acc',password='fictional-demo-password')
        Profile.objects.create(user=self.user,role='circle',circle='ACC')
        self.client.force_login(self.user)
        for name,circle in [('Fictional Alpha','ACC'),('Fictional Beta','ACC'),('Other Circle Secret','CBC'),('=1+1','ACC')]:
            SheetRow.objects.create(sheet='poca',circle=circle,values={'B':name,'O':circle,'F':'0012345678901'},created_by=self.user)
        self.url=reverse('workspace_export',args=['poca'])
    def strings(self,res):
        self.assertEqual(res.status_code,200)
        self.assertIn('no-store',res['Cache-Control'])
        with zipfile.ZipFile(io.BytesIO(res.content)) as z:
            self.assertIsNone(z.testzip())
            self.assertNotIn(b'<f>',z.read('xl/worksheets/sheet1.xml'))
            return z.read('xl/sharedStrings.xml')
    def test_circle_scope_and_formula_safety(self):
        s=self.strings(self.client.get(self.url,{'format':'xlsx'}))
        self.assertIn(b'Fictional Alpha',s); self.assertIn(b'=1+1',s)
        self.assertIn(b'0012345678901',s); self.assertNotIn(b'Other Circle Secret',s)
    def test_filters_and_pdf(self):
        s=self.strings(self.client.post(self.url,{'format':'xlsx','filters':json.dumps({'B':'alpha'}),'sort':'B'}))
        self.assertIn(b'Fictional Alpha',s); self.assertNotIn(b'Fictional Beta',s)
        res=self.client.get(self.url,{'format':'pdf','view':'summary'})
        self.assertEqual(res.status_code,200); self.assertTrue(res.content.startswith(b'%PDF'))
        self.assertEqual(self.client.get(reverse('workspace_export',args=['nb']),{'format':'pdf'}).status_code,403)
    def test_page_exports(self):
        for page in ('dashboard','records','queue','cases','alerts'):
            url=reverse(page)
            self.assertContains(self.client.get(url),'Export PDF')
            self.assertContains(self.client.get(url),'Export Excel')
            self.strings(self.client.get(url,{'format':'xlsx'}))
    def test_anonymous_denied(self):
        self.client.logout(); self.assertEqual(self.client.get(self.url,{'format':'pdf'}).status_code,302)
