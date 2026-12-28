from django.core.management import call_command
from django.core.management.base import BaseCommand
from ingestion.models import Pipeline


class Command(BaseCommand):
    help = "Run a queued analysis job outside the HTTP process."

    def add_arguments(self, parser):
        parser.add_argument("job", type=int)

    def handle(self, job, **options):
        run = Pipeline.objects.get(pk=job, active=True)
        try:
            for progress, command in [(5, "train_model"), (35, "score_contracts"), (80, "compute_graph")]:
                run.progress, run.stage = progress, command
                run.save()
                call_command(command)
            run.progress, run.stage = 100, "Complete"
        except Exception as error:
            run.stage = f"Stopped during {run.stage} · {type(error).__name__}"[:200]
            raise
        finally:
            run.active = False
            run.save()
