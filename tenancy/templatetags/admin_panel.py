"""Where the admin panel's pages show each fieldset (see tenancy/admin.py and financee/admin_site.py)."""

from django import template

from tenancy.admin import MODULES_FIELDSET

register = template.Library()
SHORT = {MODULES_FIELDSET: "How this company works", "Export & documents": "PDF, Excel and files"}


def _tab(fieldset):
    return next((name[4:] for name in fieldset.classes.split() if name.startswith("tab-")), "")


@register.filter
def in_tab(adminform, tab):
    """The fieldsets of one tab. One without a tab is in the first ("overview" or "details"), never lost."""
    first = tab in ("overview", "details")
    return [fieldset for fieldset in adminform if _tab(fieldset) == tab or first and not _tab(fieldset)]


@register.filter
def short_name(fieldset):
    name = (fieldset.name or "").removeprefix("Features — ")
    return SHORT.get(fieldset.name) or SHORT.get(name) or name


@register.simple_tag
def option_groups(adminform):
    """The options in groups: the main ones together, then each list of features."""
    main, groups = [], []
    for fieldset in in_tab(adminform, "options"):
        if "opt-main" in fieldset.classes.split():
            main.append(fieldset)
        else:
            groups.append({"key": f"list{len(groups) + 1}", "label": short_name(fieldset), "fieldsets": [fieldset]})
    return [{"key": "main", "label": "Main options", "fieldsets": main}, *groups]
