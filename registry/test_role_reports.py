from io import BytesIO
from zipfile import ZipFile

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Case, Officer, Profile, Record, SheetAudit, SheetRow


class RoleReportTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.admin = User.objects.create_superuser("admin")
        cls.director = User.objects.create_user("director", is_staff=True)
        Profile.objects.create(user=cls.director, role="director")
        cls.desk = User.objects.create_user("desk")
        Profile.objects.create(user=cls.desk, role="desk", circle="ACC")
        cls.circle = User.objects.create_user("circle")
        Profile.objects.create(user=cls.circle, role="circle", circle="ACC")
        cls.acc_case = Case.objects.create(circle="ACC", fir="12/26", title="ACC case")
        cls.cbc_case = Case.objects.create(circle="CBC", fir="34/26", title="CBC confidential case")
        Officer.objects.create(circle="CBC", name="CBC confidential officer")
        cls.cbc_row = cls.row("poca", "CBC", {"B": "CBC confidential person", "C": "CA", "T": "At Large"})
        cls.record = Record.objects.create(case=cls.acc_case, name="Pending person", category="PO",
                                           submitted_by=cls.admin)

    @classmethod
    def row(cls, register, circle, values, **extra):
        scope_key = "O" if register == "poca" else "K"
        return SheetRow.objects.create(sheet=register, circle=circle, created_by=cls.admin,
                                       values={**values, scope_key: circle}, **extra)

    def test_director_gets_circle_cards_and_admin_gets_reports(self):
        self.client.force_login(self.director)
        director_home = self.client.get(reverse("dashboard"))
        self.assertContains(director_home, "Director dashboard")
        self.assertContains(director_home, "ACC")
        self.assertContains(director_home, "CBC")
        self.assertContains(director_home, "status counts", count=5)
        self.assertNotContains(director_home, "Arrests by source")
        self.assertNotContains(director_home, "Reports")
        self.assertEqual(len(director_home.context["circle_cards"]), 5)
        self.assertEqual(self.client.get(reverse("reports")).status_code, 403)

        self.client.force_login(self.admin)
        admin_home = self.client.get(reverse("dashboard"))
        self.assertContains(admin_home, "Administration")
        self.assertNotContains(admin_home, "Director dashboard")
        self.assertNotContains(admin_home, "Arrests by source")
        report = self.client.get(reverse("reports"), {"view": "overview"})
        self.assertContains(report, "Arrests by source")
        self.assertContains(report, "At large by type")
        self.assertNotContains(report, "report-detail")
        self.client.force_login(self.admin)
        detail = self.client.get(reverse("reports"), {"view": "circle", "circle": "ACC", "start": "2026-10-01"})
        self.assertContains(detail, "<h1>Circle arrests</h1>")
        self.assertContains(detail, "Remand")
        self.assertContains(detail, 'id="id_circle"')
        self.assertEqual(detail.context["selected_circle"], "ACC")
        self.assertEqual(len(detail.context["circle_cards"]), 5)
        self.assertNotContains(detail, "Arrests by source")
        self.assertNotContains(detail, "Net alerts")
        self.assertContains(detail, 'circle=ACC&amp;start=2026-10-01')
        self.assertContains(self.client.get(reverse("reports"), {"view": "unknown"}), "Arrests by source")
        self.assertNotContains(report, "CBC confidential person")
        self.assertNotContains(report, "Approval queue")
        for url in (
            reverse("workspace", args=["poca"]), reverse("workspace_api", args=["poca"]),
            reverse("workspace_export", args=["poca"]),
        ):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url, {"format": "xlsx"}).status_code, 200)
        for url in (
            reverse("workspace_create", args=["poca"]),
            reverse("workspace_edit", args=["poca", self.cbc_row.pk]),
            reverse("workspace_remove", args=["poca", self.cbc_row.pk]),
            reverse("records"), reverse("queue"), reverse("alerts"), reverse("cases"),
            reverse("record_detail", args=[self.record.pk]), reverse("case_detail", args=[self.acc_case.pk]),
        ):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url, {"format": "xlsx"}).status_code, 403)
        self.assertEqual(self.client.post(reverse("workspace_api", args=["poca"]), {}).status_code, 403)
        self.assertRedirects(self.client.get(reverse("admin:index")), "/admin/login/?next=/admin/")
        self.assertEqual(self.client.get(reverse("reports"), {"format": "pdf"}).content[:4], b"%PDF")
        self.assertEqual(self.client.get(reverse("reports"), {"format": "xlsx"}).content[:2], b"PK")
        selected_export = self.client.get(reverse("reports"), {"view": "police", "format": "xlsx"})
        with ZipFile(BytesIO(selected_export.content)) as workbook:
            self.assertIn(b'name="Police arrests"', workbook.read("xl/workbook.xml"))
            self.assertNotIn(b'name="NOVA arrests"', workbook.read("xl/workbook.xml"))


    def test_report_counts_and_date_filter(self):
        same = {"C": "PO", "B": "Arrested person", "F": "0000000000001", "W": "YES", "Y": "2026-10-03"}
        self.row("poca", "ACC", {**same, "arrest_source": "NOVA", "remand": "2–4 days",
                                 "arrest_type": "Physical arrest", "airport_hit": "Yes", "outcome": "Convicted",
                                 "post_arrest_bail": "Yes", "challan": "Physical arrest"})
        self.row("nova", "ACC", {"E": "PO", "G": same["F"], "C": "2026-10-03", "Q": "YES", "S": same["Y"]})
        self.row("nova", "ACC", {"E": "PO", "G": same["F"], "C": "2026-10-04"})
        self.row("poca", "ACC", {"C": "PO", "T": "At Large", "F": "NIL"})
        self.row("poca", "ACC", {"C": "PO", "W": "YES", "AA": "FIA"})
        self.row("poca", "ACC", {"C": "PO", "W": "YES", "Y": "2026-11-03", "AA": "Police"})
        self.row("poca", "ACC", {"C": "PO", "W": "YES", "Y": "2026-10-03"}, deleted=True)
        Record.objects.create(case=self.acc_case, name="Approved without register entry", category="CA",
                              approval="approved", has_cnic=True, submitted_by=self.admin)
        self.client.force_login(self.admin)
        url = reverse("reports")
        result = self.client.get(url, {"circle": "ACC", "start": "2026-10-01", "end": "2026-10-31"})
        self.assertEqual(result.context["undated"], 1)
        current, totals, nova, police, circle = [
            dict(zip(table["columns"], table["rows"][0][1:])) for table in result.context["report"]
        ]
        self.assertEqual(current, {"At large": 1, "Missing CNIC": 1})
        self.assertEqual(result.context["report"][0]["rows"][1], ("CA", 1, 0))
        self.assertEqual(totals["Total arrests"], 1)
        self.assertEqual(totals["Convicted"], 1)
        self.assertEqual(nova["Net alerts"], 1)
        for label in ("Physical arrest", "2–4 days", "Hit at airport", "Post-arrest bail", "Challan Physical arrest"):
            self.assertEqual(nova[label], 1)
        self.assertEqual(police["Arrested"], 0)
        self.assertEqual(circle["Pre-arrest"], 0)
        invalid = self.client.get(url, {"start": "2026-12-01", "end": "2026-11-01", "format": "xlsx"})
        self.assertContains(invalid, "Choose an end date on or after the start date.")
        self.director.profile.circle = "ACC"
        self.director.profile.save(update_fields=["circle"])
        scoped = self.client.get(url, {"circle": "CBC"})
        self.assertEqual(scoped.context["selected_circle"], "ACC")
        self.assertEqual([name for name, _ in scoped.context["circle_cards"]], ["ACC"])

    def test_desk_shows_only_scoped_fir_work(self):
        self.client.force_login(self.desk)
        home = self.client.get(reverse("dashboard"))
        self.assertContains(home, "Recent FIR cases")
        self.assertContains(home, "ACC case")
        self.assertNotContains(home, "CBC confidential case")
        self.assertEqual(self.client.get(reverse("cases")).status_code, 200)
        self.assertEqual(self.client.get(reverse("case_detail", args=[self.cbc_case.pk])).status_code, 404)
        self.assertNotContains(self.client.get(reverse("case_detail", args=[self.acc_case.pk])),
                               "CBC confidential officer")
        for name, args in (("queue", []), ("records", []), ("alerts", [])):
            self.assertEqual(self.client.get(reverse(name, args=args)).status_code, 403)
        desk_register = self.client.get(reverse("workspace", args=["poca"]))
        self.assertEqual(desk_register.status_code, 200)
        self.assertNotContains(desk_register, "CBC confidential person")
        self.assertNotContains(desk_register, "workspace_edit")
        self.assertEqual(self.client.post(reverse("workspace_api", args=["poca"]),
                                          data='{"changes": []}', content_type="application/json").status_code, 403)
        result = self.client.post(reverse("create_case"), {"fir": "NEW/26", "title": "New case", "circle": "CBC"})
        self.assertEqual(result.status_code, 302)
        self.assertEqual(Case.objects.latest("pk").circle, "ACC")

    def test_circle_register_entry_and_admin_scope(self):
        self.client.force_login(self.circle)
        register = reverse("workspace", args=["poca"])
        self.assertNotContains(self.client.get(register), "CBC confidential person")
        self.assertEqual(self.client.get(reverse("workspace_edit", args=["poca", self.cbc_row.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("workspace", args=["nb"])).status_code, 403)
        self.assertNotContains(self.client.get(reverse("queue")), "Pending person")
        self.assertContains(self.client.get(reverse("dashboard")), "My requests")
        create = reverse("workspace_create", args=["poca"])
        self.assertContains(self.client.get(create), "Arrest details")
        payload = {"B": "Test name", "C": "CA", "M": "FIR/123", "W": "YES", "Y": "2026-10-03",
                   "arrest_source": "Police", "remand": "Nil", "O": "CBC"}
        self.assertRedirects(self.client.post(create, payload), register)
        row = SheetRow.objects.get(circle="ACC", sheet="poca")
        self.assertEqual(row.values["O"], "ACC")
        self.assertEqual(row.values["remand"], "Nil")
        edit = reverse("workspace_edit", args=["poca", row.pk])
        self.assertContains(self.client.get(edit), "Test name")
        self.assertRedirects(self.client.post(edit, {**payload, "revision": "1", "remand": "5–6 days"}), register)
        self.assertContains(self.client.post(edit, {**payload, "revision": "1"}), "changed while you were editing")
        row.refresh_from_db()
        self.assertEqual(row.values["remand"], "5–6 days")
        self.assertEqual(list(SheetAudit.objects.filter(row=row).values_list("action", flat=True)), ["create", "update"])
        self.assertNotContains(self.client.get(register, {"q": "CBC confidential person"}), "CBC confidential case")
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(register), "CBC confidential person")
        self.assertContains(self.client.get(reverse("queue")), "Pending person")
        self.assertEqual(self.client.get(reverse("admin:index")).status_code, 200)

    def test_case_desk_can_view_registers_read_only(self):
        self.client.force_login(self.desk)
        response = self.client.get(reverse("workspace", args=["poca"]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "CBC confidential person")
        self.assertNotContains(response, "workspace_edit")
        self.assertEqual(self.client.get(reverse("workspace_edit", args=["poca", self.cbc_row.pk])).status_code, 403)

    def test_register_remove_requires_scope_confirmation_and_current_revision(self):
        row = self.row("poca", "ACC", {"B": "Entry slated for removal", "C": "PO", "T": "At Large"})
        remove = reverse("workspace_remove", args=["poca", row.pk])
        self.client.force_login(self.circle)
        out_of_scope = reverse("workspace_remove", args=["poca", self.cbc_row.pk])
        self.assertEqual(self.client.post(out_of_scope, {"revision": 1}).status_code, 404)
        self.assertContains(self.client.get(remove), "Entry slated for removal")
        self.assertContains(self.client.post(remove, {"revision": 2}), "This entry changed")
        row.refresh_from_db()
        self.assertFalse(row.deleted)
        self.assertRedirects(self.client.post(remove, {"revision": 1}), reverse("workspace", args=["poca"]))
        self.assertNotContains(self.client.get(reverse("workspace", args=["poca"])), "Entry slated for removal")
        row.refresh_from_db()
        self.assertTrue(row.deleted)
        self.assertEqual(row.values["B"], "Entry slated for removal")
        self.assertEqual(SheetAudit.objects.get(row=row, actor=self.circle, action="delete").revision, 2)
        self.assertEqual(self.client.post(remove, {"revision": 1}).status_code, 404)
        self.client.force_login(self.director)
        self.assertEqual(self.client.post(remove, {"revision": 1}).status_code, 403)
        self.client.force_login(self.admin)
        report = self.client.get(reverse("reports"), {"circle": "ACC"})
        self.assertEqual(report.context["report"][0]["rows"][0], ("PO", 0, 0))
