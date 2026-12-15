from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from .forms import WorkForm
from .models import Work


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


def _redirect_to_complete_profile(request):
    """Send a user with an incomplete profile to fill it in, then back here."""
    messages.info(
        request,
        "Add your first and last name before submitting a work, so it can be "
        "credited to you.",
    )
    query = urlencode({"next": reverse("submit_a_work")})
    return redirect(f"{reverse('accounts:profile_edit')}?{query}")


@login_required
def submit_a_work_view(request):
    if not request.user.profile.is_complete:
        return _redirect_to_complete_profile(request)

    if request.method == "POST":
        form = WorkForm(request.POST, request.FILES)
        if form.is_valid():
            work = form.save(commit=False)
            work.author = request.user.profile
            work.save()
            form.save_m2m()
            messages.success(
                request,
                f"Thank you! \u201c{work.title}\u201d has been submitted for review.",
            )
            return redirect("submit_a_work_done", pk=work.pk)
        messages.error(
            request, "Your work wasn't submitted. Please fix the errors below."
        )
    else:
        form = WorkForm()

    return render(request, "submit_a_work.html", {"form": form})


@login_required
def submit_a_work_done_view(request, pk):
    """Confirmation page for a work the current user just submitted."""
    work = get_object_or_404(Work, pk=pk, author__user=request.user)
    return render(request, "submit_a_work_done.html", {"work": work})


def is_reviewer(user):
    if not user.has_perm("works.review_work"):
        raise PermissionDenied
    else:
        return True


@login_required
@user_passes_test(is_reviewer)
def reviewer_view(request):
    if not request.user.has_perm("works.review_work"):
        return redirect("accounts:profile_edit")
    return render(request, "reviewer.html")
