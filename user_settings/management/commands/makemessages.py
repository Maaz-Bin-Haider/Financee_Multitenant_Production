"""Extract the app's explicit browser translation helpers as well as Django's."""
from django.core.management.commands.makemessages import Command as DjangoCommand
from pathlib import Path
import re


class Command(DjangoCommand):
    xgettext_options = DjangoCommand.xgettext_options + [
        "--keyword=financeeGettext", "--keyword=financeeHtml", "--keyword=financeeFormat", "--keyword=t",
    ]

    def handle(self, *args, **options):
        # Django's djangojs domain scans .js files; include the existing inline
        # scripts without moving or executing them. The temporary source never
        # ships and is removed even if extraction fails.
        inline = Path("user_settings/inline_catalog.js")
        if options.get("domain") != "djangojs":
            return super().handle(*args, **options)
        if inline.exists():
            raise RuntimeError("Refusing to overwrite an existing inline catalogue source.")
        scripts = []
        for template in sorted(Path("templates").rglob("*.html")):
            if "admin" in template.parts:
                continue
            for script in re.findall(r"<script\b[^>]*>([\s\S]*?)</script>", template.read_text(), re.I):
                script = re.sub(r"{%[\s\S]*?%}|{{[\s\S]*?}}", "", script)
                scripts.append(script)
        try:
            inline.write_text("\n;\n".join(scripts), encoding="utf-8")
            return super().handle(*args, **options)
        finally:
            inline.unlink(missing_ok=True)
