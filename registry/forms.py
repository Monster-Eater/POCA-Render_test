from django import forms

from .models import Case, Circle, Officer, Record


class RecordForm(forms.ModelForm):
    class Meta:
        model = Record
        fields = ["case", "name", "category", "status", "has_cnic", "proclamation_date", "notes"]
        widgets = {"proclamation_date": forms.DateInput(attrs={"type": "date"}),
                   "notes": forms.Textarea(attrs={"rows": 3})}


class ReviewForm(forms.Form):
    decision = forms.ChoiceField(choices=[
        (Record.Approval.APPROVED, "Approve"),
        (Record.Approval.RETURNED, "Return for correction"),
        (Record.Approval.REJECTED, "Reject"),
    ])
    reason = forms.CharField(max_length=300, required=False, widget=forms.Textarea(attrs={"rows": 3}))

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("decision") in (Record.Approval.RETURNED, Record.Approval.REJECTED):
            if not cleaned.get("reason"):
                self.add_error("reason", "Enter a reason for returning or rejecting this record.")
        return cleaned


class CaseForm(forms.ModelForm):
    class Meta:
        model = Case
        fields = ["fir", "title", "circle"]

    def clean_fir(self):
        return self.cleaned_data["fir"].upper()


class AssignmentForm(forms.Form):
    assigned_circle = forms.ChoiceField(
        label="Assign to circle", choices=[("", "Unassigned"), *Circle.choices], required=False
    )
    officer = forms.ModelChoiceField(queryset=Officer.objects.order_by("circle", "pk"), required=False)

    def __init__(self, *args, scope=None, **kwargs):
        super().__init__(*args, **kwargs)
        if scope:
            self.fields["assigned_circle"].choices = [("", "Unassigned"), (scope, scope)]
            self.fields["officer"].queryset = self.fields["officer"].queryset.filter(circle=scope)

    def clean(self):
        cleaned = super().clean()
        officer = cleaned.get("officer")
        if officer and officer.circle != cleaned.get("assigned_circle"):
            self.add_error("officer", "Select an officer from the assigned circle.")
        return cleaned


class EntryForm(forms.Form):
    text = forms.CharField(label="Follow-up entry", max_length=500,
                           widget=forms.Textarea(attrs={"rows": 3}))


class DirectorReportFilter(forms.Form):
    circle = forms.ChoiceField(required=False, choices=[("", "All circles"), *Circle.choices],
                               widget=forms.HiddenInput)
    start = forms.DateField(label="From", required=False, widget=forms.DateInput(attrs={"type": "date"}))
    end = forms.DateField(label="To", required=False, widget=forms.DateInput(attrs={"type": "date"}))

    def __init__(self, *args, scope=None, **kwargs):
        super().__init__(*args, **kwargs)
        if scope:
            self.fields.pop("circle")

    def clean(self):
        data = super().clean()
        start, end = data.get("start"), data.get("end")
        if start and end and end < start:
            self.add_error("end", "Choose an end date on or after the start date.")
        return data
