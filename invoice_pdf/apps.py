from django.apps import AppConfig
from django.db.models.signals import post_migrate


def seed_invoice_pdf_permission(sender, using="default", **kwargs):
    """Create the right to change the Invoice PDF settings, after every migrate (idempotent).

    Seeded here rather than by a new authentication migration, like the draft,
    report email, activity and stock location rights: the Phase 4 migration
    audit recognises only the squashed initial migrations.
    """
    from django.contrib.auth.models import Permission
    from django.contrib.contenttypes.models import ContentType

    content_type, _ = ContentType.objects.db_manager(using).get_or_create(app_label="auth", model="user")
    Permission.objects.db_manager(using).get_or_create(
        codename="manage_invoice_pdf", content_type=content_type,
        defaults={"name": "Can Change Invoice PDF Details and Ready Texts"})


class InvoicePdfConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'invoice_pdf'

    def ready(self):
        post_migrate.connect(seed_invoice_pdf_permission, sender=self,
                             dispatch_uid="invoice_pdf.seed_invoice_pdf_permission")
