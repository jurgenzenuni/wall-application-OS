from django.urls import path

from . import views

urlpatterns = [
    path("daily/desktop.jpg", views.daily_desktop, name="daily_desktop"),
    path("premium/", views.premium, name="premium"),
    path("wallpaper/<int:pk>/<slug:slug>/", views.detail, name="wall"),
    path("media/<int:pk>/<str:variant>/", views.asset, name="asset"),
    path("wallpaper/<int:pk>/", views.change, name="change"),
    path("collection/<int:pk>/", views.shelf, name="shelf"),
    path('gallery/', views.gallery, name='gallery'),
    path('upload_image/', views.upload, name='upload_image'),
]
