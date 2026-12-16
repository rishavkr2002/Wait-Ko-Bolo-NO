"""Object-level permission classes and helpers for Wait Ko Bolo NO (WKBN)."""

from rest_framework import permissions

from .models import StaffMember


def get_active_staff_membership(user, organization):
    """Return the user's active StaffMember record for an organization, if any."""
    if not user or not user.is_authenticated or organization is None:
        return None
    return StaffMember.objects.filter(
        organization=organization,
        user=user,
        is_active=True,
    ).first()


def user_owns_organization(user, organization) -> bool:
    """Return True if the authenticated user owns the organization."""
    return bool(
        user
        and user.is_authenticated
        and organization is not None
        and organization.owner_id == user.id
    )


def user_can_view_organization(user, organization) -> bool:
    """Allow organization owners and active staff to view organization resources."""
    return user_owns_organization(user, organization) or (
        get_active_staff_membership(user, organization) is not None
    )


def user_can_manage_queues(user, organization) -> bool:
    """Allow organization owners and MANAGER staff to configure/pause queues."""
    if user_owns_organization(user, organization):
        return True
    staff = get_active_staff_membership(user, organization)
    return bool(staff and staff.role == StaffMember.Role.MANAGER)


def user_can_operate_queue(user, queue) -> bool:
    """Allow owners, managers, or counter-assigned staff to operate tokens."""
    if queue is None or queue.organization is None:
        return False
    if user_can_manage_queues(user, queue.organization):
        return True
    staff = get_active_staff_membership(user, queue.organization)
    if not staff:
        return False
    if queue.counter_id is not None:
        return staff.counters.filter(pk=queue.counter_id, is_active=True).exists()
    return staff.counters.filter(is_active=True).exists()


class IsOrganizationOwner(permissions.BasePermission):
    """Allow full access only to the organization owner; active staff may read."""

    message = 'You do not have permission to access this organization.'

    def has_object_permission(self, request, view, obj) -> bool:
        if request.method in permissions.SAFE_METHODS:
            return user_can_view_organization(request.user, obj)
        return user_owns_organization(request.user, obj)


class IsCounterOwnerOrMemberReadOnly(permissions.BasePermission):
    """Allow org members to view counters; only owners/managers can modify."""

    message = 'You do not have permission to manage this service counter.'

    def has_object_permission(self, request, view, obj) -> bool:
        if request.method in permissions.SAFE_METHODS:
            return user_can_view_organization(request.user, obj.organization)
        return user_owns_organization(request.user, obj.organization)


class IsStaffOrganizationOwner(permissions.BasePermission):
    """Allow only the organization owner to manage staff records."""

    message = 'Only the organization owner can manage staff members.'

    def has_object_permission(self, request, view, obj) -> bool:
        return user_owns_organization(request.user, obj.organization)


class IsQueueOwner(permissions.BasePermission):
    """Allow org members to read queues; owners/managers to configure/delete."""

    message = 'You do not have permission to manage this queue.'

    def has_object_permission(self, request, view, obj) -> bool:
        if request.method in permissions.SAFE_METHODS:
            return user_can_view_organization(request.user, obj.organization)
        return user_can_manage_queues(request.user, obj.organization)


class CanOperateQueue(permissions.BasePermission):
    """Allow owners, managers, and assigned counter staff to operate tokens."""

    message = 'You do not have permission to perform queue token operations.'

    def has_object_permission(self, request, view, obj) -> bool:
        return user_can_operate_queue(request.user, obj)
