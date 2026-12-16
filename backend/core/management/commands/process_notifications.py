"""Background notification delivery worker command for Wait Ko Bolo NO."""

import time

from django.core.management.base import BaseCommand

from core.notifications import notification_service


class Command(BaseCommand):
    help = 'Process pending and retry-eligible notification deliveries.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--once',
            action='store_true',
            help='Run a single processing batch and exit.',
        )
        parser.add_argument(
            '--interval',
            type=float,
            default=5.0,
            help='Polling interval in seconds when running continuously (default: 5.0).',
        )
        parser.add_argument(
            '--limit',
            type=int,
            default=50,
            help='Maximum events to claim per batch (default: 50).',
        )
        parser.add_argument(
            '--stale-seconds',
            type=int,
            default=300,
            help='Seconds before stale PROCESSING rows are recovered (default: 300).',
        )

    def handle(self, *args, **options):
        run_once = options['once']
        interval = max(0.5, float(options['interval']))
        limit = max(1, int(options['limit']))
        stale_seconds = max(10, int(options['stale_seconds']))

        while True:
            summary = notification_service.process_pending_events(
                limit=limit,
                stale_seconds=stale_seconds,
            )
            self.stdout.write(
                self.style.SUCCESS(
                    f"recovered={summary['recovered_stale']} "
                    f"processed={summary['processed']} "
                    f"sent={summary['sent_or_delivered']} "
                    f"failed={summary['failed']}"
                )
            )
            if run_once:
                break
            time.sleep(interval)
