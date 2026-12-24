"""A lost phone: one person's sign-ins, and the PINs of their phones, all ended at once from the admin panel."""
from importlib import import_module

from django.conf import settings
from django.contrib.auth import SESSION_KEY
from django.contrib.sessions.models import Session
from django.utils import timezone

from . import pin


def sign_out_everywhere(user):
    """Ends every sign-in of this person, in the phone app and on the website, and makes the server
    forget their phones: a PIN opens none of them again. How many sign-ins there were."""
    store = import_module(settings.SESSION_ENGINE).SessionStore
    theirs, phones = [], []
    for one in Session.objects.filter(expire_date__gt=timezone.now()).iterator():
        held = one.get_decoded()
        if held.get(SESSION_KEY) == str(user.pk):
            theirs.append(one.session_key)
        elif held.get(pin.RECORD, {}).get("user") == user.pk:
            phones.append(one.session_key)
    for key in theirs:
        store(key).delete()
    Session.objects.filter(session_key__in=phones).delete()
    return len(theirs)
