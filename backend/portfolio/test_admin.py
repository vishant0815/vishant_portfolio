"""The admin: edits show on the site straight away, and there is only ever one profile."""

from types import SimpleNamespace

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management import call_command
from django.test import RequestFactory, TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from .admin import ClearCacheOnSaveMixin
from .models import Certification, Education, Experience, Profile, Project, Skill, SkillCategory, Stat

PORTFOLIO_MODELS = (Profile, Stat, SkillCategory, Skill, Experience, Project, Education, Certification)


class AdminTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_portfolio", verbosity=0)
        cls.owner = get_user_model().objects.create_superuser("owner", "owner@example.com", "a-long-test-password")

    def setUp(self):
        cache.clear()
        self.client.force_login(self.owner)


class CacheClearingTests(AdminTestCase):
    def test_every_portfolio_model_clears_the_cache_when_edited_in_the_admin(self):
        for model in PORTFOLIO_MODELS:
            with self.subTest(model=model.__name__):
                self.assertIsInstance(admin.site._registry[model], ClearCacheOnSaveMixin)

    def test_each_kind_of_admin_change_clears_cached_responses(self):
        model_admin = admin.site._registry[Stat]
        request = RequestFactory().post("/")
        request.user = self.owner
        stat = Stat.objects.first()
        no_m2m = SimpleNamespace(save_m2m=lambda: None)

        changes = {
            "save": lambda: model_admin.save_model(request, stat, form=None, change=True),
            "save related": lambda: model_admin.save_related(request, no_m2m, formsets=[], change=True),
            "delete one": lambda: model_admin.delete_model(request, Stat.objects.last()),
            "delete selected": lambda: model_admin.delete_queryset(request, Stat.objects.filter(pk=stat.pk)),
        }
        for name, change in changes.items():
            with self.subTest(change=name):
                cache.set("cached-response", "stale")
                change()
                self.assertIsNone(cache.get("cached-response"))

    def test_an_edit_through_the_admin_form_shows_on_the_api_at_once(self):
        api = APIClient()
        stat = Stat.objects.order_by("order").first()
        before = api.get(reverse("portfolio")).json()["stats"]
        self.assertNotIn("Edited in the admin", [s["label"] for s in before])

        response = self.client.post(reverse("admin:portfolio_stat_change", args=[stat.pk]), {
            "label": "Edited in the admin", "value": "7", "prefix": "", "suffix": "+", "context": "",
            "order": stat.order, "is_visible": "on",
        })
        self.assertEqual(response.status_code, 302)

        after = api.get(reverse("portfolio")).json()["stats"]
        self.assertIn("Edited in the admin", [s["label"] for s in after])


class ProfileAdminTests(AdminTestCase):
    def test_a_second_profile_cannot_be_added(self):
        self.assertEqual(self.client.get(reverse("admin:portfolio_profile_add")).status_code, 403)

    def test_the_first_profile_can_be_added(self):
        Profile.objects.all().delete()
        self.assertEqual(self.client.get(reverse("admin:portfolio_profile_add")).status_code, 200)

    def test_the_profile_can_still_be_edited(self):
        profile = Profile.objects.get()
        self.assertEqual(self.client.get(reverse("admin:portfolio_profile_change", args=[profile.pk])).status_code, 200)


class AdminPagesTests(AdminTestCase):
    def test_every_change_list_loads_with_seeded_content(self):
        for model in PORTFOLIO_MODELS:
            with self.subTest(model=model.__name__):
                url = reverse(f"admin:portfolio_{model._meta.model_name}_changelist")
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_skill_areas_show_how_many_skills_they_hold(self):
        area = SkillCategory.objects.first()
        self.assertEqual(admin.site._registry[SkillCategory].skill_count(area), area.skills.count())

    def test_the_admin_is_for_staff_only(self):
        self.client.logout()
        response = self.client.get(reverse("admin:portfolio_project_changelist"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("admin:login"), response["Location"])
