import csv

from datetime import date

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.core.exceptions import ValidationError
from django.db import transaction

from announcements.models import Announcement


class Command(BaseCommand):

    help = "Import synthetic academic announcements into MySQL"

    @transaction.atomic
    def handle(self, *args, **options):

        file_path = (
            settings.BASE_DIR
            / "data"
            / "sample"
            / "announcements.csv"
        )

        if not file_path.exists():

            raise CommandError(
                f"Dataset not found: {file_path}"
            )

        created_count = 0
        skipped_count = 0

        required_columns = {
            "announcement_id",
            "title",
            "description",
            "category",
            "source",
            "published_date",
            "data_origin"
        }

        with open(
            file_path,
            "r",
            encoding="utf-8-sig",
            newline=""
        ) as file:

            reader = csv.DictReader(file)

            if not required_columns.issubset(
                set(reader.fieldnames or [])
            ):

                raise CommandError(
                    "Required dataset columns are missing."
                )

            for row_number, row in enumerate(
                reader, start=2
            ):

                try:

                    legacy_id = int(row["announcement_id"])

                    if legacy_id <= 0:
                        raise ValueError("Invalid announcement ID")

                    if row["data_origin"].strip() != "synthetic":
                        raise ValueError(
                            "Only synthetic sample data is allowed."
                        )

                    if Announcement.objects.filter(
                        legacy_id=legacy_id
                    ).exists():

                        skipped_count += 1
                        continue

                    published_date = (
                        date.fromisoformat(
                            row["published_date"].strip()
                        )
                        if row["published_date"].strip()
                        else None
                    )

                    announcement = Announcement(
                        legacy_id=legacy_id,
                        title=row["title"].strip(),
                        description=row["description"].strip(),
                        category=row["category"].strip(),
                        source=row["source"].strip(),
                        published_date=published_date,
                        data_origin="synthetic",
                        status="draft"
                    )

                    announcement.full_clean()
                    announcement.save()

                    created_count += 1

                except (ValueError, ValidationError) as error:

                    raise CommandError(
                        f"Error in CSV row {row_number}: {error}"
                    ) from error

        self.stdout.write("=" * 60)
        self.stdout.write(
            "CAMPUSMIND AI - ANNOUNCEMENT IMPORT SUMMARY"
        )
        self.stdout.write("=" * 60)

        self.stdout.write(
            f"Announcements imported: {created_count}"
        )

        self.stdout.write(
            f"Existing announcements skipped: {skipped_count}"
        )

        self.stdout.write(
            f"Total database announcements: "
            f"{Announcement.objects.count()}"
        )

        self.stdout.write(
            self.style.SUCCESS("Import completed successfully!")
        )

        self.stdout.write("=" * 60)