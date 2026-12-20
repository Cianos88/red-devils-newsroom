from rest_framework.permissions import BasePermission

from .models import User


class IsReader(BasePermission):
    """Allow access only to reader accounts."""

    def has_permission(self, request, view):
        """Return whether the account has the reader role."""
        return bool(
            request.user.is_authenticated
            and request.user.role == User.Role.READER
        )


class IsJournalist(BasePermission):
    """Allow access only to journalist accounts."""

    def has_permission(self, request, view):
        """Return whether the account has the journalist role."""
        return bool(
            request.user.is_authenticated
            and request.user.role == User.Role.JOURNALIST
        )


class IsEditor(BasePermission):
    """Allow access only to editor accounts."""

    def has_permission(self, request, view):
        """Return whether the account has the editor role."""
        return bool(
            request.user.is_authenticated
            and request.user.role == User.Role.EDITOR
        )


class IsJournalistOrEditor(BasePermission):
    """Allow journalists and editors to manage newsletters."""

    def has_permission(self, request, view):
        """Return whether the account may curate newsroom content."""
        return bool(
            request.user.is_authenticated
            and request.user.role in {User.Role.JOURNALIST, User.Role.EDITOR}
        )
