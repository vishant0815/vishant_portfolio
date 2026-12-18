"""What the public API hides, how the health check reports a database outage, and response caching."""

from unittest import mock

from django.conf import settings
from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from . import views
from .models import Certification, Education, Experience, Profile, Project, Skill, SkillCategory, Stat


class HiddenContentTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_portfolio", verbosity=0)

    def setUp(self):
        cache.clear()
        self.client = APIClient()

    def portfolio(self):
        return self.client.get(reverse("portfolio")).json()

    def test_hidden_roles_are_left_out_everywhere(self):
        role = Experience.objects.first()
        Experience.objects.filter(pk=role.pk).update(is_visible=False)

        self.assertNotIn(role.pk, [r["id"] for r in self.portfolio()["experience"]])
        self.assertNotIn(role.pk, [r["id"] for r in self.client.get(reverse("experience-list")).json()])
        self.assertEqual(self.client.get(reverse("experience-detail", args=[role.pk])).status_code, 404)

    def test_hidden_skill_areas_are_left_out_everywhere(self):
        area = SkillCategory.objects.first()
        SkillCategory.objects.filter(pk=area.pk).update(is_visible=False)

        self.assertNotIn(area.slug, [c["slug"] for c in self.portfolio()["skill_categories"]])
        self.assertNotIn(area.slug, [c["slug"] for c in self.client.get(reverse("skill-category-list")).json()])
        detail = self.client.get(reverse("skill-category-detail", kwargs={"slug": area.slug}))
        self.assertEqual(detail.status_code, 404)

    def test_a_hidden_skill_is_dropped_from_project_and_role_tags(self):
        project = Project.objects.filter(is_visible=True, skills__isnull=False).distinct().first()
        skill = project.skills.first()
        Skill.objects.filter(pk=skill.pk).update(is_visible=False)

        detail = self.client.get(reverse("project-detail", kwargs={"slug": project.slug})).json()
        self.assertNotIn(skill.name, detail["skills"])
        for role in self.portfolio()["experience"]:
            self.assertNotIn(skill.name, role["skills"])

    def test_hidden_stats_education_and_certifications_are_left_out(self):
        for model in (Stat, Education, Certification):
            model.objects.update(is_visible=False)

        data = self.portfolio()
        self.assertEqual((data["stats"], data["education"], data["certifications"]), ([], [], []))

    def test_the_homepage_still_loads_before_a_profile_exists(self):
        Profile.objects.all().delete()

        response = self.client.get(reverse("portfolio"))
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.json()["profile"])


class HealthCheckTests(TestCase):
    def test_a_database_outage_reports_degraded_with_503(self):
        broken = mock.MagicMock()
        broken.cursor.side_effect = Exception("could not connect to server")

        with mock.patch.object(views, "connection", broken):
            response = APIClient().get(reverse("health"))

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"status": "degraded", "database": "unavailable"})

    def test_the_health_check_is_never_cached(self):
        self.assertNotIn("max-age", APIClient().get(reverse("health")).get("Cache-Control", ""))


class CachingTests(TestCase):
    # cache_page reads API_CACHE_SECONDS once, when views.py is imported, so the
    # lifetime comes from the environment rather than from override_settings.
    @classmethod
    def setUpTestData(cls):
        call_command("seed_portfolio", verbosity=0)

    def setUp(self):
        cache.clear()

    def test_public_responses_are_cached_until_the_cache_expires(self):
        client = APIClient()
        first = client.get(reverse("portfolio"))
        self.assertIn(f"max-age={settings.API_CACHE_SECONDS}", first["Cache-Control"])

        Project.objects.update(is_visible=False)
        second = client.get(reverse("portfolio"))
        self.assertEqual(second.json()["projects"], first.json()["projects"])

        cache.clear()
        self.assertEqual(client.get(reverse("portfolio")).json()["projects"], [])
