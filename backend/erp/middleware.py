from django.conf import settings
from django.shortcuts import redirect
from django.utils import timezone
from zoneinfo import ZoneInfo
from .models import Membership, MFAProfile

class WorkspaceMiddleware:
    def __init__(self,get_response): self.get_response=get_response
    def __call__(self,request):
        request.company=None;request.member=None
        timezone.deactivate()
        if request.user.is_authenticated:
            qs=Membership.objects.select_related("company","user").filter(user=request.user,active=True,company__active=True)
            selected=request.session.get("company_id")
            member=qs.filter(company_id=selected).first() if selected else qs.first()
            if member and member.expires_at and member.expires_at<=timezone.now(): member=None
            if member:
                request.member=member;request.company=member.company
                timezone.activate(ZoneInfo(member.company.timezone))
                request.session["company_id"]=member.company_id
            allowed=request.path.startswith(("/security/","/logout/","/login/","/health/","/ready/","/static/"))
            if request.user.must_change_password and not allowed: return redirect("security")
            if settings.REQUIRE_PRIVILEGED_MFA and member and member.role in ("owner","manager","accountant"):
                if not MFAProfile.objects.filter(user=request.user,confirmed=True).exists() and not allowed:
                    return redirect("security")
        return self.get_response(request)

class SecurityHeadersMiddleware:
    def __init__(self,get_response): self.get_response=get_response
    def __call__(self,request):
        response=self.get_response(request)
        response["Content-Security-Policy"]="default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'"
        response["Permissions-Policy"]="camera=(), microphone=(), geolocation=()"
        if request.user.is_authenticated: response["Cache-Control"]="private, no-store"
        return response


class TrustedProxyMiddleware:
    """Only the private Next.js service may supply trusted forwarding headers."""
    def __init__(self, get_response): self.get_response = get_response
    def __call__(self, request):
        import secrets
        expected = getattr(settings, 'INTERNAL_PROXY_TOKEN', '')
        supplied = request.META.pop('HTTP_X_LEDGER_PROXY_TOKEN', '')
        request.trusted_proxy = bool(expected and supplied and secrets.compare_digest(expected, supplied))
        if not request.trusted_proxy:
            request.META.pop('HTTP_X_FORWARDED_PROTO', None)
            request.META.pop('HTTP_X_REAL_IP', None)
        return self.get_response(request)
