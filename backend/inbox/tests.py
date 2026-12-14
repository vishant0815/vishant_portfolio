from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import ContactMessage


class InboxAdminTests(TestCase):
    """The table belongs to the FastAPI service, so the test creates it itself."""

    @classmethod
    def setUpClass(cls):
        # Created before the class-level transaction opens (SQLite can't alter schema inside one).
        with connection.schema_editor() as editor:
            editor.create_model(ContactMessage)
        super().setUpClass()

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        with connection.schema_editor() as editor:
            editor.delete_model(ContactMessage)

    def setUp(self):
        admin = get_user_model().objects.create_superuser("owner", "owner@example.com", "a-long-test-password")
        self.client.force_login(admin)
        self.message = ContactMessage.objects.create(
            name="Recruiter", email="recruiter@example.com", message="Are you free for a chat?", created_at=timezone.now()
        )

    def test_inbox_lists_messages(self):
        response = self.client.get(reverse("admin:inbox_contactmessage_changelist"))
        self.assertContains(response, "Recruiter")
        self.assertContains(response, "New")

    def test_opening_a_message_marks_it_read(self):
        self.client.get(reverse("admin:inbox_contactmessage_change", args=[self.message.pk]))
        self.message.refresh_from_db()
        self.assertTrue(self.message.is_read)

    def test_messages_cannot_be_added_in_admin(self):
        response = self.client.get(reverse("admin:inbox_contactmessage_add"))
        self.assertEqual(response.status_code, 403)

    def add(self, **fields):
        values = {"name": "Visitor", "email": "visitor@example.com", "message": "Hello", "created_at": timezone.now()}
        return ContactMessage.objects.create(**{**values, **fields})

    def run_action(self, action, *messages):
        return self.client.post(
            reverse("admin:inbox_contactmessage_changelist"),
            {"action": action, "_selected_action": [m.pk for m in messages]},
        )

    def test_bulk_actions_mark_messages_read_and_unread(self):
        other = self.add()

        self.run_action("mark_read", self.message, other)
        self.assertEqual(set(ContactMessage.objects.values_list("is_read", flat=True)), {True})

        self.run_action("mark_unread", other)
        self.assertEqual(
            dict(ContactMessage.objects.values_list("pk", "is_read")), {self.message.pk: True, other.pk: False}
        )

    def test_opening_one_message_leaves_the_others_unread(self):
        other = self.add()
        self.client.get(reverse("admin:inbox_contactmessage_change", args=[self.message.pk]))
        other.refresh_from_db()
        self.assertFalse(other.is_read)

    def test_read_messages_lose_the_new_badge(self):
        self.message.is_read = True
        self.message.save()
        response = self.client.get(reverse("admin:inbox_contactmessage_changelist"))
        self.assertContains(response, "Recruiter")
        self.assertNotContains(response, ">New<")

    def test_long_messages_are_cut_short_in_the_list(self):
        self.add(message="word " * 100)
        response = self.client.get(reverse("admin:inbox_contactmessage_changelist"))
        self.assertContains(response, "…")
        self.assertNotContains(response, "word " * 30)

    def test_search_looks_inside_the_message_text(self):
        self.add(name="Someone else", message="Question about the Kafka project")
        response = self.client.get(reverse("admin:inbox_contactmessage_changelist"), {"q": "kafka"})
        self.assertContains(response, "Someone else")
        self.assertNotContains(response, "Recruiter")

    def test_html_sent_through_the_form_is_shown_as_text_not_run(self):
        self.add(name="<script>alert(1)</script>", email="x@example.com", message="<img src=x onerror=alert(2)>")
        response = self.client.get(reverse("admin:inbox_contactmessage_changelist"))
        self.assertNotContains(response, "<script>alert(1)</script>")
        self.assertNotContains(response, "<img src=x")
        self.assertContains(response, "&lt;script&gt;alert(1)&lt;/script&gt;")

    def test_the_email_column_is_a_mailto_link(self):
        response = self.client.get(reverse("admin:inbox_contactmessage_changelist"))
        self.assertContains(response, '<a href="mailto:recruiter@example.com">recruiter@example.com</a>', html=True)

    def test_a_message_reads_as_name_and_email(self):
        self.assertEqual(str(self.message), "Recruiter <recruiter@example.com>")
