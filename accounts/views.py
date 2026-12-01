from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from .forms import UserRegistrationForm
from .models import Profile


def signup(request):
    if request.method == "POST":
        form = UserRegistrationForm(request.POST)
        if form.is_valid():
            form.save()

            return redirect("home")

    else:
        form = UserRegistrationForm()
    context = {"signup_form": form}
    return render(request, "registration/signup.html", context)


@login_required
def profile_view(request):
    user_profile = Profile.objects.all().filter(user=request.user).values()
    context = {"user_profile": user_profile}

    return render(request, "accounts/profile_view.html", context)
