from django.shortcuts import render

from .billing import checkout_return, premium_status
from catalog.discovery import home_data


def homepage(request):
    username = request.session.get('username')
    profile_picture_url = '/static/images/dpfp.png'
    if username:
        profile_picture_url = f'/profile-picture/{username}'
    is_premium = premium_status(request)

    response = checkout_return(request)
    if response is not None:
        return response

    return render(request, 'homepage.html', {
        'username': username,
        'profile_picture_url': profile_picture_url,
        'is_premium': is_premium,
        **home_data(username),
    })

def about(request):
    username = request.session.get('username')
    profile_picture_url = '/static/images/dpfp.png'
    if username:
        # Use the URL name instead of hardcoding the path
        profile_picture_url = f'/profile-picture/{username}'

    return render(request, 'about.html', {'username': username, 'profile_picture_url': profile_picture_url})
