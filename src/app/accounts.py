import os

from django.conf import settings
from django.contrib.auth import logout
from django.contrib.auth.hashers import check_password, make_password
from django.db import connection
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect, render

from catalog import views as catalog
from catalog.models import Creator


def signin(request):
    if request.method == 'GET':
        return render(request, 'login.html')
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')

        with connection.cursor() as cursor:
            cursor.execute("SELECT username, password, premium FROM wallify_users WHERE username = %s", [username])
            user_data = cursor.fetchone()

        if user_data:
            # Extract hashed password from database
            hashed_password = user_data[1]
            premium_flag = user_data[2] if len(user_data) > 2 else 0

            # Check if the provided password matches the hashed password
            if check_password(password, hashed_password):
                request.session['username'] = username
                request.session['is_premium'] = bool(premium_flag)
                return JsonResponse({'success': True})
            else:
                return JsonResponse({'success': False, 'message': 'Invalid username or password'})
        else:
            return JsonResponse({'success': False, 'message': 'Invalid username or password'})

def signup(request):
    if request.method == 'GET':
        return render(request, 'signup.html')
    if request.method == 'POST':
        # Retrieve form data
        firstname = request.POST.get('firstname')
        lastname = request.POST.get('lastname')
        email = request.POST.get('email')
        username = request.POST.get('username')
        password1 = request.POST.get('password1')
        password2 = request.POST.get('password2')

        if not username or len(username)>50 or '/' in username or not password1:
            return JsonResponse({'success': False, 'message': 'Enter a valid username and password.'})
        # Basic form validation
        if password1 != password2:
            return JsonResponse({'success': False, 'message': 'Passwords do not match'})

        try:
            # Hash the password
            hashed_password = make_password(password1)

            # Get the path to the static file
            pfp_path = os.path.join(settings.BASE_DIR, 'app', 'static', 'images', 'dpfp.png')

            # Read the default profile picture as binary data
            with open(pfp_path, 'rb') as pfp_file:
                pfp_blob = pfp_file.read()

            # Insert data into the database
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO wallify_users (firstname, lastname, email, username, password, pfp)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    [firstname, lastname, email, username, hashed_password, pfp_blob]
                )

            request.session['username'] = username
            request.session['is_premium'] = False
            if request.POST.get("interests"):
                Creator.objects.update_or_create(user=username, defaults={"interests":request.POST["interests"][:160]})
            return JsonResponse({'success': True})
        except Exception as e:
            return JsonResponse({'success': False, 'message': str(e)})

    return HttpResponse(status=405)

def logout_view(request):
    logout(request)  # Log out the user
    return redirect('homepage')  # Redirect to the homepage or any other page

#User PFP
def serve_profile_picture(request, user_id):
    with connection.cursor() as cursor:
        cursor.execute("SELECT pfp FROM wallify_users WHERE id = %s", [user_id])
        result = cursor.fetchone()

    if result:
        pfp_blob = result[0]
        if pfp_blob:
            return HttpResponse(pfp_blob, content_type='image/png')

    return HttpResponse(status=404)

def get_profile_picture(request, username):
    with connection.cursor() as cursor:
        cursor.execute("SELECT pfp FROM wallify_users WHERE username = %s", [username])
        row = cursor.fetchone()
        if row:
            pfp_data = row[0]
            response = HttpResponse(pfp_data, content_type='image/jpeg')  # Adjust content_type as needed
            return response
    return HttpResponse(status=404)

def profile(request, username=None):
    # Get the username of the logged-in user from the session
    logged_in_username = request.session.get('username')

    # Redirect to login if no username is in session
    if not logged_in_username and not username:
        return redirect('signin')

    # If no username is provided, use the session username for the logged-in user's profile
    if username is None:
        username = logged_in_username

    # Handle profile picture update (only for the logged-in user)
    if request.method == 'POST' and logged_in_username == username:
        if 'newProfilePicture' in request.FILES:
            try:
                profile_picture = request.FILES['newProfilePicture']
                file_content = profile_picture.read()

                # Update the user's profile picture in the database
                with connection.cursor() as cursor:
                    cursor.execute("""
                        UPDATE wallify_users
                        SET pfp = %s
                        WHERE username = %s
                    """, [file_content, logged_in_username])

                # Redirect to the home page after update
                # If AJAX, return JSON so client can close modal without full redirect
                if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                    return JsonResponse({'success': True})
                return redirect('profile')

            except Exception as e:
                # Handle the error (e.g., display an error message)
                if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                    return JsonResponse({'success': False, 'message': 'Failed to update profile picture'}, status=500)
                return render(request, 'profile.html', {'error': 'Failed to update profile picture'})

    return catalog.library(request, username)
