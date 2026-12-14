import logging
import time
from dotenv import load_dotenv
from typing import Any, Optional
import uuid

import replicate
import requests

from django.db import DatabaseError
from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone

from .billing import premium_status
from .models import AIGeneration
from catalog.models import Wallpaper
from catalog.discovery import visible
from catalog.media import ingest


# Normalize various output shapes from Replicate into a single image URL
def _extract_image_url(o: Any) -> Optional[str]:
    try:
        # Case 1: direct string URL
        if isinstance(o, str):
            return o
        # Replicate FileOutput objects expose their temporary URL here.
        output_url = getattr(o, "url", None)
        if output_url:
            return str(output_url)
        # Case 2: list/tuple of URLs or dicts
        if isinstance(o, (list, tuple)) and len(o) > 0:
            first = o[0]
            if isinstance(first, str):
                return first
            if isinstance(first, dict):
                # common keys
                for key in ("url", "image", "src"):
                    if key in first and isinstance(first[key], str):
                        return first[key]
                # nested
                if "images" in first and isinstance(first["images"], list) and first["images"]:
                    img0 = first["images"][0]
                    if isinstance(img0, str):
                        return img0
                    if isinstance(img0, dict):
                        for key in ("url", "image", "src"):
                            if key in img0 and isinstance(img0[key], str):
                                return img0[key]
        # Case 3: dict output
        if isinstance(o, dict):
            # direct keys
            for key in ("url", "image", "output"):
                val = o.get(key)
                if isinstance(val, str):
                    return val
                if isinstance(val, (list, tuple)) and val:
                    if isinstance(val[0], str):
                        return val[0]
                    if isinstance(val[0], dict):
                        for k in ("url", "image", "src"):
                            if k in val[0] and isinstance(val[0][k], str):
                                return val[0][k]
            # nested images
            images = o.get("images")
            if isinstance(images, (list, tuple)) and images:
                if isinstance(images[0], str):
                    return images[0]
                if isinstance(images[0], dict):
                    for k in ("url", "image", "src"):
                        if k in images[0] and isinstance(images[0][k], str):
                            return images[0][k]
    except Exception:
        return None
    return None

logger = logging.getLogger(__name__)
JOB = "studio_prediction"


def _pending(request, username):
    job = request.session.get(JOB)
    if job and job["owner"] == username and time.time() - job["started"] < 1800:
        return job
    return None


def _used(username):
    return AIGeneration.objects.filter(
        username=username, created_at__date=timezone.now().date()
    ).count()


def _start(request, username):
    prompt = request.POST.get("prompt", "").strip()
    if not prompt:
        return JsonResponse({"error": "Describe your wallpaper first."}, status=400)
    if not premium_status(request) and _used(username) >= 3:
        return JsonResponse({"error": "Daily limit reached.", "upgrade": True}, status=403)

    style = request.POST.get("style", "")[:100]
    if style:
        prompt += ", " + style
    ratio = request.POST.get("aspect_ratio")
    if ratio not in {"9:16", "16:9", "1:1", "21:9"}:
        ratio = "9:16"

    prediction = replicate.models.predictions.create(
        model="google/nano-banana-2",
        input={"prompt": prompt, "aspect_ratio": ratio, "resolution": "4K", "output_format": "png"},
    )
    # Keep the provider ID and publishing choice server-side across short requests.
    request.session[JOB] = {
        "id": prediction.id, "owner": username, "started": time.time(),
        "prompt": prompt, "style": style, "ratio": ratio,
        "public": request.POST.get("publish") == "yes", "key": uuid.uuid4().hex,
    }
    return JsonResponse({"pending": True}, status=202)


def _finish(job, url):
    # Retrying a status check after a dropped response must not consume another credit.
    AIGeneration.objects.get_or_create(
        username=job["owner"], image_url=url,
        defaults={"prompt": job["prompt"], "aspect_ratio": job["ratio"]},
    )
    try:
        image = requests.get(url, timeout=(4, 12))
        image.raise_for_status()
        mime = image.headers.get("Content-Type", "").split(";")[0]
        extension = {"image/png": "png", "image/webp": "webp"}.get(mime, "jpg")
        key = f'ai/{job["key"]}.{extension}'
        wall = Wallpaper.objects.filter(key=key, owner=job["owner"]).first()
        if not wall:
            wall = ingest(image.content, key, job["owner"], job["prompt"][:90],
                          "AI, " + (job["style"] or "Digital art"), job["public"], job["prompt"])
        return JsonResponse({"success": True, "image_url": wall.preview, "detail": wall.link})
    except Exception:
        logger.exception("Studio could not store the generated wallpaper")
        return JsonResponse({"success": True, "image_url": url, "temporary": True})


def _poll(request, job):
    if not job:
        return JsonResponse({"error": "No active generation. Check your Studio history."}, status=409)
    prediction = replicate.predictions.get(job["id"])
    if prediction.status in {"starting", "processing", "queued"}:
        return JsonResponse({"pending": True}, status=202)
    url = _extract_image_url(prediction.output) if prediction.status == "succeeded" else None
    if not url:
        logger.warning("Studio prediction ended with status %s", prediction.status)
        # Django skips session saves on 5xx responses. Persist terminal failures.
        request.session.pop(JOB, None)
        return JsonResponse({"error": "Generation failed or was canceled. Try another prompt."}, status=422)
    response = _finish(job, url)
    request.session.pop(JOB, None)
    return response


def generate_image(request):
    username = request.session.get("username")
    job = _pending(request, username)
    if request.method == "POST":
        if not username:
            return JsonResponse({"error": "Your session expired. Sign in again."}, status=401)
        if request.headers.get("X-Requested-With") != "XMLHttpRequest":
            return JsonResponse({"error": "Invalid request"}, status=400)
        try:
            if request.POST.get("action") == "status":
                return _poll(request, job)
            if job:
                return JsonResponse({"pending": True}, status=202)
            load_dotenv()
            return _start(request, username)
        except DatabaseError:
            logger.exception("Studio database error")
            return JsonResponse({"error": "Studio could not access your generation history."}, status=503)
        except Exception:
            logger.exception("Studio prediction request failed")
            return JsonResponse({"error": "Studio could not reach the image provider. Refresh Studio to check progress."}, status=502)

    return render(request, "generate_image.html", {
        "remaining": max(0, 3 - _used(username)) if username else 3,
        "is_premium": request.session.get("is_premium"),
        "recent": visible(username).filter(owner=username, ai=True)[:8] if username else [],
        "pending": bool(job),
        "username": username,
        "profile_picture_url": f"/profile-picture/{username}/" if username else "/static/images/dpfp.png",
    })
