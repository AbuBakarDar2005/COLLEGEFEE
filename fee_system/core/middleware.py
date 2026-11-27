"""
Custom middleware for IP auditing and global login requirement.
"""
from django.shortcuts import redirect
from django.conf import settings
from django.urls import resolve, reverse

# URL path prefixes exempt from mandatory login
EXEMPT_URL_PREFIXES = [
    '/login/',
    '/logout/',
    '/static/',
    '/media/',
    '/axes/',
    '/admin/login/',
    '/health/',
    '/verify/',
]

# Exact paths exempt from mandatory login (public website landing page)
EXEMPT_EXACT_PATHS = [
    '/',
]

class AuditIPMiddleware:
    """
    Captures client IP address and stores it on the request object
    for accurate audit logging.
    """
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            ip = x_forwarded_for.split(',')[0].strip()
        else:
            ip = request.META.get('REMOTE_ADDR')
        request.client_ip = ip or '127.0.0.1'
        return self.get_response(request)


class LoginRequiredMiddleware:
    """
    Enforces authentication on every view in the application,
    except explicitly whitelisted URL prefixes and exact public paths.
    """
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path_info
        
        # Check if the requested path is exempt
        is_exempt = (path in EXEMPT_EXACT_PATHS) or any(path.startswith(prefix) for prefix in EXEMPT_URL_PREFIXES)
        
        if not is_exempt and not request.user.is_authenticated:
            try:
                login_url = reverse(settings.LOGIN_URL)
            except Exception:
                login_url = '/login/'
            return redirect(f"{login_url}?next={path}")

        return self.get_response(request)
