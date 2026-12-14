from io import BytesIO
from django.test import TransactionTestCase, override_settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from app.models import SupportThread
from django.db import connection
from PIL import Image

from unittest.mock import patch
from app.models import AIGeneration, ThreadMessage
from .models import Wallpaper, Activity, Shelf, Draft


def legacy_tables():
    with connection.cursor() as cursor:
        cursor.execute("""CREATE TABLE IF NOT EXISTS wallify_users (
            id INTEGER PRIMARY KEY, username TEXT UNIQUE, firstname TEXT, lastname TEXT,
            email TEXT, password TEXT, premium INTEGER DEFAULT 0, pfp BLOB)""")
    existing = connection.introspection.table_names()
    with connection.schema_editor() as editor:
        for model in (AIGeneration, SupportThread, ThreadMessage):
            if model._meta.db_table not in existing:
                editor.create_model(model)


@override_settings(SECURE_SSL_REDIRECT=False, AWS_STORAGE_BUCKET_NAME="unit-test")
class CatalogTests(TransactionTestCase):
    def setUp(self):
        if connection.vendor != "sqlite":
            self.skipTest("Requires SQLite fixture tables")
        storage = patch("catalog.media.client")
        self.s3 = storage.start().return_value
        self.addCleanup(storage.stop)
        reader = patch("catalog.views.client", return_value=self.s3)
        reader.start()
        self.addCleanup(reader.stop)
        legacy_tables()
        with connection.cursor() as cursor:
            cursor.execute("DELETE FROM wallify_users")
        self.client.post("/signup/",dict(username="kai",password1="test",password2="test"))
        content = BytesIO()
        Image.new("RGB",(160,90),"blue").save(content,"PNG")
        self.s3.get_object.return_value = {"Body": BytesIO(content.getvalue())}
        self.response = self.client.post("/upload_image/",dict(
            image=SimpleUploadedFile("ocean.png",content.getvalue()),visibility="private",description="deep blue"))
        self.wall = Wallpaper.objects.get(owner="kai")
        self.action = f"/wallpaper/{self.wall.pk}/"

    def test_private(self):
        self.assertEqual(self.response.status_code,302)
        self.assertEqual(self.client.get(self.wall.preview).status_code,200)
        self.client.logout()
        self.assertEqual(self.client.get(self.wall.link).status_code,404)
        self.assertEqual(self.client.get(self.wall.preview).status_code,404)
        self.client.post("/signup/",dict(username="lee",password1="test",password2="test"))
        self.assertEqual(self.client.get(self.wall.link).status_code,404)
        self.assertEqual(self.client.post(self.action,{"action":"publish"}).status_code,404)
        self.assertNotContains(self.client.get("/profile/kai/"),"ocean.png")

    def test_pages_and_actions(self):
        self.client.post(self.action,{"action":"publish"})
        for path in ["/","/gallery/","/gallery/?sort=Favorites","/profile/","/profile/?tab=Studio",
                     "/generate_image/","/about/","/support/","/support/create/","/premium/",
                     "/signin/","/signup/",self.wall.link]:
            self.assertEqual(self.client.get(path).status_code,200,path)
        self.assertContains(self.client.get("/gallery/?q=deep+blue&shape=Desktop&color=Blue"),self.wall.link)
        self.assertNotContains(self.client.get("/gallery/?shape=Mobile"),self.wall.link)
        for saved in (True,False):
            self.assertEqual(self.client.post(self.action,{"action":"save"}).json()["saved"],saved)
            self.assertEqual(Activity.objects.filter(kind="saved").exists(),saved)
        self.client.post(self.action,{"action":"collect","name":"Desk"})
        link = f"/collection/{Shelf.objects.get().pk}/"
        self.assertContains(self.client.get(link),self.wall.link)
        response = self.client.get(f"/media/{self.wall.pk}/phone/?x=10")
        self.assertEqual(Image.open(BytesIO(b"".join(response.streaming_content))).size,(1080,1920))
        self.client.logout()
        self.assertEqual(self.client.get(link).status_code,404)

    def test_post_and_reply(self):
        self.client.post(self.action, {"action":"publish"})
        self.client.post("/support/create/", dict(title="My scene", category="showcase",
                                               content="Which wallpaper?", image=self.wall.pk))
        thread = SupportThread.objects.get(title="My scene")
        url = f"/support/thread/{thread.pk}/"
        self.assertContains(self.client.get(url), self.wall.link)
        self.client.post(url, dict(content="This one", parent=thread.messages.first().pk))
        reply = thread.messages.last()
        self.client.post(url, dict(vote=reply.pk))
        self.client.post(url, dict(answer=reply.pk))
        self.assertContains(self.client.get(url), "Accepted answer")
        self.assertContains(self.client.get("/support/?order=active"), "My scene")

    def test_search_consolidation(self):
        from importlib import import_module
        from django.apps import apps
        from .models import Search

        migration = import_module("catalog.migrations.0005_consolidate_search_history")
        Search.objects.create(term="ocean", count=3)
        with connection.cursor() as cursor:
            cursor.execute("CREATE TABLE search_logs (search_term TEXT UNIQUE, search_count INTEGER)")
            cursor.executemany("INSERT INTO search_logs VALUES (%s, %s)", [("ocean", 4), ("x"*233, 1)])
        with connection.schema_editor() as editor:
            migration.consolidate_search_history(apps, editor)
            migration.consolidate_search_history(apps, editor)
        self.assertNotIn("search_logs", connection.introspection.table_names())
        self.assertEqual(Search.objects.get(term="ocean").count, 7)
        self.assertEqual(Search.objects.get(term="x"*233).count, 1)

    def test_daily_and_search(self):
        self.client.post(self.action, {"action":"publish"})
        result = self.client.get("/daily/desktop.jpg")
        self.assertEqual(Image.open(BytesIO(b"".join(result.streaming_content))).size,(1920,1080))
        from .models import Search
        self.client.get("/gallery/")
        self.client.get("/gallery/?q=deep&submitted=search")
        self.client.get("/gallery/?q=deep&submitted=search&page=2")
        self.assertEqual(Search.objects.get().count,1)
        term = "x" * 233
        result = self.client.get("/gallery/", {"q": term, "submitted": "search"})
        self.assertContains(result, 'maxlength="255"')
        self.assertEqual(Search.objects.get(term=term).count, 1)

    def test_follow_and_personalization(self):
        self.client.post(self.action, {"action":"publish"})
        self.client.logout()
        self.client.post("/signup/",dict(username="rose",password1="test",password2="test",interests="deep"))
        self.client.post("/profile/kai/")
        self.assertContains(self.client.get("/gallery/?sort=Following"),self.wall.link)
        self.assertContains(self.client.get("/"),"Inspired by your favorites")
        self.client.post(self.action,{"action":"save"})
        favorites = self.client.get("/profile/?tab=Favorites")
        self.assertContains(favorites, self.wall.link)
        self.assertContains(favorites, 'aria-pressed="true"')
        self.assertContains(self.client.get("/profile/?tab=Saved"),self.wall.link)
        self.assertEqual(self.client.get("/").status_code,200)

    def test_publication_and_metadata_sync(self):
        self.assertTrue(Draft.objects.filter(wall=self.wall).exists())
        self.client.post(self.action, {"action": "publish"})
        self.assertFalse(Draft.objects.filter(wall=self.wall).exists())
        self.client.post(self.action, {"action": "edit", "title": "Sea", "tags": "coast"})
        self.wall.refresh_from_db()
        self.assertEqual(self.wall.tags, "coast")
        self.assertEqual(self.wall.title, "Sea")
        self.assertTrue(self.wall.public)

    def test_favorites_for_private_and_public_images(self):
        for public in (False, True):
            if public:
                self.client.post(self.action, {"action": "publish"})
            for added in (True, False):
                response = self.client.post(self.action, {"action": "save"})
                self.assertEqual(response.json()["saved"], added)
                self.assertEqual(Activity.objects.filter(
                    user="kai", wall=self.wall, kind="saved"
                ).exists(), added)

    def test_account_routes_and_studio_assets(self):
        from django.contrib.staticfiles import finders
        for script in ("account-modals", "studio", "theme", "premium"):
            self.assertTrue(finders.find(script + ".js"))
        self.assertContains(self.client.get("/generate_image/"), "studio.js")
        self.client.get("/logout/")
        self.assertNotContains(self.client.get("/generate_image/"), "studio.js")
        response = self.client.post("/signin/", {"username": "kai", "password": "test"})
        self.assertTrue(response.json()["success"])
        self.assertContains(self.client.get("/profile/"), "@kai")

    @patch("app.studio.requests.get")
    @patch("app.studio.replicate")
    def test_studio_creates_private_draft(self, provider, download):
        generate = provider.models.predictions.create
        generate.return_value.id = "prediction-1"
        prediction = provider.predictions.get.return_value
        prediction.status = "processing"
        prediction.output = ["https://example.invalid/image.png"]
        content = BytesIO()
        Image.new("RGB", (100, 100), "red").save(content, "JPEG")
        download.return_value.content = content.getvalue()
        download.return_value.headers = {"Content-Type": "image/jpeg"}
        response = self.client.post(
            "/generate_image/", {"prompt": "sky", "aspect_ratio": "16:9"},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(response.status_code, 202)
        self.assertContains(self.client.get("/generate_image/"), 'data-pending="true"')
        self.assertEqual(self.studio_post(prompt="duplicate").status_code, 202)
        generate.assert_called_once()
        self.assertEqual(self.studio_post(action="status").status_code, 202)
        download.assert_not_called()
        provider.predictions.get.assert_called_once_with("prediction-1")
        prediction.status = "succeeded"
        response = self.studio_post(action="status")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.studio_post(action="status").status_code, 409)
        self.assertEqual(generate.call_args.kwargs["input"]["aspect_ratio"], "16:9")
        self.assertIn("detail", response.json())
        self.assertFalse(Wallpaper.objects.get(ai=True).public)

    @patch("app.billing.stripe.checkout.Session.create")
    def test_checkout_links(self, checkout):
        checkout.return_value = {"url": "https://example.invalid/checkout"}
        response = self.client.post("/billing/checkout")
        self.assertEqual(response.json(), checkout.return_value)
        self.assertTrue(checkout.call_args.kwargs["cancel_url"].endswith("/premium/"))
        self.assertEqual(checkout.call_args.kwargs["client_reference_id"], "kai")

    def studio_post(self, **data):
        return self.client.post("/generate_image/", data, HTTP_X_REQUESTED_WITH="XMLHttpRequest")

    def test_studio_expired_session_returns_json(self):
        self.client.logout()
        response = self.studio_post(prompt="sky")
        self.assertEqual(response.status_code, 401)
        self.assertIn("error", response.json())

    @patch("app.studio.replicate")
    def test_studio_failed_prediction_clears_pending(self, provider):
        provider.models.predictions.create.return_value.id = "prediction-2"
        self.assertEqual(self.studio_post(prompt="sky").status_code, 202)
        provider.predictions.get.return_value.status = "failed"
        with self.assertLogs("app.studio", level="WARNING"):
            response = self.studio_post(action="status")
        self.assertEqual(response.status_code, 422)
        self.assertIn("error", response.json())
        self.assertEqual(self.studio_post(action="status").status_code, 409)

    def test_wallpaper_metadata_stays_off_cards(self):
        self.client.post(self.action, {"action": "publish"})
        self.wall.refresh_from_db()
        for path in ("/", "/gallery/", "/profile/"):
            page = self.client.get(path)
            self.assertContains(page, f'data-wall="{self.wall.pk}"')
            self.assertContains(page, f'alt="{self.wall.title}"')
            self.assertNotContains(page, 'class="caption"')
            self.assertNotContains(page, f'>{self.wall.title}<')
        detail = self.client.get(self.wall.link)
        self.assertContains(detail, '<details class="wallpaper-info">')
        self.assertContains(detail, 'href="/gallery/?q=deep%20blue"')

    def test_homepage_features_only_public_wallpapers(self):
        from .discovery import home_data

        for index in range(30):
            Wallpaper.objects.create(key=f"feature-{index}", title="Forest",
                                     tags="nature, forest", owner="author", public=True)
        data = home_data("kai")
        groups = [data[name] for name in ("popular", "editors", "community", "arrivals")]
        self.assertEqual([len(group) for group in groups], [4, 5, 4, 8])
        ids = [wall.pk for group in groups for wall in group]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertNotIn(self.wall.pk, ids)
        self.assertTrue(all(w.public for w in data["slides"]))
        self.assertContains(self.client.get("/"), "discover.js")

    def test_editor_actions(self):
        from django.contrib import admin
        from django.test import RequestFactory
        from .discovery import home_data

        wall = Wallpaper.objects.create(key="pick.jpg", owner="author", title="Seaside")
        request = RequestFactory().get("/admin/")
        editor = admin.site._registry[Wallpaper]
        with patch.object(editor, "message_user"):
            queryset = editor.get_queryset(request)
            self.assertFalse(queryset.filter(pk=self.wall.pk).exists())
            editor.feature(request, queryset)
            self.assertEqual(home_data(None)["editors"], [wall])
            editor.unfeature(request, queryset)
            self.assertFalse(editor.get_queryset(request).get(pk=wall.pk).picked)
