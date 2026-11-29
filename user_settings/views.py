"""Personal display preferences; never change company or accounting settings."""
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.utils import translation
from django.utils.cache import patch_vary_headers
from django.utils.translation import gettext
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods


@login_required
@never_cache
@require_http_methods(["GET", "POST"])
def settings_page(request):
    error = None
    if request.method == "POST":
        language = request.POST.get("language", "")
        if language not in dict(settings.LANGUAGES):
            error = gettext("Please select a supported language.")
        else:
            response = redirect("user_settings:settings")
            response.set_cookie(
                settings.LANGUAGE_COOKIE_NAME, language,
                max_age=settings.LANGUAGE_COOKIE_AGE,
                path=settings.LANGUAGE_COOKIE_PATH,
                domain=settings.LANGUAGE_COOKIE_DOMAIN,
                secure=request.is_secure(), httponly=True, samesite="Lax",
            )
            patch_vary_headers(response, ("Cookie",))
            return response
    return render(request, "settings_templates/settings.html", {
        "selected_language": translation.get_language(),
        "settings_error": error,
    }, status=400 if error else 200)
