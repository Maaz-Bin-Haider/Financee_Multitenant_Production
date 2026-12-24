from django.apps import AppConfig
from django.db.models.signals import post_migrate


def seed_phone_app_permission(sender, using="default", **kwargs):
    """Create the right to use the phone app, after every migrate (idempotent). It is given to nobody.

    Seeded here rather than by a new authentication migration, like the draft,
    report email, activity, stock location and invoice PDF rights: the Phase 4
    migration audit recognises only the squashed initial migrations.
    """
    from django.contrib.auth.models import Permission
    from django.contrib.contenttypes.models import ContentType

    content_type, _ = ContentType.objects.db_manager(using).get_or_create(app_label="auth", model="user")
    Permission.objects.db_manager(using).get_or_create(
        codename="use_mobile_app", content_type=content_type,
        defaults={"name": "Can use the phone app"})


class MobileConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'mobile'

    def ready(self):
        post_migrate.connect(seed_phone_app_permission, sender=self,
                             dispatch_uid="mobile.seed_phone_app_permission")
        from django.contrib.auth.signals import user_logged_in
        from .pin import signed_in
        user_logged_in.connect(signed_in, dispatch_uid="mobile.signed_in")
