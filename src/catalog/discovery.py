"""Read-only wallpaper queries shared by the homepage, gallery and Studio."""
from datetime import timedelta

from django.db.models import Count, Exists, F, OuterRef, Q, Subquery
from django.utils import timezone

from .models import Activity, Creator, Follow, Shelf, Wallpaper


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


# Ownerless shelves cannot be created or edited through a visitor's profile.
EDITOR_SHELF = {"owner": "", "name": "Editor's Picks"}

CATEGORIES = [
    ("Nature", "nature"), ("Anime", "anime"), ("Cars", "cars"),
    ("Gaming", "gaming"), ("Space", "space"), ("Architecture", "architecture"),
    ("Minimalist", "minimal"), ("Abstract", "abstract"), ("Dark & OLED", "dark"),
    ("Fantasy", "fantasy"),
]


HERO_TERMS = ("mountain lake", "galaxy", "sunset", "alpine")
EDITOR_TERMS = ("mountain range", "pink flowers", "motorcycle", "colorful ocean",
                "snowy cabin", "earth", "forest", "clouds")


def featured_images(pool):
    # Resolve one cover per topic in a single round trip. Only public IDs
    # are considered, even if an editor later changes a wallpaper's visibility.
    covers = {}
    public = Wallpaper.objects.filter(public=True)
    for label, term in CATEGORIES:
        matches = public.filter(Q(tags__icontains=term) | Q(title__icontains=term))
        covers[label] = Subquery(matches.order_by("-pk").values("pk")[:1])
    # Favor descriptive titles for large features. Older imports often have
    # just one title word and a long list of generic search tags.
    for term in HERO_TERMS + EDITOR_TERMS:
        matches = public.filter(title__icontains=term)
        covers[term] = Subquery(matches.order_by("-pk").values("pk")[:1])
    fields = {f"cover_{i}": query for i, query in enumerate(covers.values())}
    row = public.annotate(**fields).values_list(*fields).order_by("pk").first() or ()
    ids = dict(zip(covers, row))
    images = pool.in_bulk([pk for pk in ids.values() if pk])
    return {name: images[pk] for name, pk in ids.items() if pk in images}


def home_data(user):
    pool = visible(user).filter(public=True)
    covers = featured_images(pool)
    categories = [(name, term, covers[name]) for name, term in CATEGORIES if name in covers]
    curated = list(pool.filter(shelf__in=Shelf.objects.filter(**EDITOR_SHELF))[:5])
    popular = list(trending(pool)[:4])
    slides = list(dict.fromkeys([
        covers[k] for k in HERO_TERMS if k in covers
    ] + popular))[:4]

    taken = {wall.pk for wall in popular + slides + curated}
    taken.update(cover.pk for _, _, cover in categories)

    def take(source, count):
        selection = list(source.exclude(pk__in=taken)[:count])
        taken.update(wall.pk for wall in selection)
        return selection

    editors = curated[:]
    for key in EDITOR_TERMS:
        cover = covers.get(key)
        if cover and cover.pk not in taken and len(editors) < 5:
            editors.append(cover)
            taken.add(cover.pk)
    if len(editors) < 5:
        editors.extend(take(pool, 5 - len(editors)))

    arrivals = take(pool, 8)
    community = take(pool.exclude(owner=""), 4)
    picks = []
    if user:
        favorite = pool.filter(saved=True).exclude(hue="").values("hue").order_by().annotate(
            total=Count("pk")).order_by("-total").first()
        interests = Creator.objects.filter(user=user).values_list("interests", flat=True).first()
        matches = Q(hue=favorite["hue"]) if favorite else Q()
        for term in (interests or "").split(",")[:6]:
            if term.strip():
                matches |= Q(tags__icontains=term.strip()) | Q(title__icontains=term.strip())
        if matches:
            candidates = pool.filter(matches, saved=False)
            picks = take(candidates, 4) or list(candidates[:4])

    return dict(slides=slides, categories=categories, popular=popular, editors=editors,
                picks=picks, arrivals=arrivals, community=community)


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
