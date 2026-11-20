from django import template
from decimal import Decimal

register = template.Library()

@register.filter(name='pkr')
def pkr_format(value):
    """
    Format numeric value as Pakistani Rupee string: Rs. 15,000.00
    """
    if value is None or value == '':
        return "Rs. 0"
    try:
        val = Decimal(str(value))
        return f"Rs. {val:,.2f}"
    except (ValueError, TypeError):
        return f"Rs. {value}"

@register.filter(name='sub')
def subtract(value, arg):
    """Subtract the arg from the value."""
    try:
        return Decimal(str(value)) - Decimal(str(arg))
    except (ValueError, TypeError):
        return 0

@register.filter(name='has_role')
def has_role(user, role_name):
    """Check if user belongs to group role_name."""
    if not user or not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    return user.groups.filter(name=role_name).exists()
