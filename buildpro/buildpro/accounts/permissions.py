"""
Role-based access helpers for BuildPro.

Usage:
    from accounts.permissions import role_required

    @role_required('ADMIN', 'MANAGER')
    def my_view(request):
        ...
"""
from functools import wraps
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.shortcuts import redirect


def role_required(*roles):
    """Restrict a view to users whose .role is in `roles` (Admin/superuser always allowed)."""

    def decorator(view_func):
        @wraps(view_func)
        @login_required
        def _wrapped(request, *args, **kwargs):
            user = request.user
            if user.is_superuser or user.role in roles:
                return view_func(request, *args, **kwargs)
            messages.error(request, "You don't have permission to access that page.")
            return redirect('dashboard:home')
        return _wrapped
    return decorator


# Shorthand groupings used throughout the project
ADMIN_ONLY = ('ADMIN',)
MANAGEMENT = ('ADMIN', 'MANAGER')
FINANCE = ('ADMIN', 'MANAGER', 'ACCOUNTANT')
SITE_STAFF = ('ADMIN', 'MANAGER', 'SITE_ENGINEER')
