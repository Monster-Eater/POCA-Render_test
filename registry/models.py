from django.conf import settings
from django.db import models
from django.core.exceptions import ValidationError
from .encryption import EncryptedCharField, EncryptedTextField, EncryptedJSONField, EncryptedBinaryField, blind_index


class Circle(models.TextChoices):
    ACC = "ACC", "ACC"
    AHTC = "AHTC", "AHTC"
    AMLC = "AMLC", "AMLC"
    CBC = "CBC", "CBC"
    CCC = "CCC", "CCC"


class Profile(models.Model):
    class Role(models.TextChoices):
        DIRECTOR = "director", "Director"
        CIRCLE = "circle", "Circle User"
        DESK = "desk", "Case Desk"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    role = models.CharField(max_length=12, choices=Role)
    circle = models.CharField(max_length=4, choices=Circle, blank=True)

    def __str__(self):
        return str(self.user)


class Officer(models.Model):
    name = EncryptedCharField(max_length=100)
    circle = models.CharField(max_length=4, choices=Circle)

    def __str__(self):
        return f"{self.name} · {self.circle}"


class Case(models.Model):
    fir = EncryptedCharField("FIR number", max_length=30)
    fir_digest = models.CharField(max_length=64, editable=False)
    title = EncryptedCharField(max_length=120)
    circle = models.CharField(max_length=4, choices=Circle)
    assigned_circle = models.CharField(max_length=4, choices=Circle, blank=True)
    officer = models.ForeignKey(Officer, null=True, blank=True, on_delete=models.PROTECT)

    class Meta:
        ordering = ["-id"]
        constraints = [
            models.UniqueConstraint(fields=["fir_digest", "circle"], name="unique_circle_fir")
        ]

    def clean(self):
        super().clean()
        if self.fir and Case.objects.filter(circle=self.circle, fir_digest=blind_index('fir', self.fir)).exclude(pk=self.pk).exists():
            raise ValidationError({'fir': 'A case with this FIR number already exists in this circle.'})

    def save(self, *args, **kwargs):
        if kwargs.get('update_fields') is None or 'fir' in kwargs['update_fields']:
            self.fir_digest = blind_index('fir', self.fir)
            if kwargs.get('update_fields') is not None:
                kwargs['update_fields'] = set(kwargs['update_fields']) | {'fir_digest'}
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.fir} · {self.circle} · {self.title}"


class CaseEntry(models.Model):
    case = models.ForeignKey(Case, on_delete=models.CASCADE, related_name="entries")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    text = EncryptedTextField(max_length=500)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]


class Record(models.Model):
    class Category(models.TextChoices):
        PO = "PO", "PO"
        CA = "CA", "CA"

    class Status(models.TextChoices):
        LARGE = "large", "At large"
        ARRESTED = "arrested", "Arrested"
        BAIL = "bail", "On bail"
        DIED = "died", "Died"
        ACQUITTED = "acquitted", "Acquitted"
        COURT = "court", "Deleted through court"
        REMOVED = "removed", "Removed after reconciliation"

    class Approval(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        RETURNED = "returned", "Returned"
        REJECTED = "rejected", "Rejected"

    case = models.ForeignKey(Case, on_delete=models.PROTECT, related_name="records")
    name = EncryptedCharField("Name", max_length=120)
    category = models.CharField(max_length=2, choices=Category)
    status = models.CharField(max_length=12, choices=Status, default=Status.LARGE)
    approval = models.CharField(max_length=12, choices=Approval, default=Approval.PENDING)
    has_cnic = models.BooleanField("CNIC available", default=False)
    proclamation_date = models.DateField(null=True, blank=True)
    notes = EncryptedTextField(max_length=500, blank=True)
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]

    def __str__(self):
        return f"{self.name} · {self.case.fir}"


class Review(models.Model):
    record = models.ForeignKey(Record, on_delete=models.CASCADE, related_name="reviews")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    decision = models.CharField(max_length=12, choices=Record.Approval)
    reason = EncryptedCharField(max_length=300, blank=True)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]


class Alert(models.Model):
    number = EncryptedCharField(max_length=35)
    number_digest = models.CharField(max_length=64, editable=False, unique=True)
    record = models.ForeignKey(Record, on_delete=models.PROTECT, related_name="alerts")
    date = models.DateField()
    duplicate = models.BooleanField(default=False)
    follow_up = EncryptedCharField(max_length=250, blank=True)

    def clean(self):
        super().clean()
        if self.number and Alert.objects.filter(number_digest=blind_index('alert', self.number)).exclude(pk=self.pk).exists():
            raise ValidationError({'number': 'This alert number already exists.'})

    def save(self, *args, **kwargs):
        if kwargs.get('update_fields') is None or 'number' in kwargs['update_fields']:
            self.number_digest = blind_index('alert', self.number)
            if kwargs.get('update_fields') is not None:
                kwargs['update_fields'] = set(kwargs['update_fields']) | {'number_digest'}
        return super().save(*args, **kwargs)

    class Meta:
        ordering = ["-date", "-id"]


class SheetRow(models.Model):
    """Workbook workspace row; scope is authoritative, not the client JSON."""
    sheet = models.CharField(max_length=24, db_index=True)
    circle = models.CharField(max_length=80, blank=True, db_index=True)
    values = EncryptedJSONField(default=dict)
    revision = models.PositiveIntegerField(default=1)
    deleted = models.BooleanField(default=False)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='sheet_rows')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['id']
        indexes = [models.Index(fields=['sheet','circle','deleted'], name='sheet_scope_idx')]


class SheetAudit(models.Model):
    row = models.ForeignKey(SheetRow, on_delete=models.PROTECT, related_name='audit')
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    action = models.CharField(max_length=12)
    revision = models.PositiveIntegerField()
    created = models.DateTimeField(auto_now_add=True)


class AccountSettings(models.Model):
    """Personal preferences; independent of the access-control Profile role."""
    class Theme(models.TextChoices):
        DARK = "dark", "Dark"
        LIGHT = "light", "Light"
        SLATE = "slate", "Slate teal"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                related_name="account_settings")
    theme = models.CharField(max_length=8, choices=Theme.choices, default=Theme.DARK)
    photo = EncryptedBinaryField(null=True, blank=True, editable=False)
    photo_updated_at = models.DateTimeField(null=True, blank=True, editable=False)


class EncryptionMarker(models.Model):
    token = models.TextField(editable=False)
