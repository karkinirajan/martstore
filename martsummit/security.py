from django.conf import settings

from stores.addresses import origin

HSTS_SECONDS = 31536000
POLICY = {
    "default-src": "'self'",
    "img-src": "'self' data:",
    # Pack colours and store themes are set with style attributes.
    "style-src": "'self' 'unsafe-inline'",
    "script-src": "'self'",
    "object-src": "'none'",
    "base-uri": "'self'",
    "frame-ancestors": "'none'",
    # The browser also applies form-action to redirects that follow a form, as Khalti's does.
    # It stays last: more addresses are added to the end.
    "form-action": "'self' https://*.esewa.com.np https://*.khalti.com",
}


class ContentSecurityPolicyMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
        # After sign-up the owner is sent on from the platform's host to the new store's.
        origins = origin(f"*.{settings.MARTSUMMIT_DOMAIN}")
        policy = {**POLICY, "form-action": f"{POLICY['form-action']} {origins}"}
        self.header = "; ".join(f"{name} {value}" for name, value in policy.items())

    def __call__(self, request):
        response = self.get_response(request)
        store = request.store
        own_domain = store and store.host != store.platform_host
        # A shopper logs in on the platform's address and is sent back to the store's domain.
        extra = f" {origin(store.host)}" if own_domain else ""
        response.headers.setdefault("Content-Security-Policy", self.header + extra)
        if own_domain and request.is_secure() and request.site_host == store.host:
            # Django's own header covers sub-domains, and those of a store's domain are not ours.
            response.headers["Strict-Transport-Security"] = f"max-age={HSTS_SECONDS}"
        return response
