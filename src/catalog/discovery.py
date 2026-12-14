"""Read-only wallpaper queries shared by the homepage, gallery and Studio."""
from datetime import timedelta

from django.db.models import Count, Exists, F, OuterRef, Q
from django.utils import timezone

from .models import Activity, Creator, Follow, Wallpaper


def visible(user):
    scope = Q(public=True)
    if user:
        scope |= Q(owner=user)
    return Wallpaper.objects.filter(scope).annotate(
        saved=Exists(Activity.objects.filter(wall=OuterRef("pk"), user=user, kind="saved")),
        saves=Count("activity", filter=Q(activity__kind="saved"), distinct=True)
    ).order_by(F("created").desc(nulls_last=True), "-pk")


def trending(walls):
    return walls.annotate(heat=Count("activity", filter=Q(
        activity__updated__gte=timezone.now() - timedelta(days=7)), distinct=True)
    ).order_by("-heat", "-downloads", "-pk")


def daily_pick(pool):
    daily = None
    count = pool.count()
    if count:
        daily = pool.order_by("pk")[timezone.localdate().toordinal() % count]
    return daily


def home_data(user):
    pool = visible(user).filter(public=True)
    daily = daily_pick(pool)
    favorite = pool.filter(saved=True).exclude(hue="").values("hue").order_by().annotate(
        total=Count("pk")).order_by("-total").first() if user else None
    picks = pool.filter(hue=favorite["hue"], saved=False) if favorite else pool
    interests = Creator.objects.filter(user=user).values_list("interests", flat=True).first() if user else ""
    if interests:
        matches = Q()
        for term in interests.split(",")[:6]:
            if term.strip():
                matches |= Q(tags__icontains=term.strip()) | Q(title__icontains=term.strip())
        if favorite:
            matches |= Q(hue=favorite["hue"])
        picks = pool.filter(matches, saved=False)
    personalized = bool(favorite or interests) and picks.exists()
    popular = list(trending(pool)[:4])
    if not personalized:
        picks = pool.exclude(pk__in=[w.pk for w in popular])
    return dict(daily=daily, popular=popular, picks=picks[:8], personalized=personalized,
                topics=["Nature", "Space", "Anime", "Cars", "Minimal", "Abstract"])


FILTERS = {
    "sort": ["Trending", "Latest", "Downloads", "Favorites", "Following"],
    "shape": ["Desktop", "Mobile", "Square", "Ultrawide"],
    "resolution": ["HD", "Full HD", "1440p", "4K", "8K"],
    "color": ["Neutral", "Red", "Orange", "Yellow", "Green", "Teal", "Blue", "Purple", "Pink"],
    "source": ["AI", "Other"],
    "date": ["Day", "Week", "Month"],
}


def gallery_results(user, params, query):
    walls = visible(user).filter(public=True)
    for term in query.split()[:10]:
        walls = walls.filter(Q(title__icontains=term) | Q(tags__icontains=term) | Q(owner__icontains=term) | Q(hue__iexact=term))
    shape = params.get("shape")
    if shape:
        walls = walls.filter(width__gt=0).filter({
            "Mobile": Q(height__gt=F("width")), "Desktop": Q(width__gt=F("height")),
            "Square": Q(width=F("height")), "Ultrawide": Q(width__gt=F("height") * 2)
        }.get(shape, Q()))
    resolution = params.get("resolution")
    if resolution in FILTERS["resolution"]:
        w, h = [(1280,720),(1920,1080),(2560,1440),(3840,2160),(7680,4320)][FILTERS["resolution"].index(resolution)]
        walls = walls.filter(Q(width__gte=w, height__gte=h) | Q(width__gte=h, height__gte=w))
    if params.get("color"):
        walls = walls.filter(hue=params["color"])
    if params.get("source"):
        walls = walls.filter(ai=params["source"] == "AI")
    if params.get("date"):
        walls = walls.filter(created__gte=timezone.now() - timedelta(days={"Day":1,"Week":7,"Month":30}.get(params["date"],30)))
    sort = params.get("sort") or "Trending"
    if sort == "Following":
        walls = walls.filter(owner__in=Follow.objects.filter(user=user).values("creator"))
    elif sort == "Downloads":
        walls = walls.order_by("-downloads", "-pk")
    elif sort == "Favorites":
        walls = walls.order_by("-saves", "-pk")
    elif sort == "Trending":
        walls = trending(walls)
    return walls
