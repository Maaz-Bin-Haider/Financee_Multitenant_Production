"""A PIN in place of the user name and password, on one phone (MOBILE_APP_PLAN.md, section 13).

Whoever has signed in may give their phone a PIN. The server then keeps a record
of that phone, and the phone a cookie that only the app's own addresses are sent.
The two together sign the person in again when their session has ended. The record
is a row among the sessions that signs nobody in by itself, so it needs no table
of its own, ends by itself, and goes when a person is signed out of all devices.
It stands there under another name than the cookie's value: as the cookie of a
session that value finds nothing, so no sign-in can take the record along and
make a second one of it, with five tries of its own.

What it does not outlive: five wrong tries in a row, another password, an account
that is switched off, and DAYS without the app. A password is then asked for.

A session of a phone with a PIN is the app's alone: a page of the website opened
in the same browser does not know it, and asks for the password (middleware.py).
"""
import re
import secrets
import time

from django.conf import settings
from django.contrib.auth import authenticate, get_user_model, login
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.sessions.models import Session
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac

COOKIE = "financee_go_phone"
PATH = "/mobile/"
DAYS = 90
TRIES = 5
JUST_NOW = 10 * 60  # so soon after the password, it is not asked for again

RECORD = "go_phone_record"   # in the phone's row: whose it is, and what its PIN is checked against
APP_ONLY = "go_phone"        # in a session: the app's alone
SIGNED_IN = "go_signed_in"   # in a session: when the password was given

SHAPE = re.compile(r"[0-9]{6}")
# The first ones anybody tries.
RUNS = ("01234567890", "09876543210")


def too_easy(pin):
    return len(set(pin)) == 1 or any(pin in run for run in RUNS)


def _peppered(user, pin):
    """What is hashed. Six digits are soon guessed from a hash alone; not without the server's key."""
    return salted_hmac("mobile.pin", f"{user.pk}:{pin}").hexdigest()


def _under(key):
    """The name of the record of the phone that has this cookie: 40 characters, as long as one may be."""
    return salted_hmac("mobile.phone", key).hexdigest()


def _row(request):
    key = request.COOKIES.get(COOKIE)
    return key and Session.objects.filter(session_key=_under(key), expire_date__gt=timezone.now()).first()


def _write(row, record):
    row.session_data = Session.objects.encode({RECORD: record})
    row.save(update_fields=["session_data", "expire_date"])


def _holds(record, user):
    """Whether the record is still this person's: the same password as then, and an account that is on."""
    return bool(user and user.is_active and constant_time_compare(record["auth"], user.get_session_auth_hash()))


def remembers(request):
    """Whether this phone has a PIN of the person signed in on it. Being used, it lives on."""
    row = _row(request)
    record = row and row.get_decoded().get(RECORD)
    if not record or record["user"] != request.user.pk or not _holds(record, request.user):
        return False
    if row.expire_date - timezone.now() < timezone.timedelta(days=DAYS - 1):
        Session.objects.filter(pk=row.pk).update(expire_date=timezone.now() + timezone.timedelta(days=DAYS))
    return True


def forget(request):
    Session.objects.filter(session_key=_under(request.COOKIES.get(COOKIE, ""))).delete()


def proved(request, asked):
    """Whether it is really they who set a PIN, and not somebody who found the app open: the password
    was given a moment ago, or is given now, or the PIN that this phone has already."""
    if time.time() - request.session.get(SIGNED_IN, 0) < JUST_NOW:
        return True
    password, old = asked.get("password"), asked.get("old")
    if isinstance(password, str) and password:
        return authenticate(request, username=request.user.get_username(), password=password) == request.user
    return isinstance(old, str) and tried(request, old)[0] == request.user


def set_up(request, pin):
    """Gives this phone a PIN, in place of one it may have. What the phone keeps as its cookie."""
    forget(request)
    key = secrets.token_urlsafe(32)
    record = {"user": request.user.pk, "auth": request.user.get_session_auth_hash(),
              "pin": make_password(_peppered(request.user, pin)), "wrong": 0}
    Session.objects.create(session_key=_under(key), session_data=Session.objects.encode({RECORD: record}),
                           expire_date=timezone.now() + timezone.timedelta(days=DAYS))
    request.session[APP_ONLY] = True
    return key


def tried(request, pin):
    """(whose PIN it is, or None; how many tries are left). At none the record is gone."""
    with transaction.atomic():
        # One try at a time, and counted before it is looked at.
        row = _row(request)
        row = row and Session.objects.select_for_update().filter(pk=row.pk).first()
        record = row and row.get_decoded().get(RECORD)
        if not record:
            return None, 0
        user = get_user_model().objects.filter(pk=record["user"]).first()
        if not _holds(record, user):
            row.delete()
            return None, 0
        if SHAPE.fullmatch(pin) and check_password(_peppered(user, pin), record["pin"]):
            row.expire_date = timezone.now() + timezone.timedelta(days=DAYS)
            _write(row, record | {"wrong": 0})
            return user, TRIES
        left = TRIES - record["wrong"] - 1
        if left <= 0:
            row.delete()
            return None, 0
        _write(row, record | {"wrong": record["wrong"] + 1})
        return None, left


def sign_in(request, user):
    login(request, user, backend=settings.AUTHENTICATION_BACKENDS[0])
    request.session[APP_ONLY] = True
    request.session.pop(SIGNED_IN, None)  # by the PIN, not by the password


def signed_in(sender, request, user, **kwargs):
    """After every sign-in. One by the website's form is a full one again, also in a browser whose
    last session was the app's alone."""
    if request is None or not hasattr(request, "session"):
        return
    request.session.pop(APP_ONLY, None)
    request.session[SIGNED_IN] = int(time.time())


def remember(response, key):
    response.set_cookie(COOKIE, key, max_age=DAYS * 24 * 60 * 60, path=PATH, httponly=True, samesite="Strict",
                        secure=bool(getattr(settings, "SESSION_COOKIE_SECURE", False)))
    return response


def forgotten(response):
    response.delete_cookie(COOKIE, path=PATH, samesite="Strict")
    return response
