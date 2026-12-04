"""Unit tests for the validation and display rules on the content models."""

from datetime import date
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import SimpleTestCase, TestCase

from .models import Education, Experience, Profile, Project, Stat, split_lines


class SplitLinesEdgeCaseTests(SimpleTestCase):
    def test_empty_and_whitespace_only_text_gives_no_points(self):
        self.assertEqual(split_lines(""), [])
        self.assertEqual(split_lines("   \n\t\n  "), [])

    def test_windows_line_endings_and_surrounding_spaces(self):
        self.assertEqual(split_lines("  first point \r\n\r\n second point\r\n"), ["first point", "second point"])

    def test_only_leading_bullets_are_removed(self):
        self.assertEqual(split_lines("- well-tested code\n* CI/CD - GitHub Actions"), [
            "well-tested code",
            "CI/CD - GitHub Actions",
        ])


class HighlightListTests(SimpleTestCase):
    def test_every_model_with_highlights_returns_them_as_a_list(self):
        text = "- Built the API\n\n- Wrote the tests\n"
        for model in (Project, Experience, Education):
            with self.subTest(model=model.__name__):
                self.assertEqual(model(highlights=text).highlight_list, ["Built the API", "Wrote the tests"])

    def test_blank_highlights_give_an_empty_list(self):
        self.assertEqual(Project(highlights="").highlight_list, [])


class StatDisplayTests(TestCase):
    def test_a_saved_whole_number_shows_without_point_zero(self):
        # The database returns 25 as Decimal("25.0"); the label should still read "25+".
        stat = Stat.objects.create(label="REST APIs designed", value=Decimal("25"), suffix="+")
        stat.refresh_from_db()
        self.assertEqual(stat.value, Decimal("25.0"))
        self.assertEqual(str(stat), "25+ REST APIs designed")

    def test_round_hundreds_do_not_turn_into_scientific_notation(self):
        self.assertEqual(str(Stat(label="users", value=Decimal("100.0"), suffix="+")), "100+ users")
        self.assertEqual(str(Stat(label="rows", value=Decimal("2000.0"), suffix="k")), "2000k rows")

    def test_decimals_prefix_and_suffix_are_kept(self):
        self.assertEqual(str(Stat(label="uptime", value=Decimal("99.5"), suffix="%")), "99.5% uptime")
        self.assertEqual(str(Stat(label="saved", value=Decimal("1.5"), prefix="£", suffix="k")), "£1.5k saved")

    def test_plain_numbers_set_before_saving_also_work(self):
        self.assertEqual(str(Stat(label="projects", value=12, suffix="+")), "12+ projects")
        self.assertEqual(str(Stat(label="faster", value=0.5, suffix="s")), "0.5s faster")


class ExperienceDateTests(SimpleTestCase):
    def role(self, start, end):
        return Experience(role="Developer", company="Acme", start_date=start, end_date=end)

    def test_end_date_before_start_date_is_rejected(self):
        with self.assertRaises(ValidationError) as caught:
            self.role(date(2024, 6, 1), date(2024, 5, 31)).clean()
        self.assertIn("end_date", caught.exception.message_dict)

    def test_same_day_and_current_roles_are_allowed(self):
        self.role(date(2024, 6, 1), date(2024, 6, 1)).clean()
        self.role(date(2024, 6, 1), None).clean()


class SingleProfileTests(TestCase):
    def profile(self):
        return Profile(full_name="Test Person", headline="Developer", summary="About me")

    def test_the_first_profile_is_allowed(self):
        self.profile().clean()

    def test_a_second_profile_is_rejected(self):
        self.profile().save()
        with self.assertRaisesMessage(ValidationError, "Only one profile is allowed"):
            self.profile().clean()

    def test_the_existing_profile_can_still_be_edited(self):
        existing = self.profile()
        existing.save()
        existing.headline = "Senior developer"
        existing.clean()
