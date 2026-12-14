import os

import stripe
from dotenv import load_dotenv

from django.db import DatabaseError, connection
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect
from django.views.decorators.csrf import csrf_exempt
from django.urls import reverse


def premium_status(request):
    username = request.session.get("username")
    if not username:
        return False
    if request.session.get("is_premium"):
        return True
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT premium FROM wallify_users WHERE username = %s", [username])
            row = cursor.fetchone()
    except DatabaseError:
        return False
    enabled = bool(row and row[0])
    request.session["is_premium"] = enabled
    return enabled


def checkout_return(request):
    # If returned from Stripe checkout with a session_id, verify and upgrade without waiting for webhook
    session_id = request.GET.get('session_id')
    if request.GET.get('checkout') == 'success' and session_id:
        try:
            load_dotenv()
            stripe.api_key = os.getenv('STRIPE_SECRET_KEY')
            sess = stripe.checkout.Session.retrieve(session_id)
            # Accept paid/complete subscription sessions
            mode_ok = (sess.get('mode') == 'subscription')
            paid_ok = (sess.get('payment_status') == 'paid') or (sess.get('status') in ('complete', 'completed'))
            # Identify username via metadata or client_reference_id
            uname = None
            md = sess.get('metadata') or {}
            if isinstance(md, dict):
                uname = md.get('username')
            if not uname:
                uname = sess.get('client_reference_id')
            if mode_ok and paid_ok and uname:
                with connection.cursor() as cursor:
                    cursor.execute("UPDATE wallify_users SET premium = 1 WHERE username = %s", [uname])
                if request.session.get('username') == uname:
                    request.session['is_premium'] = True
                # Redirect to clean URL
                return redirect('homepage')
        except Exception as e:
            # Best-effort; ignore errors here and just render normally
            print('Checkout verification failed:', str(e))

def create_checkout_session(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)

    load_dotenv()
    stripe.api_key = os.getenv('STRIPE_SECRET_KEY')
    price_id = os.getenv('STRIPE_PRICE_ID')
    app_base_url = os.getenv('APP_BASE_URL', 'http://localhost:8000')

    username = request.session.get('username')
    if not username:
        return JsonResponse({'error': 'login_required'}, status=401)

    try:
        # Try to supply customer email for better linkage (optional)
        customer_email = None
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT email FROM wallify_users WHERE username = %s", [username])
                row = cursor.fetchone()
                if row and row[0]:
                    customer_email = row[0]
        except Exception:
            customer_email = None

        session = stripe.checkout.Session.create(
            mode='subscription',
            line_items=[{
                'price': price_id,
                'quantity': 1,
            }],
            success_url=f"{app_base_url}/?checkout=success&session_id={{CHECKOUT_SESSION_ID}}",
            cancel_url=app_base_url.rstrip("/") + reverse("premium"),
            client_reference_id=username,
            customer_email=customer_email,
            metadata={
                'username': username
            }
        )
        return JsonResponse({'url': session.get('url')})
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)



@csrf_exempt
def stripe_webhook(request):
    # Verify webhook signature and mark user premium on checkout success
    load_dotenv()
    webhook_secret = os.getenv('STRIPE_WEBHOOK_SECRET')
    payload = request.body
    sig_header = request.META.get('HTTP_STRIPE_SIGNATURE', '')

    if not webhook_secret:
        return HttpResponse(status=400)

    try:
        event = stripe.Webhook.construct_event(
            payload=payload,
            sig_header=sig_header,
            secret=webhook_secret
        )
    except Exception:
        return HttpResponse(status=400)

    print('Stripe webhook event:', event.get('type'))
    if event['type'] == 'checkout.session.completed':
        session = event['data']['object']
        md = session.get('metadata') or {}
        username = None
        if isinstance(md, dict):
            username = md.get('username')
        if not username:
            username = session.get('client_reference_id')
        if username:
            try:
                with connection.cursor() as cursor:
                    cursor.execute("UPDATE wallify_users SET premium = 1 WHERE username = %s", [username])
                # best-effort: if the user is the current session, update session flag
                if request.session.get('username') == username:
                    request.session['is_premium'] = True
            except Exception:
                pass

    return HttpResponse(status=200)
