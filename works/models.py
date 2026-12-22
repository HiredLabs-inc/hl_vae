from django.db import models

from accounts.models import Profile


class WorkType(models.Model):
    name = models.CharField(max_length=120, unique=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} {self.id}"


class Institution(models.Model):
    name = models.CharField(max_length=120, unique=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} {self.id}"


class Publication(models.Model):
    name = models.CharField(max_length=120, unique=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} {self.id}"


class Subject(models.Model):
    name = models.CharField(max_length=120, unique=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} {self.id}"


class Discipline(models.Model):
    name = models.CharField(max_length=120, unique=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} {self.id}"


class Topic(models.Model):
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, null=True)
    discipline = models.ForeignKey(Discipline, on_delete=models.CASCADE, null=True)

    def __str__(self):
        return f"{self.discipline.name} , {self.subject.name} , #{self.id}"


class Work(models.Model):
    title = models.CharField(max_length=200)
    link = models.URLField(
        "URL Link", max_length=200, unique=True, blank=True, null=True
    )
    file = models.FileField(("Upload File"), upload_to="uploads/", max_length=200)
    published_date = models.DateField(null=True, blank=True)
    revised_date = models.DateField("Last Revised Date", null=True, blank=True)
    is_published = models.BooleanField(
        default=False
    )  # published in external publication
    is_approved = models.BooleanField(
        default=False
    )  # upon approval immediately visible on works

    # author attribute should now be directly linked to Profile
    author = models.ForeignKey(Profile, on_delete=models.CASCADE)
    topic = models.ForeignKey(Topic, on_delete=models.SET_NULL, null=True)
    institution = models.ForeignKey(
        Institution, on_delete=models.SET_NULL, null=True, blank=True
    )
    work_type = models.ForeignKey(WorkType, on_delete=models.SET_NULL, null=True)
    publication = models.ForeignKey(
        Publication, on_delete=models.SET_NULL, null=True, blank=True
    )

    class Meta:
        ordering = ["title"]
        permissions = [
            ("review_work", "Can review works"),
        ]

    def __str__(self):
        return f"Title: {self.title}"

    def file_visible_to(self, user):
        """Whether `user`, who may be anonymous, may open the uploaded file."""
        return (
            self.is_approved
            or self.author.user_id == user.pk
            or user.has_perm("works.review_work")
        )


class Review(models.Model):
    reviewer = models.ForeignKey(Profile, on_delete=models.CASCADE)
    reviewed_on = models.DateTimeField(auto_now_add=True, null=True, blank=True)
    work_reviewed = models.ForeignKey(Work, on_delete=models.CASCADE)
    status = models.CharField(
        choices=(
            ("Approved", "Approved"),
            ("In Progress", "In Progress"),
            ("Not Approved", "Not Approved"),
        ),
        max_length=12,
        default="In Progress",
    )

    def __str__(self):
        return f"{self.reviewer}"
