"""Catalog writes that also maintain the original image and favorite tables.

Public uploads and favorites must be committed in both schemas together.
Private drafts and their activity stay in the catalog.
"""
from django.db import connection, transaction
from django.utils import timezone

from .models import Activity, Draft


@transaction.atomic
def save_public_wallpaper(wall):
    with connection.cursor() as cursor:
        cursor.execute(
            'INSERT INTO images_table (image_key, description, "user") VALUES (%s, %s, %s)',
            [wall.key, wall.tags, wall.owner or None],
        )
    was_draft = wall.pk is not None and not wall.public
    wall.public = True
    wall.save()
    if was_draft:
        Draft.objects.filter(wall=wall).delete()


@transaction.atomic
def edit_metadata(wall, title, tags):
    wall.title = title.strip()[:150] or wall.title
    wall.tags = tags[:500]
    wall.save(update_fields=["title", "tags"])
    if wall.public:
        with connection.cursor() as cursor:
            cursor.execute(
                'UPDATE images_table SET description=%s WHERE image_key=%s AND "user"=%s',
                [wall.tags, wall.key, wall.owner],
            )


@transaction.atomic
def toggle_favorite(user, wall):
    item, added = Activity.objects.get_or_create(user=user, wall=wall, kind="saved")
    if not added:
        item.delete()
    if wall.public:
        with connection.cursor() as cursor:
            if added:
                cursor.execute(
                    "INSERT INTO favorites (image_key, username) VALUES (%s, %s)",
                    [wall.key, user],
                )
            else:
                cursor.execute(
                    "DELETE FROM favorites WHERE image_key=%s AND username=%s",
                    [wall.key, user],
                )
    return added


def record(user, wall, kind):
    if user:
        Activity.objects.update_or_create(
            user=user, wall=wall, kind=kind, defaults={"updated": timezone.now()}
        )
