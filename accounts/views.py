from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .forms import ProfileForm
from .models import Profile

# Session flag set when the "complete your profile" banner is dismissed.
SESSION_BANNER_DISMISSED = "profile_banner_dismissed"


@login_required
def profile_view(request):
    profile, _ = Profile.objects.get_or_create(user=request.user)
    return render(request, "accounts/profile_view.html", {"profile": profile})


@login_required
def profile_edit(request):
    form = ProfileForm(request.POST or None, instance=request.user)
    next_url = _safe_next(request, request.POST.get("next") or request.GET.get("next"))
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Your profile was saved.")
        return redirect(next_url or "accounts:profile_view")
    return render(
        request, "accounts/profile_edit.html", {"form": form, "next": next_url}
    )


def _safe_next(request, next_url):
    """next_url if it points at this site, else an empty string."""
    if next_url and url_has_allowed_host_and_scheme(
        next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return next_url
    return ""


@require_POST
def dismiss_profile_banner(request):
    # Hidden for the rest of this session only.
    request.session[SESSION_BANNER_DISMISSED] = True
    next_url = request.POST.get("next", "")
    if not url_has_allowed_host_and_scheme(
        next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        next_url = "home"
    return redirect(next_url)
