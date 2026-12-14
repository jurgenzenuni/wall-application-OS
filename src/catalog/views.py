from io import BytesIO
from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.core.validators import URLValidator
from django.db.models import F, Q, Sum
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST
from PIL import Image, ImageOps

from app.image_utils import convert_image_to_jpeg
from app.models import WallifyUser
from .discovery import FILTERS, daily_pick, gallery_results, visible
from .media import client, ingest, publish
from .persistence import edit_metadata, record, toggle_favorite
from .models import Creator, Follow, Notice, Shelf, Wallpaper, Search


def premium(request):
    return render(request, "premium.html", context(request))


def context(request):
    user = request.session.get("username")
    return dict(username=user, profile_picture_url=f"/profile-picture/{user}/" if user else "",
                is_premium=request.session.get("is_premium"))


def daily_desktop(request):
    wall = daily_pick(Wallpaper.objects.filter(public=True))
    if not wall:
        raise Http404
    return asset(request, wall.pk, "desktop")


def page_data(request, walls):
    params = request.GET.copy()
    params.pop("page", None)
    return dict(page=Paginator(walls, 24).get_page(request.GET.get("page")), params=params.urlencode())


def gallery(request):
    user = request.session.get("username")
    params = request.GET
    limit = Search._meta.get_field("term").max_length
    query = params.get("q", "").strip()[:limit]
    if query and params.get("submitted") == "search" and not params.get("page"):
        search, _ = Search.objects.get_or_create(term=query.casefold()[:limit])
        Search.objects.filter(pk=search.pk).update(count=F("count")+1)
    if params.get("sort") == "Following" and not user:
        return redirect("signin")
    walls = gallery_results(user, params, query)
    filters = [(k, v, params.get(k)) for k, v in FILTERS.items()]
    return render(request, "gallery.html", dict(**context(request), query=query, filters=filters, suggestions=Search.objects.filter(count__gte=3).order_by("-count")[:8],
                                              **page_data(request, walls)))


def detail(request, pk, slug):
    user = request.session.get("username")
    wall = get_object_or_404(visible(user), pk=pk)
    if request.path != wall.link:
        return redirect(wall.link)
    Wallpaper.objects.filter(pk=pk).update(views=F("views")+1)
    record(user, wall, "recent")
    tags = [t.strip() for t in wall.tags.split(",") if t.strip()][:12]
    similar = Q(owner=wall.owner)
    if wall.hue:
        similar |= Q(hue=wall.hue)
    for tag in tags[:3]:
        similar |= Q(tags__icontains=tag)
    shelves = Shelf.objects.filter(owner=user).order_by("name")
    if not wall.public:
        shelves = shelves.filter(public=False)
    return render(request, "detail.html", dict(**context(request), wall=wall, tags=tags,
        shelves=shelves, related=visible(user).filter(
            similar, public=True).exclude(pk=pk)[:8]))


def asset(request, pk, variant):
    user = request.session.get("username")
    wall = get_object_or_404(visible(user), pk=pk)
    if variant in ("thumb", "preview"):
        if wall.public:
            return redirect(wall.asset(variant))
        return HttpResponse(bytes(getattr(wall.draft, variant)), content_type="image/webp",
                            headers={"Cache-Control":"private, no-store"})
    sizes = {"phone": (1080,1920), "desktop": (1920,1080), "tablet": (2048,1536),
             "wide": (2560,1080), "dual": (3840,1080), "4k": (3840,2160)}
    if variant != "original" and variant not in sizes:
        raise Http404
    if not wall.public:
        data = bytes(wall.draft.original)
    else:
        data = client().get_object(Bucket=settings.AWS_STORAGE_BUCKET_NAME,
                                   Key="images/" + wall.key)["Body"].read()
    stream = BytesIO(data)
    filename = Path(wall.key).name
    if variant in sizes:
        try:
            center = tuple(max(0, min(1, float(request.GET.get(k, 50))/100)) for k in ("x","y"))
        except ValueError:
            return HttpResponse(status=400)
        with Image.open(stream) as image:
            crop = ImageOps.fit(ImageOps.exif_transpose(image).convert("RGB"), sizes[variant],
                                centering=center, method=Image.Resampling.LANCZOS)
            stream = BytesIO()
            crop.save(stream, "JPEG", quality=94)
            stream.seek(0)
        filename = f"scenary-{pk}-{variant}.jpg"
    Wallpaper.objects.filter(pk=pk).update(downloads=F("downloads")+1)
    record(user, wall, "downloads")
    return FileResponse(stream, as_attachment=True, filename=filename,
                        headers={"Cache-Control":"private, no-store"})


@require_POST
def change(request, pk):
    user = request.session.get("username")
    if not user:
        return redirect("signin")
    wall = get_object_or_404(visible(user), pk=pk)
    action = request.POST.get("action")
    if action == "save":
        return JsonResponse({"saved": toggle_favorite(user, wall)})
    if action == "collect":
        if request.POST.get("public") and not wall.public:
            return HttpResponse("Choose a private collection for a private wallpaper.", status=400)
        name = request.POST.get("name", "").strip()[:64]
        if name:
            shelf, _ = Shelf.objects.get_or_create(owner=user, name=name,
                defaults={"public":bool(request.POST.get("public"))})
        else:
            shelf = get_object_or_404(Shelf, owner=user, pk=request.POST.get("shelf") or None)
        if shelf.public and not wall.public:
            return HttpResponse("Choose a private collection for a private wallpaper.", status=400)
        shelf.walls.add(wall)
        return redirect("shelf", pk=shelf.pk)
    if action == "cover" and wall.public:
        Creator.objects.update_or_create(user=user, defaults={"cover":wall})
        return redirect("profile")
    if wall.owner != user:
        raise Http404
    if action == "publish" and not wall.public:
        draft = wall.draft
        publish(wall, bytes(draft.original), {key:bytes(getattr(draft,key)) for key in ("thumb","preview")})
    elif action == "edit":
        edit_metadata(wall, request.POST["title"], request.POST["tags"])
    return redirect(wall.link)


def shelf(request, pk):
    user = request.session.get("username")
    group = get_object_or_404(Shelf.objects.filter(Q(public=True)|Q(owner=user)), pk=pk)
    if request.method == "POST" and user == group.owner:
        if "remove" in request.POST:
            group.walls.remove(request.POST["remove"])
        elif not group.public and group.walls.filter(public=False).exists():
            return HttpResponse("Remove private wallpapers before sharing this collection.", status=400)
        else:
            group.public = not group.public
            group.save()
        return redirect("shelf", pk=pk)
    return render(request, "shelf.html", dict(**context(request), group=group,
                  **page_data(request, visible(user).filter(shelf=group))))


def library(request, owner):
    user = request.session.get("username")
    if not WallifyUser.objects.filter(username=owner).exists() and not Wallpaper.objects.filter(owner=owner, public=True).exists():
        raise Http404
    me = user == owner
    creator, _ = Creator.objects.get_or_create(user=owner)
    if request.method == "POST" and user:
        if me:
            url = request.POST.get("website", "").strip()
            if url:
                try:
                    URLValidator(schemes=["http","https"])(url)
                except ValidationError:
                    return HttpResponse("Enter a valid website address", status=400)
            creator.interests = request.POST.get("interests","")[:160]
            creator.bio = request.POST.get("bio","")[:240]
            creator.website = url[:200]
            creator.save()
        else:
            follow, new = Follow.objects.get_or_create(user=user, creator=owner)
            if new:
                Notice.objects.create(user=owner, text=f"{user} followed you", link=reverse("profile_other",args=[user]))
            else:
                follow.delete()
        return redirect("profile_other", username=owner)
    pool = visible(user)
    uploads = pool.filter(owner=owner)
    groups = Shelf.objects.filter(owner=owner)
    tabs = ["Uploads","Collections"]
    if me:
        tabs += ["Favorites","Studio","Recent","Downloads","Updates"]
    else:
        groups = groups.filter(public=True)
    tab = request.GET.get("tab","Uploads")
    if tab == "Saved":
        tab = "Favorites"  # Keep old profile bookmarks working.
    walls = uploads
    activities = {"Favorites": "saved", "Recent": "recent", "Downloads": "downloads"}
    if me and tab in activities:
        walls = pool.filter(activity__user=user, activity__kind=activities[tab]).order_by("-activity__updated","-pk")
    elif tab == "Studio" and me:
        walls = uploads.filter(ai=True)
    return render(request, "profile.html", dict(**context(request), me=me, creator=creator,
        followers=Follow.objects.filter(creator=owner).count(), following=Follow.objects.filter(
            creator=owner, user=user).exists(), groups=groups, tabs=tabs, tab=tab,
        updates=Notice.objects.filter(user=user).order_by("-created")[:40] if me else [],
        total=uploads.count(), downloads=Wallpaper.objects.filter(owner=owner,public=True).aggregate(
            total=Sum("downloads"))["total"] or 0, **page_data(request,walls)))


@require_POST
def upload(request):
    user = request.session.get("username")
    if not user:
        return HttpResponse(status=403)
    files = request.FILES.getlist("image")
    if not 1 <= len(files) <= 10:
        return HttpResponse("Choose 1–10 images.",status=400)
    tags = request.POST.get("description","")[:500]
    for file in files:
        try:
            data = convert_image_to_jpeg(file)
        except (OSError, ValueError, Image.DecompressionBombError):
            return HttpResponse("Unable to read this image.",status=400)
        ingest(data, uuid4().hex+".jpg", user, request.POST.get("title","").strip() or Path(file.name).stem,
               tags, request.POST.get("visibility","public") == "public")
    return redirect("profile")
