import getpass
from django.core.management.base import BaseCommand, CommandError
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.text import slugify
from erp.models import User, Company, Membership
from erp.services.core import provision_company

class Command(BaseCommand):
    help = "Interactively create the first owner and company without printing the password."

    def add_arguments(self, parser):
        parser.add_argument("--email")
        parser.add_argument("--name")
        parser.add_argument("--company-name")
        parser.add_argument("--company-code")

    @transaction.atomic
    def handle(self, *args, **options):
        email = (options.get("email") or input("Owner email: ")).strip().lower()
        if not email:
            raise CommandError("Owner email is required.")
        if User.objects.filter(email__iexact=email).exists():
            raise CommandError("That account already exists. Use reset_admin_password.cmd for an authorized reset.")
        name = (options.get("name") or input("Owner name [Company owner]: ") or "Company owner").strip()
        password = getpass.getpass("Owner password (12+ characters): ")
        if password != getpass.getpass("Repeat owner password: "):
            raise CommandError("Passwords do not match.")
        user = User(username=email, email=email, first_name=name.split()[0])
        try:
            validate_password(password, user)
        except ValidationError as exc:
            raise CommandError("Password rejected: " + " ".join(exc.messages))
        user.set_password(password)
        user.must_change_password = False
        user.full_clean()
        user.save()
        company_name = (options.get("company_name") or input("Company name [My Business]: ") or "My Business").strip()
        code = (options.get("company_code") or input(f"Company code [{slugify(company_name)}]: ") or slugify(company_name)).strip()[:32]
        if not code:
            raise CommandError("Company code is required.")
        if Company.objects.filter(code=code).exists():
            raise CommandError("That company code already exists; no membership was changed.")
        company = provision_company(company_name, code, user)
        self.stdout.write(self.style.SUCCESS(f"Owner and workspace created: {company.name}"))
        self.stdout.write("Use the password entered at the prompt. It was not displayed or stored in source.")
