from catalog.models import PinnedThread, Shelf, Wallpaper
from catalog.discovery import EDITOR_SHELF
from django.contrib import admin
from .models import WallifyUser, AIGeneration

@admin.register(WallifyUser)
class WallifyUserAdmin(admin.ModelAdmin):
    list_display = ('id', 'username', 'firstname', 'lastname', 'email')
    search_fields = ('username', 'email', 'firstname', 'lastname')
    ordering = ('id',)

@admin.register(AIGeneration)
class AIGenerationAdmin(admin.ModelAdmin):
    list_display = ('id', 'username', 'prompt', 'created_at')
    search_fields = ('username', 'prompt')
    ordering = ('-created_at',)


@admin.register(PinnedThread)
class PinnedThreadAdmin(admin.ModelAdmin):
    list_display = ["thread_id"]


@admin.register(Wallpaper)
class WallpaperAdmin(admin.ModelAdmin):
    list_display = ("id", "title", "owner", "featured")
    search_fields = ("title", "tags", "owner")
    actions = ("feature", "unfeature")
    ordering = ("-pk",)

    def get_queryset(self, request):
        from django.db.models import Exists, OuterRef
        selected = Shelf.objects.filter(**EDITOR_SHELF, walls=OuterRef("pk"))
        return super().get_queryset(request).filter(public=True).annotate(picked=Exists(selected))

    @admin.display(boolean=True, description="Editor's Picks", ordering="picked")
    def featured(self, wall):
        return wall.picked

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_readonly_fields(self, request, obj=None):
        return [field.name for field in Wallpaper._meta.fields]

    @admin.action(description="Add to Editor’s Picks", permissions=["change"])
    def feature(self, request, queryset):
        shelf, _ = Shelf.objects.get_or_create(**EDITOR_SHELF)
        additions = queryset.exclude(shelf=shelf)
        if shelf.walls.count() + additions.count() > 5:
            self.message_user(request, "Choose up to five picks. Remove an existing pick first.", level="WARNING")
            return
        shelf.walls.add(*additions)
        self.message_user(request, "Updated Editor’s Picks.")

    @admin.action(description="Remove from Editor’s Picks", permissions=["change"])
    def unfeature(self, request, queryset):
        shelf = Shelf.objects.filter(**EDITOR_SHELF).first()
        if shelf:
            shelf.walls.remove(*queryset)
        self.message_user(request, "Updated Editor’s Picks.")
