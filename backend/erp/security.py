import base64
import hashlib
import secrets
from datetime import timedelta
from cryptography.fernet import Fernet
from django.conf import settings
from django.contrib.auth.hashers import make_password, check_password
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django_otp.oath import TOTP
from .models import LoginBucket, MFAProfile

def client_ip(request):
    """Trust only our loopback reverse proxy and its overwritten X-Real-IP header."""
    import ipaddress
    remote=request.META.get('REMOTE_ADDR','unknown')
    if getattr(request, 'trusted_proxy', False):
        forwarded=request.META.get('HTTP_X_REAL_IP','')
        try:return str(ipaddress.ip_address(forwarded))
        except ValueError:pass
    return remote

def cipher():
    key=settings.MFA_ENCRYPTION_KEY
    if not key:
        key=base64.urlsafe_b64encode(hashlib.sha256(settings.SECRET_KEY.encode()).digest())
    return Fernet(key)

def throttle_keys(prefix,identity,ip):
    return [hashlib.sha256(f"{prefix}:{kind}:{value}".encode()).hexdigest()
            for kind,value in [("identity",identity.lower().strip()),("ip",ip)]]

@transaction.atomic
def check_throttle(prefix,identity,ip,failed=False,reset=False):
    now=timezone.now()
    for key in sorted(throttle_keys(prefix,identity,ip)):
        bucket,_=LoginBucket.objects.select_for_update().get_or_create(key=key)
        if bucket.blocked_until and bucket.blocked_until>now:
            return False
        if reset or now-bucket.started>timedelta(minutes=15):
            bucket.attempts=0;bucket.started=now;bucket.blocked_until=None
        if failed:
            bucket.attempts+=1
            if bucket.attempts>=8: bucket.blocked_until=now+timedelta(minutes=15)
        bucket.save()
    return True

@transaction.atomic
def start_mfa(user):
    secret=secrets.token_bytes(20)
    profile,created=MFAProfile.objects.select_for_update().get_or_create(user=user,defaults={"encrypted_secret":""})
    if profile.confirmed: raise ValidationError("MFA is already enabled.")
    profile.encrypted_secret=cipher().encrypt(secret).decode()
    profile.last_step=-1;profile.recovery_hashes=[];profile.save()
    return base64.b32encode(secret).decode()

@transaction.atomic
def verify_mfa(user,token,confirm=False):
    profile=MFAProfile.objects.select_for_update().filter(user=user).first()
    if not profile: return False
    token=str(token).strip().replace(" ","")
    if profile.confirmed:
        for i,encoded in enumerate(profile.recovery_hashes):
            if check_password(token,encoded):
                profile.recovery_hashes.pop(i);profile.save(update_fields=["recovery_hashes"])
                return True
    if len(token)!=6 or not token.isdigit(): return False
    totp=TOTP(cipher().decrypt(profile.encrypted_secret.encode()))
    if not totp.verify(int(token),tolerance=1,min_t=profile.last_step+1): return False
    profile.last_step=totp.t()
    if confirm: profile.confirmed=True
    profile.save()
    return True

def recovery_codes(user):
    codes=[secrets.token_hex(6) for _ in range(8)]
    MFAProfile.objects.filter(user=user,confirmed=True).update(recovery_hashes=[make_password(x) for x in codes])
    return codes
