from django.contrib import messages
from django.contrib.auth import logout
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_POST

from accounts.forms import ProfileForm
from accounts.selectors import profile_for, public_shelves, public_tracks
from accounts.services import profile_update
from catalogue.selectors import present_works
from common.http import login_required
from common.languages import reading_languages
from tracks.models import Track
from tracks.selectors import tracks_for_cards


def profile(request, handle: str):
    reader = profile_for(handle=handle)
    if reader is None:
        raise Http404("No reader with that name.")
    languages = reading_languages(request)
    shelves = public_shelves(user=reader)
    tracks = public_tracks(user=reader)
    return render(
        request,
        "accounts/profile.html",
        {
            "reader": reader,
            "reading": present_works(works=shelves["reading"], languages=languages),
            "finished": present_works(works=shelves["finished"], languages=languages),
            "tracks": {key: _track_cards(rows) for key, rows in tracks.items()},
        },
    )


def _track_cards(rows):
    if not rows:
        return []
    prepared = {track.id: track for track in tracks_for_cards(Track.objects.filter(id__in=[row.id for row in rows]))}
    return [prepared[row.id] for row in rows if row.id in prepared]


@login_required
@require_http_methods(["GET", "POST"])
def settings(request):
    user = request.user
    if request.method == "POST":
        form = ProfileForm(request.POST, request.FILES)
        if form.is_valid():
            profile_update(user=user, data=form.cleaned_data)
            messages.success(request, "Settings saved.")
            return redirect("accounts:settings")
    else:
        form = ProfileForm(
            initial={
                "name": user.name,
                "tagline": user.tagline,
                "location": user.location,
                "bio": user.bio,
                "languages": ", ".join(user.languages),
                "study_fields": ", ".join(user.study_fields),
                "site_language": user.site_language,
                "reading_languages": ", ".join(user.reading_languages),
            }
        )
    return render(request, "accounts/settings.html", {"form": form})


PROVIDERS = {"google": "Google", "facebook": "Facebook"}


@require_POST
def provider_unavailable(request, provider: str):
    name = PROVIDERS.get(provider)
    if name is None:
        raise Http404("No such sign-in method.")
    messages.info(request, f"Signing in with {name} is not configured.")
    allowed = {reverse("account_login"), reverse("account_signup")}
    next_url = request.POST.get("next", "")
    return redirect(next_url if next_url in allowed else reverse("account_login"))


@login_required
@require_POST
def delete_account(request):
    if request.POST.get("confirm", "").strip().lower() != request.user.email.lower():
        messages.error(request, "Type your email address to confirm.")
        return redirect("accounts:settings")
    user = request.user
    logout(request)
    user.delete()
    messages.info(request, "Your account has been deleted.")
    return redirect("home")
