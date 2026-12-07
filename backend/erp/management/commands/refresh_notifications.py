from django.core.management.base import BaseCommand
from erp.models import Company
from erp.services.reports import refresh_notifications

class Command(BaseCommand):
    help="Refresh deduplicated stock, due-payment and approval notifications."
    def handle(self,*args,**kwargs):
        for company in Company.objects.filter(active=True):refresh_notifications(company)
        self.stdout.write("Notifications refreshed.")
