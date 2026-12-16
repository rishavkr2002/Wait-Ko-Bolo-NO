"""Object-level permission classes for Wait Ko Bolo NO (WKBN)."""

from rest_framework import permissions


class IsOrganizationOwner(permissions.BasePermission):
    """Allow access only to the user who owns the organization."""

    message = 'You do not have permission to access this organization.'

    def has_object_permission(self, request, view, obj) -> bool:
        return bool(
            request.user
            and request.user.is_authenticated
            and obj.owner_id == request.user.id
        )


class IsQueueOwner(permissions.BasePermission):
    """Allow access only to the owner of the queue's organization."""

    message = 'You do not have permission to manage this queue.'

    def has_object_permission(self, request, view, obj) -> bool:
        return bool(
            request.user
            and request.user.is_authenticated
            and obj.organization is not None
            and obj.organization.owner_id == request.user.id
        )
