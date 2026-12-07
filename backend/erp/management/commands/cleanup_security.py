from datetime import timedelta
from django.core.management.base import BaseCommand
from django.core.management import call_command
from django.utils import timezone
from erp.models import LoginBucket
class Command(BaseCommand):
    help='Remove expired sessions and throttle buckets older than one day; schedule daily.'
    def handle(self,*args,**kwargs):
        call_command('clearsessions')
        count,_=LoginBucket.objects.filter(started__lt=timezone.now()-timedelta(days=1)).delete()
        self.stdout.write(f'Removed {count} expired throttle buckets.')
