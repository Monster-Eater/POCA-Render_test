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

    def clean(self):
        cleaned = super().clean()
        officer = cleaned.get("officer")
        if officer and officer.circle != cleaned.get("assigned_circle"):
            self.add_error("officer", "Select an officer from the assigned circle.")
        return cleaned


class EntryForm(forms.Form):
    text = forms.CharField(label="Follow-up entry", max_length=500,
                           widget=forms.Textarea(attrs={"rows": 3}))
