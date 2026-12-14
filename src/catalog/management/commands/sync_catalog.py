from django.core.management.base import BaseCommand
from django.conf import settings
from catalog.models import Wallpaper
from catalog.media import analyze, client, store_variants


class Command(BaseCommand):
    help = "Report the catalog size. Use --images to backfill metadata and WebP variants from S3."

    def add_arguments(self, parser):
        parser.add_argument("--images", action="store_true")
        parser.add_argument("--limit", type=int, default=100)

    def handle(self, **options):
        if options["images"]:
            s3 = client()
            for wall in Wallpaper.objects.filter(public=True, derivatives=False).order_by("pk")[:options["limit"]]:
                try:
                    obj = s3.get_object(Bucket=settings.AWS_STORAGE_BUCKET_NAME, Key="images/" + wall.key)
                    variants = analyze(wall, obj["Body"].read())
                    store_variants(s3, wall, variants)
                    wall.created = wall.created or obj["LastModified"]
                    wall.save(update_fields=[
                        "created", "derivatives", "digest", "width", "height", "color", "hue", "size",
                    ])
                except Exception as exc:
                    self.stderr.write(f"{wall.pk}: {exc}")
        self.stdout.write(f"{Wallpaper.objects.count()} wallpapers in catalog")
