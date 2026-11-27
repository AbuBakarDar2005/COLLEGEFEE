"""
Context processors for templates.
"""
from django.conf import settings
from core.permissions import get_user_role, is_principal, is_accountant, is_clerk, is_student
from core.models import Term

def college_context(request):
    """
    Supplies global college branding, current term, and user role info to templates.
    """
    user = request.user
    role = get_user_role(user) if user.is_authenticated else None

    # Retrieve current term safely
    try:
        current_term = Term.objects.filter(is_current=True).first()
    except Exception:
        current_term = None

    return {
        'COLLEGE_NAME': getattr(settings, 'COLLEGE_NAME', 'Govt. Islamia Graduate College, Civil Lines, Lahore'),
        'COLLEGE_DEPARTMENT': getattr(settings, 'COLLEGE_DEPARTMENT', 'BS Programs Department'),
        'COLLEGE_CITY': getattr(settings, 'COLLEGE_CITY', 'Lahore, Pakistan'),
        'COLLEGE_PHONE': getattr(settings, 'COLLEGE_PHONE', '+92-42-99210676'),
        'COLLEGE_EMAIL': getattr(settings, 'COLLEGE_EMAIL', 'fees@gigccl.edu.pk'),
        'CURRENT_TERM': current_term,
        'user_role': role,
        'is_principal': is_principal(user),
        'is_accountant': is_accountant(user),
        'is_clerk': is_clerk(user),
        'is_student': is_student(user),
    }
