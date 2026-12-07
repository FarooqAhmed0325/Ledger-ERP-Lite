"""Extra write protection for the shared public demonstration login."""
from django.conf import settings
from django.http import JsonResponse


class PublicDemoReadOnlyMiddleware:
    """Permit browsing, workspace switching, and logout; reject all other writes."""

    ALLOWED_WRITE_PATHS = {"/logout/", "/switch-company/"}

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        demo_email = getattr(settings, "DEMO_LOGIN_EMAIL", "").strip().lower()
        if user is not None and user.is_authenticated and demo_email and user.email.lower() == demo_email:
            if request.path.startswith("/security/"):
                return JsonResponse({"error": "Account security changes are disabled for the shared public demo."}, status=403)
            if request.method not in ("GET", "HEAD", "OPTIONS") and request.path not in self.ALLOWED_WRITE_PATHS:
                return JsonResponse({"error": "This is a read-only public demo. Changes are disabled."}, status=403)
        return self.get_response(request)
