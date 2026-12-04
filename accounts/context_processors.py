"""Template context for every page (DES-012)."""

from .models import Profile
from .views import SESSION_BANNER_DISMISSED


def profile_banner(request):
    """show_profile_banner: a logged-in user whose profile is incomplete and who
    hasn't dismissed the banner this session."""
    user = getattr(request, "user", None)
    if (
        user is None
        or not user.is_authenticated
        or request.session.get(SESSION_BANNER_DISMISSED)
    ):
        return {"show_profile_banner": False}
    profile, _ = Profile.objects.get_or_create(user=user)
    return {"show_profile_banner": not profile.is_complete}
