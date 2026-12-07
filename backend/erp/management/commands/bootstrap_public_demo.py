"""Create the disposable sample data and a shared read-only demo visitor."""
import os
import secrets

from django.conf import settings
from django.core.management import BaseCommand, call_command
from django.core.management.base import CommandError
from django.db import transaction

from erp.models import Company, Membership, User


class Command(BaseCommand):
    help = "Create the public demo workspaces and a read-only auditor login."

    @transaction.atomic
    def handle(self, *args, **options):
        if settings.DEBUG or not os.environ.get("DJANGO_SETTINGS_MODULE", "").endswith(".demo"):
            raise CommandError("This command is only allowed with config.settings.demo.")

        owner_email = "demo-bootstrap-owner@ledger-erp.invalid"
        owner = User.objects.filter(email__iexact=owner_email).first()
        if owner is None:
            owner = User(
                username=owner_email,
                email=owner_email,
                first_name="Demo Data Builder",
                is_active=True,
                is_staff=False,
                is_superuser=False,
            )
            owner.set_password(secrets.token_urlsafe(64))
            owner.save()

        # seed_demo intentionally requires an explicit production opt-in. This
        # is a disposable demo-only database with fabricated sample records.
        call_command("seed_demo", owner_email=owner_email, allow_production_demo=True)

        email = settings.DEMO_LOGIN_EMAIL
        password = settings.DEMO_LOGIN_PASSWORD
        visitor = User.objects.filter(email__iexact=email).first()
        if visitor is None:
            visitor = User(username=email, email=email, first_name="Demo Visitor")
        visitor.is_active = True
        visitor.is_staff = False
        visitor.is_superuser = False
        visitor.must_change_password = False
        visitor.set_password(password)
        visitor.save()

        companies = Company.objects.filter(code__in=("paktrade-demo", "crescent-demo"), demo=True)
        if companies.count() != 2:
            raise CommandError("Expected both seeded demo workspaces; refusing to create an incomplete public demo.")
        for company in companies:
            Membership.objects.update_or_create(
                company=company,
                user=visitor,
                defaults={"role": "auditor", "active": True, "permissions": []},
            )

        self.stdout.write(self.style.SUCCESS("Public demo is ready with two sample workspaces and read-only access."))
