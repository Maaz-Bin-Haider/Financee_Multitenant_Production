"""Translate response messages without changing database data or protocol keys."""
import re

from django.utils.translation import gettext

from .database_messages import DATABASE_MESSAGES


def _pattern(message):
    parts = re.split(r"(%\(value\d+\)s)", message)
    return re.compile("^" + "".join(
        "(?P<" + part[2:-2] + ">.*?)" if part.startswith("%(value")
        else re.escape(part.replace("%%", "%")) for part in parts
    ) + "$")


_DYNAMIC_MESSAGES = tuple((message, _pattern(message)) for message in DATABASE_MESSAGES if "%(value" in message)


def localize_message(message):
    if not isinstance(message, str) or not message:
        return message
    translated = gettext(message)
    if translated != message:
        return translated
    if len(message) > 4096:
        return message
    for template, pattern in _DYNAMIC_MESSAGES:
        match = pattern.fullmatch(message)
        if match:
            return gettext(template) % match.groupdict()
    return message


def localize_response_messages(payload):
    """Only response-level messages; never walk document rows or user data."""
    if not isinstance(payload, dict):
        return payload
    result = dict(payload)
    for key in ("message", "error"):
        if key in result:
            result[key] = localize_message(result[key])
    if isinstance(result.get("result"), dict) and result["result"].get("status") in ("success", "error"):
        result["result"] = localize_response_messages(result["result"])
    return result
