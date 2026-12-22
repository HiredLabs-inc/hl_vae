from django import forms

from .models import Review, Work


class DateInput(forms.DateInput):
    """A native browser date picker."""

    input_type = "date"


class WorkForm(forms.ModelForm):
    class Meta:
        model = Work
        fields = [
            "work_type",
            "title",
            "link",
            "file",
            "published_date",
            "revised_date",
            "publication",
            "institution",
        ]
        widgets = {
            "published_date": DateInput(),
            "revised_date": DateInput(),
        }
        help_texts = {
            "link": "Optional. Where the work can be read online.",
            "file": "The full text of your work.",
            "published_date": "Optional. Leave blank if it hasn't been published.",
            "publication": "Optional. The journal or outlet that published it.",
            "institution": "Optional. The institution the work is affiliated with.",
        }


class ReviewForm(forms.ModelForm):
    class Meta:
        model = Review
        fields = ["status"]
