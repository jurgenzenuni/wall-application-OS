from django.contrib import admin
from django.urls import include, path
from django.views.generic import TemplateView

from . import accounts, billing, community, studio, views

urlpatterns = [
    path("", include("catalog.urls")),
    path("about/", views.about, name="about"),
    path('admin/', admin.site.urls),
    path('', views.homepage, name='homepage'),
    path('signin/', accounts.signin, name='signin'),
    path('signup/', accounts.signup, name='signup'),
    path('logout/', accounts.logout_view, name='logout'),
    path('profile_picture/<int:user_id>/', accounts.serve_profile_picture, name='serve_profile_picture'),
    path('profile-picture/<str:username>/', accounts.get_profile_picture, name='get_profile_picture'),
    path('profile/', accounts.profile, name='profile'),
    path('profile/<str:username>/', accounts.profile, name='profile_other'),
    path('generate_image/', studio.generate_image, name='generate_image'),
    path('support/', community.support, name='support'),
    path('support/thread/<int:thread_id>/', community.thread_detail, name='thread_detail'),
    path('support/create/', community.create_thread, name='create_thread'),
    path('support/thread/<int:thread_id>/status/<str:new_status>/', community.change_thread_status, name='change_thread_status'),
    path('support/thread/<int:thread_id>/delete/', community.delete_thread, name='delete_thread'),
    path('billing/checkout', billing.create_checkout_session, name='create_checkout_session'),
    path('stripe/webhook', billing.stripe_webhook, name='stripe_webhook'),
    path('google66235b9addae6fa9.html', TemplateView.as_view(template_name='google66235b9addae6fa9.html', content_type='text/html')),
]
