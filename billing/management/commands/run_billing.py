from django.core.management.base import BaseCommand

from billing import services
from stores import throttle


class Command(BaseCommand):
    help = "Settle payments nobody returned from, and remind owners whose plan ends soon."

    def handle(self, *args, **options):
        throttle.clear_ended()
        settled, reminded = services.settle_open_payments(), services.send_reminders()
        self.stdout.write(f"{settled} payments settled, {reminded} reminders sent.")
