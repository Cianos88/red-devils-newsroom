from django.contrib.auth import get_user_model
from django.db.models.signals import post_migrate, post_save
from django.dispatch import receiver

from .access import configure_role_groups, sync_user_role_group


@receiver(post_migrate)
def create_role_groups(sender, **kwargs):
    """Set up the role groups once Django creates model permissions."""
    configure_role_groups(sender, **kwargs)


@receiver(post_save, sender=get_user_model())
def update_user_role_group(sender, instance, **kwargs):
    """Assign each account to the group for its current role."""
    sync_user_role_group(sender, instance, **kwargs)
