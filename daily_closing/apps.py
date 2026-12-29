from django.apps import AppConfig
from django.db.models.signals import post_migrate


# Looking and closing are separate: who counts the cash is not always who may
# read the day, and the other way round. Both are given to nobody.
DAILY_CLOSING_PERMISSIONS = (
    ("view_daily_closing", "Can View Daily Closing"),
    ("close_daily_cash", "Can Count Cash And Close The Day"),
)


def seed_daily_closing_permissions(sender, using="default", **kwargs):
    """Create the daily closing permissions after every migrate (idempotent).

    Seeded here rather than by a new authentication migration, like the stock
    location permissions: a new migration row would make the read-only
    migration-history audit fail closed.
    """
    from django.contrib.auth.models import Permission
    from django.contrib.contenttypes.models import ContentType

    content_type, _ = ContentType.objects.db_manager(using).get_or_create(
        app_label="auth", model="user")
    for codename, name in DAILY_CLOSING_PERMISSIONS:
        Permission.objects.db_manager(using).get_or_create(
            codename=codename, content_type=content_type, defaults={"name": name})


class DailyClosingConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "daily_closing"

    def ready(self):
        post_migrate.connect(seed_daily_closing_permissions, sender=self,
                             dispatch_uid="daily_closing.seed_daily_closing_permissions")
