"""Who may do what in a store. Django's own ``is_staff`` flag plays no part here."""

from functools import wraps

from django.contrib import messages
from django.contrib.auth.views import redirect_to_login
from django.shortcuts import redirect

from .models import Membership, Role


def role_of(request):
    """This visitor's role in the current store, or None. Platform superusers act as owners."""
    if not hasattr(request, "_store_role"):
        role, user = None, request.user
        if request.store and user.is_authenticated:
            if user.is_superuser:
                role = Role.OWNER
            else:
                found = Membership.objects.filter(store=request.store, user=user).first()
                role = Role(found.role) if found else None
        request._store_role = role
    return request._store_role


def has_role(request, role):
    mine = role_of(request)
    return mine is not None and mine.rank >= role.rank


def role_required(role):
    def decorate(view):
        @wraps(view)
        def guarded(request, *args, **kwargs):
            if has_role(request, role):
                return view(request, *args, **kwargs)
            if role_of(request):
                messages.error(request, "Your role in this store does not allow that.")
                return redirect("staff_home")
            return redirect_to_login(request.get_full_path(), "login")

        return guarded

    return decorate
