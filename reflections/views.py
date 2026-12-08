from django.contrib import messages
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST

from catalogue.models import Work
from catalogue.selectors import present_work, search_works
from common.http import login_required
from common.languages import reading_languages
from reflections.forms import ReflectionForm
from reflections.models import Reflection
from reflections.services import reflection_delete, reflection_save


def detail(request, slug: str):
    reflection = get_object_or_404(Reflection.objects.select_related("user", "work"), slug=slug)
    if reflection.status != Reflection.Status.PUBLISHED and not _is_author(request, reflection):
        raise Http404("No reflection with that name.")
    languages = reading_languages(request)
    return render(
        request,
        "reflections/detail.html",
        {"reflection": reflection, "book": present_work(reflection.work, languages=languages)},
    )


@login_required
@require_http_methods(["GET", "POST"])
def edit(request, slug: str | None = None):
    reflection = None
    if slug is not None:
        reflection = get_object_or_404(Reflection, slug=slug, user=request.user)
    if request.method == "POST":
        form = ReflectionForm(request.POST)
        if form.is_valid():
            work = Work.objects.filter(slug=form.cleaned_data["work"]).first()
            if work is None:
                form.add_error("work", "Choose a book from the catalogue.")
            else:
                saved = reflection_save(
                    user=request.user,
                    work=work,
                    title=form.cleaned_data["title"],
                    body=form.cleaned_data["body"],
                    status=form.cleaned_data["status"],
                    reflection=reflection,
                )
                messages.success(request, "Reflection saved.")
                return redirect(saved)
    elif reflection is not None:
        form = ReflectionForm(
            initial={
                "work": reflection.work.slug,
                "title": reflection.title,
                "body": reflection.body,
                "status": reflection.status,
            }
        )
    else:
        initial = {"status": Reflection.Status.DRAFT}
        preset = request.GET.get("book", "")
        if preset:
            initial["work"] = preset
        form = ReflectionForm(initial=initial)
    return render(
        request,
        "reflections/edit.html",
        {"form": form, "reflection": reflection},
    )


@login_required
def search(request):
    languages = reading_languages(request)
    from catalogue.selectors import present_works

    found = search_works(query=request.GET.get("q", ""), limit=8, cards=True)
    return render(
        request,
        "reflections/search_results.html",
        {"books": present_works(works=found, languages=languages)},
    )


@login_required
@require_POST
def delete(request, slug: str):
    reflection = get_object_or_404(Reflection, slug=slug, user=request.user)
    reflection_delete(user=request.user, reflection=reflection)
    messages.info(request, "Reflection deleted.")
    return redirect("accounts:profile", handle=request.user.handle)


def _is_author(request, reflection: Reflection) -> bool:
    return request.user.is_authenticated and reflection.user_id == request.user.id
