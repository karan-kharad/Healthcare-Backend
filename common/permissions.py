from rest_framework import permissions


class IsOwner(permissions.BasePermission):
    """Allow access only to authenticated users who own the resource via `created_by`."""

    message = "You do not have permission to access this resource."

    def has_permission(self, request, view) -> bool:
        return bool(request.user and request.user.is_authenticated)

    def has_object_permission(self, request, view, obj) -> bool:
        return getattr(obj, "created_by_id", None) == request.user.id


class IsCreatorOrAdminOrReadOnly(permissions.BasePermission):
    """
    Allow authenticated users read access; allow write access only to the
    creator (`created_by`) or an administrator (`is_staff` / `is_superuser`).
    """

    message = "Only the creator or an administrator can modify or delete this record."

    def has_permission(self, request, view) -> bool:
        return bool(request.user and request.user.is_authenticated)

    def has_object_permission(self, request, view, obj) -> bool:
        if request.method in permissions.SAFE_METHODS:
            return True
        return bool(
            request.user.is_staff
            or request.user.is_superuser
            or getattr(obj, "created_by_id", None) == request.user.id
        )


class IsMappingPatientOwner(permissions.BasePermission):
    """Allow access only to the owner of the patient linked to a doctor mapping."""

    message = "You do not have permission to manage mappings for this patient."

    def has_permission(self, request, view) -> bool:
        return bool(request.user and request.user.is_authenticated)

    def has_object_permission(self, request, view, obj) -> bool:
        patient = getattr(obj, "patient", None)
        return bool(patient is not None and patient.created_by_id == request.user.id)
