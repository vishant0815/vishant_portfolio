"""The seed command: its data, what a re-run keeps, what --reset removes, and the cache."""

from io import StringIO

from django.core.cache import cache
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase

from .management.commands import seed_portfolio as seed
from .models import Certification, Education, Experience, Profile, Project, Skill, SkillCategory, Stat


def run_seed(*args) -> str:
    out = StringIO()
    call_command("seed_portfolio", *args, stdout=out)
    return out.getvalue()


class SeedDataTests(SimpleTestCase):
    """A typo in the CV data would only show up as a KeyError half-way through a deploy."""

    def test_every_skill_used_by_a_role_or_project_is_defined(self):
        defined = {name for names in seed.SKILLS.values() for name in names}
        for item in seed.EXPERIENCE + seed.PROJECTS:
            with self.subTest(item=item.get("key") or item.get("slug")):
                self.assertEqual(set(item["skills"]) - defined, set())

    def test_featured_skills_are_defined(self):
        defined = {name for names in seed.SKILLS.values() for name in names}
        self.assertEqual(seed.FEATURED_SKILLS - defined, set())

    def test_each_skill_belongs_to_one_area_and_slugs_are_unique(self):
        names = [name for names in seed.SKILLS.values() for name in names]
        self.assertEqual(len(names), len(set(names)))
        slugs = [p["slug"] for p in seed.PROJECTS]
        self.assertEqual(len(slugs), len(set(slugs)))


class SeedCommandTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_portfolio", verbosity=0)
        cls.seeded = cls.counts()

    @staticmethod
    def counts():
        models = (Stat, SkillCategory, Skill, Experience, Project, Education, Certification, Profile)
        return {model.__name__: model.objects.count() for model in models}

    def add_admin_content(self):
        Project.objects.create(title="Side project", slug="side-project", tagline="Added in the admin")
        Skill.objects.create(name="Rust", category=SkillCategory.objects.first())

    def test_a_re_run_keeps_content_added_in_the_admin(self):
        self.add_admin_content()
        run_seed()
        self.assertTrue(Project.objects.filter(slug="side-project").exists())
        self.assertTrue(Skill.objects.filter(name="Rust").exists())

    def test_a_re_run_overwrites_admin_edits_to_cv_records(self):
        project = Project.objects.get(slug=seed.PROJECTS[0]["slug"])
        project.title = "Edited title"
        project.save()

        run_seed()
        project.refresh_from_db()
        self.assertEqual(project.title, seed.PROJECTS[0]["title"])

    def test_reset_removes_everything_else_and_loads_the_cv_again(self):
        self.add_admin_content()
        output = run_seed("--reset")

        self.assertIn("Existing portfolio content deleted.", output)
        self.assertFalse(Project.objects.filter(slug="side-project").exists())
        self.assertFalse(Skill.objects.filter(name="Rust").exists())
        self.assertEqual(self.counts(), self.seeded)

    def test_the_summary_line_reports_what_was_loaded(self):
        output = run_seed()
        self.assertIn(f"{self.seeded['Skill']} skills", output)
        self.assertIn(f"{self.seeded['Project']} projects", output)
        self.assertIn(f"{self.seeded['Certification']} certifications", output)

    def test_seeding_clears_cached_api_responses(self):
        cache.set("cached-portfolio-response", "stale")
        run_seed()
        self.assertIsNone(cache.get("cached-portfolio-response"))
