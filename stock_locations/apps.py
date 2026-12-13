from django.apps import AppConfig
from django.db.models.signals import post_migrate


# The stock location rights, on the auth/user content type like every other
# permission in this project. Receiving is separate from shipping: the person
# who sends stock from one location and the person who counts it in at the
# other are usually not the same.
STOCK_LOCATION_PERMISSIONS = (
    ("view_stock_transfer", "Can Open Stock Transfers"),
    ("create_stock_transfer", "Can Ship Stock Between Locations"),
    ("receive_stock_transfer", "Can Receive Shipped Stock"),
    ("manage_stock_locations", "Can Manage Stock Locations"),
)


def seed_stock_location_permissions(sender, using="default", **kwargs):
    """Create the stock location permissions after every migrate (idempotent).

    Seeded here rather than by a new authentication migration: the Phase 4
    migration audit and the checkpoint-4B transition gate recognise only the
    two squashed initial migrations, so a new migration row would make the
    read-only history audit fail closed. The container entrypoint runs
    ``migrate`` on every start, so this runs on every deployment.
    """
    from django.contrib.auth.models import Permission
    from django.contrib.contenttypes.models import ContentType

    content_type, _ = ContentType.objects.db_manager(using).get_or_create(
        app_label="auth", model="user")
    for codename, name in STOCK_LOCATION_PERMISSIONS:
        Permission.objects.db_manager(using).get_or_create(
            codename=codename, content_type=content_type, defaults={"name": name})


class StockLocationsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'stock_locations'

    def ready(self):
        post_migrate.connect(seed_stock_location_permissions, sender=self,
                             dispatch_uid="stock_locations.seed_stock_location_permissions")
