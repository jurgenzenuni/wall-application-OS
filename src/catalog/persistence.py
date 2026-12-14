"""Wallpaper and user activity writes."""
from django.db import transaction
from django.utils import timezone

from .models import Activity, Draft


@transaction.atomic
def save_public_wallpaper(wall):
    was_draft = wall.pk is not None and not wall.public
    wall.public = True
    wall.save()
    if was_draft:
        Draft.objects.filter(wall=wall).delete()


def edit_metadata(wall, title, tags):
    wall.title = title.strip()[:150] or wall.title
    wall.tags = tags[:500]
    wall.save(update_fields=["title", "tags"])


@transaction.atomic
def toggle_favorite(user, wall):
    item, added = Activity.objects.get_or_create(user=user, wall=wall, kind="saved")
    if not added:
        item.delete()
    return added


def record(user, wall, kind):
    if user:
        Activity.objects.update_or_create(
            user=user, wall=wall, kind=kind, defaults={"updated": timezone.now()}
        )
