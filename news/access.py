from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType

from .models import User

ROLE_PERMISSIONS = {
    User.Role.READER: [
        "view_article",
        "view_newsletter",
        "view_publisher",
    ],
    User.Role.JOURNALIST: [
        "view_article",
        "add_article",
        "change_article",
        "delete_article",
        "view_newsletter",
        "add_newsletter",
        "change_newsletter",
        "delete_newsletter",
        "view_publisher",
    ],
    User.Role.EDITOR: [
        "view_article",
        "change_article",
        "delete_article",
        "approve_article",
        "view_newsletter",
        "add_newsletter",
        "change_newsletter",
        "delete_newsletter",
        "view_publisher",
        "add_publisher",
        "change_publisher",
        "view_approvedarticlelog",
    ],
}


def group_name_for_role(role):
    """Return the Django group name used for a user role."""
    return role.title()


def configure_role_groups(sender, **kwargs):
    """Create role groups and attach their model permissions after migrations."""
    if sender.label != "news":
        return

    content_types = ContentType.objects.filter(app_label="news")
    for role, permission_codes in ROLE_PERMISSIONS.items():
        group, _ = Group.objects.get_or_create(name=group_name_for_role(role))
        group.permissions.set(
            Permission.objects.filter(
                content_type__in=content_types,
                codename__in=permission_codes,
            )
        )


def sync_user_role_group(sender, instance, **kwargs):
    """Keep the user's Django group aligned with their role field."""
    group, _ = Group.objects.get_or_create(name=group_name_for_role(instance.role))
    instance.groups.set([group])
    if instance.role != User.Role.READER:
        instance.subscribed_publishers.clear()
        instance.subscribed_journalists.clear()
    if instance.role != User.Role.JOURNALIST:
        instance.followers.clear()
