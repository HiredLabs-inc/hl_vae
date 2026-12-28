from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from .forms import ReviewForm, WorkForm
from .models import Work


# Create your views here.
def home_view(request):
    """Homepage with the three most recently submitted approved works."""
    recent_works = (
        Work.objects.filter(is_approved=True)
        .select_related("author__user", "institution", "work_type")
        .order_by("-pk")[:3]
    )
    return render(request, "index.html", {"recent_works": recent_works})


def about_view(request):
    return render(request, "about.html")


def works_view(request):
    all_works = Work.objects.filter(is_approved=True).select_related(
        "author__user", "institution", "work_type"
    )
    return render(request, "works.html", {"all_works": all_works})


@require_safe
@never_cache  # on Cloud Run the redirect leads to a link that expires
def work_file_view(request, pk):
    """Redirect to a work's uploaded file, or 404 if it's not for this visitor."""
    work = get_object_or_404(Work.objects.select_related("author"), pk=pk)
    if not work.file or not work.file_visible_to(request.user):
        raise Http404
    return redirect(work.file.url)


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
    else:
        unapproved_works = Work.objects.filter(is_approved=False).select_related(
            "author__user", "institution", "work_type"
        )
    return render(request, "reviewer.html", {"unapproved_works": unapproved_works})


@login_required
@user_passes_test(is_reviewer)
def in_review(request, pk):
    work = get_object_or_404(Work, pk=pk)
    if request.method == "POST":
        form = ReviewForm(request.POST)
        if form.is_valid():
            review = form.save(commit=False)
            review.status = form.cleaned_data["status"]
            work.is_approved = review.status == "Approved"
            review.work_reviewed = work
            review.reviewer = request.user.profile
            review.save()
            work.save()
            form.save_m2m()
            return redirect("reviewer")
    else:
        form = ReviewForm()

    return render(request, "in_review.html", {"form": form, "work": work})
