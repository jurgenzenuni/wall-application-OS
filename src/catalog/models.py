from urllib.parse import quote

from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils.text import slugify


class Wallpaper(models.Model):
    key = models.CharField(max_length=1024, unique=True)
    owner = models.CharField(max_length=150, db_index=True)
    title = models.CharField(max_length=150)
    tags = models.TextField(blank=True)
    created = models.DateTimeField(null=True, db_index=True)
    public = models.BooleanField(default=True, db_index=True)
    premium = models.BooleanField(default=False)
    ai = models.BooleanField(default=False)
    prompt = models.TextField(blank=True)
    width = models.PositiveIntegerField(default=0)
    height = models.PositiveIntegerField(default=0)
    color = models.CharField(max_length=7, blank=True)
    hue = models.CharField(max_length=16, blank=True)
    size = models.PositiveIntegerField(default=0)
    digest = models.CharField(max_length=64, blank=True, db_index=True)
    derivatives = models.BooleanField(default=False)
    views = models.PositiveIntegerField(default=0)
    downloads = models.PositiveIntegerField(default=0)

    @property
    def link(self):
        return reverse("wall", args=[self.pk, slugify(self.title)[:80] or "wallpaper"])

    def asset(self, variant):
        if not self.public:
            return reverse("asset", args=[self.pk, variant])
        base = getattr(settings, "MEDIA_CDN", "") or f"https://{settings.AWS_STORAGE_BUCKET_NAME}.s3.amazonaws.com"
        path = "images/" + self.key
        if variant != "original" and self.derivatives:
            path = f"{variant}/{self.key}.webp"
        return base.rstrip("/") + "/" + quote(path)

    @property
    def thumb(self):
        return self.asset("thumb")

    @property
    def preview(self):
        return self.asset("preview")


class Draft(models.Model):
    wall = models.OneToOneField(Wallpaper, on_delete=models.CASCADE)
    original = models.BinaryField()
    preview = models.BinaryField()
    thumb = models.BinaryField()


class Shelf(models.Model):
    owner = models.CharField(max_length=150)
    name = models.CharField(max_length=64)
    public = models.BooleanField(default=False)
    walls = models.ManyToManyField(Wallpaper)

    class Meta:
        unique_together = ("owner", "name")


class Activity(models.Model):
    user = models.CharField(max_length=150)
    wall = models.ForeignKey(Wallpaper, on_delete=models.CASCADE)
    kind = models.CharField(max_length=16)
    updated = models.DateTimeField(auto_now=True, db_index=True)

    class Meta:
        unique_together = ("user", "kind", "wall")


class Creator(models.Model):
    user = models.CharField(max_length=150, unique=True)
    interests = models.CharField(max_length=160, blank=True)
    bio = models.CharField(max_length=240, blank=True)
    website = models.URLField(blank=True)
    cover = models.ForeignKey(Wallpaper, null=True, on_delete=models.SET_NULL)


class Follow(models.Model):
    user = models.CharField(max_length=150)
    creator = models.CharField(max_length=150)

    class Meta:
        unique_together = ("user", "creator")


class Reaction(models.Model):
    user = models.CharField(max_length=150)
    message_id = models.PositiveIntegerField()

    class Meta:
        unique_together = ("user", "message_id")


class Answer(models.Model):
    thread_id = models.PositiveIntegerField(unique=True)
    message_id = models.PositiveIntegerField()


class Notice(models.Model):
    user = models.CharField(max_length=150, db_index=True)
    text = models.CharField(max_length=300)
    link = models.CharField(max_length=500)
    created = models.DateTimeField(auto_now_add=True)


class PostDetails(models.Model):
    message_id = models.PositiveIntegerField(unique=True)
    parent_id = models.PositiveIntegerField(null=True)
    image = models.ForeignKey(Wallpaper, null=True, on_delete=models.SET_NULL)


class PinnedThread(models.Model):
    thread_id = models.PositiveIntegerField(unique=True)


class Search(models.Model):
    term = models.CharField(max_length=255, unique=True)
    count = models.PositiveIntegerField(default=0)
