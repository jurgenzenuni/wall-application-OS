import colorsys
import hashlib
from io import BytesIO

import boto3
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from PIL import Image, ImageOps

from .models import Draft, Wallpaper
from .persistence import save_public_wallpaper


def client():
    return boto3.client("s3", aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
                        aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
                        region_name=settings.AWS_S3_REGION_NAME)


def analyze(wall, data):
    wall.digest = hashlib.sha256(data).hexdigest()
    wall.size = len(data)
    variants = {}
    with Image.open(BytesIO(data)) as source:
        image = ImageOps.exif_transpose(source).convert("RGB")
        wall.width, wall.height = image.size
        for name, limit in [("preview", 1600), ("thumb", 600)]:
            image.thumbnail((limit, limit))
            buffer = BytesIO()
            image.save(buffer, "WEBP", quality=83)
            variants[name] = buffer.getvalue()
        image.thumbnail((64, 64))
        palette = image.quantize(colors=8).convert("RGB")
        _, rgb = max(palette.getcolors())
        wall.color = "#%02x%02x%02x" % rgb
        h, s, v = colorsys.rgb_to_hsv(*(c / 255 for c in rgb))
        wall.hue = ("Neutral" if s < .16 or v < .12 else
                    ["Red", "Orange", "Yellow", "Green", "Green", "Teal",
                     "Teal", "Blue", "Blue", "Purple", "Purple", "Pink"][round(h * 12) % 12])
    return variants


def store_variants(s3, wall, variants):
    for name, content in variants.items():
        s3.put_object(Bucket=settings.AWS_STORAGE_BUCKET_NAME, Key=f"{name}/{wall.key}.webp",
                      Body=content, ContentType="image/webp")
    wall.derivatives = True


def publish(wall, data, variants):
    s3 = client()
    store_variants(s3, wall, variants)
    with Image.open(BytesIO(data)) as original:
        mime = original.get_format_mimetype()
    s3.put_object(Bucket=settings.AWS_STORAGE_BUCKET_NAME, Key="images/" + wall.key,
                  Body=data, ContentType=mime)
    save_public_wallpaper(wall)


def ingest(data, key, owner, title, tags, public, prompt=""):
    wall = Wallpaper(key=key, owner=owner, title=title[:150], tags=tags,
                     public=public, created=timezone.now(), ai=bool(prompt), prompt=prompt)
    variants = analyze(wall, data)
    duplicate = Wallpaper.objects.filter(owner=owner, digest=wall.digest, public=public).first()
    if duplicate:
        return duplicate
    if public:
        publish(wall, data, variants)
    else:
        with transaction.atomic():
            wall.save()
            Draft.objects.create(wall=wall, original=data, **variants)
    return wall
