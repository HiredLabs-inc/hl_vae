from django import forms
from django.core.files.uploadedfile import UploadedFile

from .models import Review, Work

MAX_FILE_MB = 25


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
            "file": forms.ClearableFileInput(attrs={"accept": ".pdf,application/pdf"}),
            "published_date": DateInput(),
            "revised_date": DateInput(),
        }
        help_texts = {
            "link": "Optional. Where the work can be read online.",
            "file": f"The full text of your work, as a PDF of up to {MAX_FILE_MB} MB.",
            "published_date": "Optional. Leave blank if it hasn't been published.",
            "publication": "Optional. The journal or outlet that published it.",
            "institution": "Optional. The institution the work is affiliated with.",
        }

<<<<<<< HEAD

class ReviewForm(forms.ModelForm):
    class Meta:
        model = Review
        fields = ["status"]
=======
    def clean_file(self):
        """Accept a new upload only if it's a PDF within the size limit."""
        file = self.cleaned_data["file"]
        if not isinstance(file, UploadedFile):
            return file  # the work's existing file, unchanged
        if file.size > MAX_FILE_MB * 1024 * 1024:
            raise forms.ValidationError(
                f"This file is too large. The limit is {MAX_FILE_MB} MB."
            )
        signature = file.read(5)
        file.seek(0)
        if not file.name.lower().endswith(".pdf") or signature != b"%PDF-":
            raise forms.ValidationError("Upload your work as a PDF file.")
        return file
>>>>>>> develop
