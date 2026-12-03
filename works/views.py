from django.contrib.auth.decorators import login_required, user_passes_test
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect, render

from accounts.models import Profile

from .forms import WorkForm
from .models import Author


# Create your views here.
def home_view(request):
    return render(request, "index.html")


def about_view(request):
    return render(request, "about.html")


def works_view(request):
    # db logic to get all approved works
    # approved_works = SQL command-- FROM SELECT WHERE
    approved_works = [1, 2, 3]
    context = {"work_number_1": approved_works}
    return render(request, "works.html", context)


@login_required
def submit_a_work_view(request):
    if request.method == "POST":
        form = WorkForm(request.POST, request.FILES)
        if form.is_valid():
            work = form.save(commit=False)
            profile = Profile.objects.get(user=request.user)
            work.author = Author.objects.get(name=profile)
            work.save()
            form.save_m2m()
            return redirect("/")
        else:
            print(form.errors)
    else:
        form = WorkForm()

    return render(request, "submit_a_work.html", {"form": form})


def is_reviewer(user):
    if user.groups.filter(name="Reviewer").exists():
        return True
    raise PermissionDenied


@login_required
@user_passes_test(is_reviewer)
def reviewer_view(request):
    return render(request, "reviewer.html")
