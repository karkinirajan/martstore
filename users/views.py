from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.urls import reverse

from stores import services, throttle
from stores.addresses import is_office, origin

from .forms import ProfileUpdateForm, UserRegisterForm, UserUpdateForm

TRIES_PER_NAME = 8  # wrong passwords in 15 minutes, for one visitor and user name
TRIES_PER_VISITOR = 40  # and for one visitor over all names; an office may share an address
SIGN_UPS = 20  # new accounts from one address in an hour


def remember_mark(request):
    """Keep the mark of a browser sent from a store's own domain until it has logged in."""
    if request.GET.get("from"):
        request.session["mark"] = request.GET["from"][:100]


class LoginView(auth_views.LoginView):
    """Django's login with a limit on wrong passwords."""

    template_name = "users/login.html"

    def dispatch(self, request, *args, **kwargs):
        remember_mark(request)
        return super().dispatch(request, *args, **kwargs)

    def _who(self):
        visitor = throttle.visitor_address(self.request)
        return visitor, f"{visitor}|{self.request.POST.get('username', '').strip().lower()}"

    def post(self, request, *args, **kwargs):
        visitor, name = self._who()
        if throttle.too_many("login", name, TRIES_PER_NAME) or throttle.too_many(
            "login-all", visitor, TRIES_PER_VISITOR
        ):
            messages.error(request, "Too many wrong passwords. Wait 15 minutes and try again.")
            context = self.get_context_data(form=self.get_form_class()(request))
            return self.render_to_response(context, status=429)
        return super().post(request, *args, **kwargs)

    def form_invalid(self, form):
        visitor, name = self._who()
        throttle.count("login", name, minutes=15)
        throttle.count("login-all", visitor, minutes=15)
        return super().form_invalid(form)

    def form_valid(self, form):
        throttle.forget("login", self._who()[1])
        store, user, after = self.request.store, form.get_user(), self.get_success_url()
        if store and store.host != store.platform_host and not is_office(after):
            team = user.is_superuser or store.members.filter(user=user).exists()
            if not team:  # the team stays here, where their work is
                mark = self.request.session.pop("mark", None)
                if mark:
                    return redirect(services.entry_link(store, user, after, mark))
                # They did not come from the store's domain, so start there to get a mark.
                start = f"{reverse('login')}?{urlencode({'next': after})}"
                return redirect(origin(store.host) + start)
        return super().form_valid(form)


class PasswordResetView(auth_views.PasswordResetView):
    """Django's reset with a limit, so nobody can flood an inbox.

    The link always leads to the platform's own domain. An account works in every store, so a
    link to a domain that some store's owner controls would hand them the account.
    """

    template_name = "users/password_reset.html"

    def form_valid(self, form):
        visitor = throttle.visitor_address(self.request)
        if not throttle.too_many("reset", visitor, 10):
            throttle.count("reset", visitor, minutes=60)
            form.save(
                domain_override=settings.MARTSUMMIT_DOMAIN + settings.MARTSUMMIT_PORT,
                use_https=settings.MARTSUMMIT_SCHEME == "https",
                token_generator=self.token_generator,
                email_template_name=self.email_template_name,
                subject_template_name=self.subject_template_name,
                request=self.request,
            )
            return redirect(self.get_success_url())
        messages.error(self.request, "Too many requests. Wait an hour and try again.")
        return redirect("password_reset")


def register(request):
    remember_mark(request)
    if request.method == "POST":
        visitor = throttle.visitor_address(request)
        if throttle.too_many("register", visitor, SIGN_UPS):
            messages.error(request, "Too many new accounts from here. Try again in an hour.")
            return redirect("register")
        form = UserRegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            throttle.count("register", visitor, minutes=60)
            messages.success(request, f"Account created for {user.username}. You can sign in now.")
            return redirect("login")
    else:
        form = UserRegisterForm()
    return render(request, "users/register.html", {"form": form})


@login_required
def profile(request):
    if request.method == "POST":
        u_form = UserUpdateForm(request.POST, instance=request.user)
        p_form = ProfileUpdateForm(request.POST, request.FILES, instance=request.user.profile)
        if u_form.is_valid() and p_form.is_valid():
            u_form.save()
            p_form.save()
            messages.success(request, "Your profile has been updated.")
            return redirect("profile")

    else:
        u_form = UserUpdateForm(instance=request.user)
        p_form = ProfileUpdateForm(instance=request.user.profile)

    context = {"u_form": u_form, "p_form": p_form}
    return render(request, "users/profile.html", context)
