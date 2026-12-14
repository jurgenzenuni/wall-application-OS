from django.core.management.base import BaseCommand
from django.db import connection
from django.conf import settings
from catalog.models import Wallpaper, Activity
from catalog.media import analyze, client, store_variants


class Command(BaseCommand):
    help = "Copy legacy metadata and favorites. --images also reads originals and creates WebP objects."

    def add_arguments(self, parser):
        parser.add_argument("--images", action="store_true")
        parser.add_argument("--limit", type=int, default=100)

    def handle(self, **options):
        with connection.cursor() as cursor:
            cursor.execute('SELECT image_key, description, "user", premium FROM images_table ORDER BY id')
            entries = {}
            for key, description, owner, premium in cursor:
                if not key:
                    continue
                entry = entries.setdefault(key, Wallpaper(key=key, owner="", ai=key.startswith("ai/")))
                entry.owner = owner or entry.owner
                entry.premium |= bool(premium)
                words = dict.fromkeys(tag.strip() for tag in (entry.tags + "," + (description or "")).split(",") if tag.strip())
                entry.tags = ", ".join(words)
                entry.title = next(iter(words), "Untitled")[:150]
            Wallpaper.objects.bulk_create(entries.values(), batch_size=500, ignore_conflicts=True)
            cursor.execute("SELECT image_key, username FROM favorites")
            while rows := cursor.fetchmany(500):
                walls = Wallpaper.objects.filter(public=True).in_bulk([k for k, u in rows], field_name="key")
                Activity.objects.bulk_create([
                    Activity(user=u, wall=walls[k], kind="saved")
                    for k, u in rows if k in walls and u], ignore_conflicts=True)
        if options["images"]:
            s3 = client()
            for wall in Wallpaper.objects.filter(public=True, derivatives=False).order_by("pk")[:options["limit"]]:
                try:
                    obj = s3.get_object(Bucket=settings.AWS_STORAGE_BUCKET_NAME, Key="images/" + wall.key)
                    variants = analyze(wall, obj["Body"].read())
                    store_variants(s3, wall, variants)
                    wall.created = obj["LastModified"]
                    wall.save()
                except Exception as exc:
                    self.stderr.write(f"{wall.pk}: {exc}")
        self.stdout.write(f"{Wallpaper.objects.count()} wallpapers in catalog")
