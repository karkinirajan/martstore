from django.core.management.base import BaseCommand

from stores.models import Plan

# Starting prices in NPR. They are a proposal: change them in the admin before launch.
PLANS = [
    ("Base", "For a neighbourhood shop going online", 999, 9990, 500, 3, False),
    ("Ridge", "For a busy mart with a full range", 2499, 24990, 5000, 10, True),
    ("Summit", "For supermarkets with several branches", 5999, 59990, None, None, True),
]


class Command(BaseCommand):
    help = "Create the starting plans. Plans that already exist are left alone."

    def handle(self, *args, **options):
        for position, (name, summary, month, year, products, team, domain) in enumerate(PLANS):
            Plan.objects.get_or_create(
                slug=name.lower(),
                defaults={
                    "name": name,
                    "summary": summary,
                    "monthly_price": month,
                    "yearly_price": year,
                    "max_products": products,
                    "max_team": team,
                    "custom_domain": domain,
                    "position": position,
                },
            )
        self.stdout.write(f"{Plan.objects.count()} plans.")
