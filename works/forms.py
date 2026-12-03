from django import forms

from .models import Work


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
