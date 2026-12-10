import os
from datetime import date

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from config.settings import ON_RENDER
from registry.models import Alert, Case, CaseEntry, Circle, Officer, Profile, Record


class Command(BaseCommand):
    help = "Create the individual demo logins and synthetic records once."

    @transaction.atomic
    def handle(self, *args, **options):
        password = os.environ.get("DEMO_PASSWORD") or ("" if ON_RENDER else "PocaLocalDemo2026!")
        if len(password) < 12:
            raise CommandError("Set DEMO_PASSWORD to a private password with at least 12 characters.")
        users = get_user_model().objects
        first, created = users.get_or_create(username="admin1")
        if not created:
            self.stdout.write("Demo accounts and records already initialized.")
            return

        def make_user(username, label, role=None, circle="", existing=None):
            user = existing or users.create(username=username)
            user.first_name = label
            user.is_staff = user.is_superuser = role is None
            user.set_password(password)
            user.save()
            if role:
                Profile.objects.create(user=user, role=role, circle=circle)
            return user

        make_user("admin1", "Admin One", existing=first)
        make_user("admin2", "Admin Two")
        make_user("admin3", "Admin Three")
        make_user("director", "Demo Director", Profile.Role.DIRECTOR)
        desk = make_user("desk1", "Case Desk One", Profile.Role.DESK)
        make_user("desk2", "Case Desk Two", Profile.Role.DESK)
        titles = ["Document review", "Case follow-up", "Record verification", "FIR review", "Case reconciliation"]
        for index, circle in enumerate(Circle.values, 1):
            user = make_user(circle.lower(), f"{circle} Demo User", Profile.Role.CIRCLE, circle)
            officer = Officer.objects.create(name=f"Demo Officer {index:02d}", circle=circle)
            case = Case.objects.create(fir=f"DEMO-{index:03d}/2026", title=titles[index-1], circle=circle)
            if index % 2:
                case.assigned_circle = circle
                case.officer = officer
                case.save(update_fields=["assigned_circle", "officer"])
                CaseEntry.objects.create(case=case, actor=desk, text=f"Assigned to {officer}.")
            for number in range(1, 4):
                record = Record.objects.create(
                    case=case, name=f"Sample Person {index:02d}-{number:02d}",
                    category=Record.Category.CA if number == 2 else Record.Category.PO,
                    status=Record.Status.ARRESTED if number == 2 else Record.Status.LARGE,
                    approval=Record.Approval.PENDING if number == 3 else Record.Approval.APPROVED,
                    has_cnic=number == 2 or index % 2 == 0, submitted_by=user,
                    proclamation_date=date(2026, 12, index),
                )
                if number != 3:
                    Alert.objects.create(number=f"NOVA-DEMO-{index:02d}{number:02d}", record=record,
                                         date=date(2026, 12, index), follow_up="Sample follow-up recorded.")
                    if number == 2 and index % 2:
                        Alert.objects.create(number=f"NOVA-DEMO-{index:02d}{number:02d}-B", record=record,
                                             date=date(2026, 12, index), duplicate=True)
        self.stdout.write(self.style.SUCCESS("Demo logins and synthetic records created."))
