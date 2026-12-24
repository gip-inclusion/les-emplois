from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Dummy command (needed by clever deply)"

    def handle(self, **options):
        pass
