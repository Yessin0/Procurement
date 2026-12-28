"""Import the labelled cartel dataset into PostgreSQL.

Usage:
    python manage.py import_data --source data/raw/GTI_labelled_cartel_data_NOV2023.csv
    python manage.py import_data --source data/raw/<file>.csv --limit 200      # random sample
    python manage.py import_data --source data/raw/<file>.csv --clear          # wipe and re-import
"""
import hashlib
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

# SCREEN_COLUMNS and REQUIRED_COLUMNS stay importable from here (other modules and tests use them)
from ingestion.importer import REQUIRED_COLUMNS, SCREEN_COLUMNS, DatasetError, import_dataframe, read_dataset  # noqa: F401


class Command(BaseCommand):
    help = "Import the labelled cartel dataset (CSV) into the database."

    def add_arguments(self, parser):
        parser.add_argument("--source", required=True, help="Path to the CSV file")
        parser.add_argument("--limit", type=int, default=None, help="Import a random sample of N rows (for quick dev runs)")
        parser.add_argument("--clear", action="store_true", help="Delete existing contracts, suppliers and buyers first")
        parser.add_argument("--force", action="store_true", help="With --clear: delete even if analysts already reviewed cases")
        parser.add_argument("--batch-size", type=int, default=1000)

    def handle(self, *args, **options):
        path = Path(options["source"])
        if not path.exists():
            raise CommandError(f"File not found: {path}")
        try:
            df = read_dataset(path)
            if options["limit"]:
                df = df.sample(n=min(options["limit"], len(df)), random_state=42)
            result = import_dataframe(df, digest=hashlib.sha256(path.read_bytes()).hexdigest(), clear=options["clear"], force=options["force"], batch_size=options["batch_size"])
        except DatasetError as exc:
            hint = " Use --clear (and --force) to replace it." if exc.code in ("contracts_exist", "reviewed_cases_exist") else ""
            raise CommandError(f"{exc}{hint}")

        self.stdout.write(self.style.SUCCESS(f"Imported {result['contracts']} contracts."))
        self.stdout.write(f"  rows read: {result['rows_read']} | skipped (unusable): {result['rows_skipped']}")
        self.stdout.write(f"  suppliers: {result['suppliers']} | buyers: {result['buyers']}")
        if result["contracts"]:
            self.stdout.write(f"  contracts without buyer: {result['without_buyer']} ({result['without_buyer'] / result['contracts']:.1%})")
            self.stdout.write(f"  is_cartel = 1: {round(result['positive_share'] * result['contracts'])} ({result['positive_share']:.1%})")