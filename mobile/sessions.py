"""A lost phone: one person's sign-ins, all ended at once from the admin panel."""
from importlib import import_module

from django.conf import settings
from django.contrib.auth import SESSION_KEY
from django.contrib.sessions.models import Session
from django.utils import timezone


def sign_out_everywhere(user):
    """Ends every sign-in of this person, in the phone app and on the website. How many there were."""
    store = import_module(settings.SESSION_ENGINE).SessionStore
    theirs = [one.session_key for one in Session.objects.filter(expire_date__gt=timezone.now()).iterator()
              if one.get_decoded().get(SESSION_KEY) == str(user.pk)]
    for key in theirs:
        store(key).delete()
    return len(theirs)
