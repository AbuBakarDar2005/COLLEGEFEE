"""
Role definitions and permission decorators for Govt. Islamia Graduate College Fee System.
Roles enforced via Django Groups:
1. Principal
2. Accountant
3. Clerk
4. Student
"""
from functools import wraps
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from django.contrib import messages
from django.contrib.auth.mixins import AccessMixin

ROLE_PRINCIPAL = 'Principal'
ROLE_ACCOUNTANT = 'Accountant'
ROLE_CLERK = 'Clerk'
ROLE_STUDENT = 'Student'

ALL_STAFF_ROLES = [ROLE_PRINCIPAL, ROLE_ACCOUNTANT, ROLE_CLERK]
ADMIN_STAFF_ROLES = [ROLE_PRINCIPAL, ROLE_ACCOUNTANT]


def get_user_role(user):
    """Return primary role string for a given user."""
    if not user.is_authenticated:
        return None
    if user.is_superuser:
        return ROLE_PRINCIPAL
    groups = list(user.groups.values_list('name', flat=True))
    for role in [ROLE_PRINCIPAL, ROLE_ACCOUNTANT, ROLE_CLERK, ROLE_STUDENT]:
        if role in groups:
            return role
    return None


def user_has_role(user, *role_names):
    """Check if user belongs to any of the specified roles."""
    if not user.is_authenticated:
        return False
    if user.is_superuser and ROLE_PRINCIPAL in role_names:
        return True
    return user.groups.filter(name__in=role_names).exists()


def is_principal(user):
    return user_has_role(user, ROLE_PRINCIPAL) or (user.is_authenticated and user.is_superuser)


def is_accountant(user):
    return user_has_role(user, ROLE_ACCOUNTANT)


def is_clerk(user):
    return user_has_role(user, ROLE_CLERK)


def is_student(user):
    return user_has_role(user, ROLE_STUDENT)


def is_staff_member(user):
    return user_has_role(user, *ALL_STAFF_ROLES) or (user.is_authenticated and user.is_superuser)


def role_required(*allowed_roles):
    """
    Decorator for views that checks whether a user has at least one of the allowed roles.
    Raises PermissionDenied (HTTP 403) if unauthorized.
    """
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped_view(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect('core:login')
            if request.user.is_superuser:
                return view_func(request, *args, **kwargs)
            if not user_has_role(request.user, *allowed_roles):
                raise PermissionDenied("You do not have permission to access this resource.")
            return view_func(request, *args, **kwargs)
        return _wrapped_view
    return decorator


def principal_required(view_func):
    return role_required(ROLE_PRINCIPAL)(view_func)


def accountant_required(view_func):
    return role_required(ROLE_ACCOUNTANT)(view_func)


def accountant_or_principal_required(view_func):
    return role_required(ROLE_PRINCIPAL, ROLE_ACCOUNTANT)(view_func)


def clerk_or_above_required(view_func):
    return role_required(ROLE_PRINCIPAL, ROLE_ACCOUNTANT, ROLE_CLERK)(view_func)


def student_required(view_func):
    return role_required(ROLE_STUDENT)(view_func)


class RoleRequiredMixin(AccessMixin):
    """
    CBV mixin that enforces allowed roles.
    """
    allowed_roles = []

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if request.user.is_superuser:
            return super().dispatch(request, *args, **kwargs)
        if not user_has_role(request.user, *self.allowed_roles):
            raise PermissionDenied("You do not have permission to access this resource.")
        return super().dispatch(request, *args, **kwargs)
