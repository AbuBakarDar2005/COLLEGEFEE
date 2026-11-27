"""
Audit logging helper functions for Govt. Islamia Graduate College Fee System.
"""
from core.models import AuditLog


def log_audit(request, action, model_name, object_id='', detail='', old_values=None, new_values=None):
    """
    Creates an immutable AuditLog record for the action.
    """
    user = request.user if (request and hasattr(request, 'user') and request.user.is_authenticated) else None
    ip_address = getattr(request, 'client_ip', None) if request else None

    if old_values is None:
        old_values = {}
    if new_values is None:
        new_values = {}

    return AuditLog.objects.create(
        user=user,
        action=action,
        model_name=model_name,
        object_id=str(object_id),
        detail=detail,
        old_values=old_values,
        new_values=new_values,
        ip_address=ip_address
    )
