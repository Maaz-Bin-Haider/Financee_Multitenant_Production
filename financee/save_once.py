"""One press of Save makes one entry.

Every save a screen sends carries a key of its own (static/js/save_once.js). A key that comes back is
the same save sent again, by a second press or after an answer that never arrived: the first answer is
given again and nothing more is saved. Two saves that only look alike have two keys, and a save that was
refused gives its key back. A request without a key is saved the way it always was.

The keys live in the shared cache, so they hold across the workers when REDIS_URL is set.
"""

import functools
import json
import re

from django.contrib import messages
from django.core.cache import cache
from django.http import HttpResponse, HttpResponseRedirect, JsonResponse
from django.shortcuts import redirect
from django.utils.translation import gettext

KEY = re.compile(r"[0-9a-f]{32}")
SAVING, SAVED = {"saving": True}, {"saved": True}
SAVING_SECONDS = 5 * 60  # longer than any save takes, for a worker that died in the middle of one
SAVED_SECONDS = 24 * 60 * 60


def save_once(view):
    """Answer a save that was already made instead of making it twice."""
    @functools.wraps(view)
    def wrapper(request, *args, **kwargs):
        if request.method != "POST":
            return view(request, *args, **kwargs)
        in_form = "X-Save-Key" not in request.headers
        key = request.POST.get("save_key", "") if in_form else request.headers["X-Save-Key"]
        if not KEY.fullmatch(key):
            return view(request, *args, **kwargs)

        name = f"save-once:{request.tenant_schema}:{request.user.pk}:{key}"
        if not cache.add(name, SAVING, SAVING_SECONDS):
            return _again(request, in_form, cache.get(name) or SAVING)
        answer = None
        try:
            response = view(request, *args, **kwargs)
            answer = _saved(request, response)
        finally:
            if answer is None:
                cache.delete(name)
            else:
                cache.set(name, answer, SAVED_SECONDS)
        return response
    return wrapper


def _saved(request, response):
    """What to answer if this save comes again, or None when nothing was saved."""
    if isinstance(response, HttpResponseRedirect):
        said = messages.get_messages(request)
        saved = any(message.level == messages.SUCCESS for message in said)
        said.used = False  # only looked at: the next page still shows them
        return SAVED if saved else None
    if response.status_code != 200 or not response.get("Content-Type", "").startswith("application/json"):
        return None
    content = response.content.decode()
    data = json.loads(content)
    return {"content": content} if data.get("success") is True or data.get("status") == "success" else None


def _again(request, in_form, answer):
    if "content" in answer:
        response = HttpResponse(answer["content"], content_type="application/json")
        response.saved_before = True  # Team Activity has it already
        return response
    if answer == SAVED:
        text = gettext("This was already saved, so it was not saved again. For a second one like it, start a new entry.")
    else:
        text = gettext("This is still being saved. Wait a moment and look at the last entry before you save again.")
    if in_form:
        messages.warning(request, text)
        return redirect(request.path)
    return JsonResponse({"success": False, "status": "error", "message": text}, status=409)
