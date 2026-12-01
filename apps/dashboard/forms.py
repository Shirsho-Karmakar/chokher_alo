from django import forms
from apps.prescriptions.models import Prescription
from .analytics import PERIODS


class AnalyticsPeriodForm(forms.Form):
    period = forms.ChoiceField(label='Analytics period', choices=PERIODS)


class PrescriptionDeleteForm(forms.Form):
    version = forms.CharField(widget=forms.HiddenInput)
    confirm = forms.BooleanField(
        label='I understand this permanently deletes the prescription and its uploaded file.',
    )


class PrescriptionReviewForm(forms.ModelForm):
    version = forms.CharField(widget=forms.HiddenInput)

    class Meta:
        model = Prescription
        fields = ("status", "customer_review_message", "admin_notes")
        widgets = {
            "customer_review_message": forms.Textarea(attrs={"rows": 3}),
            "admin_notes": forms.Textarea(attrs={"rows": 3}),
        }

    def clean(self):
        data = super().clean()
        if data.get("status") in {Prescription.Status.CLARIFICATION_REQUIRED, Prescription.Status.REJECTED} and not data.get("customer_review_message"):
            self.add_error("customer_review_message", "Explain to the customer what needs to be corrected.")
        return data
