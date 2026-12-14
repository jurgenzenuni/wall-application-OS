from dotenv import load_dotenv
from typing import Any, Optional
import uuid

import replicate
import requests

from django.db import connection
from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone

from .billing import premium_status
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

def generate_image(request):
    username = request.session.get('username')
    profile_picture_url = '/static/images/dpfp.png'

    if username:
        profile_picture_url = f'/profile-picture/{username}'

    # Load environment variables from .env file
    load_dotenv()

    if request.method == 'POST' and username:
        if not request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({'error': 'Invalid request'}, status=400)

        prompt = request.POST.get('prompt')
        if not prompt or not prompt.strip():
            return JsonResponse({'error':'Describe your wallpaper first.'}, status=400)
        style = request.POST.get('style')
        if style:
            prompt += ', ' + style[:100]
        aspect_ratio = request.POST.get('aspect_ratio', '9:16')
        if aspect_ratio not in {'9:16', '16:9', '1:1', '21:9'}:
            aspect_ratio = '9:16'

        is_premium = premium_status(request)

        # Check daily limit (skip if premium)
        today = timezone.now().date()
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT COUNT(*)
                FROM ai_generations
                WHERE username = %s
                AND DATE(created_at) = %s
            """, [username, today])
            daily_count = cursor.fetchone()[0]

            if not is_premium and daily_count >= 3:
                return JsonResponse({
                    'error': 'Daily limit reached! You can generate up to 3 images per day.',
                    'upgrade': True
                }, status=403)

        try:
            output = replicate.run(
                "google/nano-banana-2",
                input={
                    "prompt": prompt,
                    "aspect_ratio": aspect_ratio,
                    "resolution": "4K",
                    "output_format": "png"
                }
            )

            image_url = _extract_image_url(output)
            if not image_url:
                # Log unexpected shape for debugging
                print("Unexpected Replicate output shape:", type(output), output)
                return JsonResponse({'error': 'Failed to parse image URL from model output'}, status=500)

            # Record the generation in database
            with connection.cursor() as cursor:
                cursor.execute("""
                    INSERT INTO ai_generations
                    (username, prompt, image_url, aspect_ratio, created_at)
                    VALUES (%s, %s, %s, %s, %s)
                """, [username, prompt, image_url, aspect_ratio, timezone.now()])

            # Download the image and mirror it into our S3 + DB like manual uploads
            try:
                r = requests.get(image_url, timeout=30)
                if not r.ok or not r.content:
                    raise RuntimeError(f"Failed to download generated image: status {r.status_code}")

                content = r.content
                # Infer content type and extension
                content_type = r.headers.get('Content-Type', 'image/jpeg')
                ext = 'jpg'
                if 'png' in content_type:
                    ext = 'png'
                elif 'jpeg' in content_type or 'jpg' in content_type:
                    ext = 'jpg'
                elif 'webp' in content_type:
                    ext = 'webp'

                wall = ingest(content, f'ai/{uuid.uuid4().hex}.{ext}', username,
                              prompt[:90], "AI, " + (style or "Digital art"),
                              request.POST.get("publish") == "yes", prompt)
                return JsonResponse({"success": True, "image_url": wall.preview, "detail": wall.link})

            except Exception as e:
                # If mirroring fails, still return the generated image URL so the user sees it
                print(f"S3 mirror failed: {e}")
                return JsonResponse({'success': True, 'image_url': image_url, 'mirror_error': str(e)})

        except Exception as e:
            print(f"Error generating image: {str(e)}")  # Add logging
            return JsonResponse({'error': str(e)}, status=500)

    from .models import AIGeneration
    used = AIGeneration.objects.filter(username=username, created_at__date=timezone.now().date()).count() if username else 0
    return render(request, 'generate_image.html', {
        'remaining': max(0, 3-used), 'is_premium': request.session.get('is_premium'),
        'recent': visible(username).filter(owner=username, ai=True)[:8] if username else [],

        'image_url': None,
        'username': username,
        'profile_picture_url': profile_picture_url
    })
