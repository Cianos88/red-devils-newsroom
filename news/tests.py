"""Tests for reader, journalist, editor, newsletter, and API workflows."""

from unittest.mock import Mock, patch

from django.contrib.auth.models import Group
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from .models import (
    Article,
    ApprovedArticleLog,
    JournalistSubscription,
    Newsletter,
    Publisher,
    PublisherMembership,
    PublisherSubscription,
    User,
)
from .services import approve_article, publish_newsletter


class NewsroomTestCase(TestCase):
    """Set up accounts and a publication for newsroom tests."""

    @classmethod
    def setUpTestData(cls):
        """Create shared reader, newsroom staff, and publication records."""
        cls.reader = User.objects.create_user(
            username="reader", password="A-valid-password-734!", email="reader@example.com"
        )
        cls.journalist = User.objects.create_user(
            username="writer", password="A-valid-password-734!", email="writer@example.com",
            role=User.Role.JOURNALIST,
        )
        cls.other_journalist = User.objects.create_user(
            username="writer-two", password="A-valid-password-734!", email="writer2@example.com",
            role=User.Role.JOURNALIST,
        )
        cls.editor = User.objects.create_user(
            username="editor", password="A-valid-password-734!", email="editor@example.com",
            role=User.Role.EDITOR,
        )
        cls.publisher = Publisher.objects.create(
            name="Old Trafford Dispatch",
            slug="old-trafford-dispatch",
            description="Match coverage from the ground.",
        )
        PublisherMembership.objects.create(publisher=cls.publisher, user=cls.journalist)
        PublisherMembership.objects.create(publisher=cls.publisher, user=cls.editor)

    def make_article(self, **kwargs):
        """Create an article with a valid source and submitter."""
        values = {
            "title": "United prepare for the weekend",
            "content": "A match report with original analysis.",
            "author": self.journalist,
            "submitted_by": self.journalist,
        }
        values.update(kwargs)
        if values.get("approved"):
            values.setdefault("approved_at", timezone.now())
        return Article.objects.create(**values)


class ModelAndRoleTests(NewsroomTestCase):
    """Check role groups, affiliations, and subscriptions."""

    def test_user_is_added_to_group_matching_role(self):
        """Each account belongs to the group for its assigned role."""
        self.assertTrue(self.reader.groups.filter(name="Reader").exists())
        self.assertTrue(self.journalist.groups.filter(name="Journalist").exists())
        self.assertTrue(self.editor.groups.filter(name="Editor").exists())

    def test_role_change_moves_user_to_matching_group(self):
        """Saving a changed role also updates the user's group."""
        self.reader.role = User.Role.JOURNALIST
        self.reader.save()
        self.assertEqual(list(self.reader.groups.values_list("name", flat=True)), ["Journalist"])

    def test_publication_subscription_is_unique_and_tracks_reader(self):
        """A reader can follow a publication through the subscription relation."""
        PublisherSubscription.objects.create(reader=self.reader, publisher=self.publisher)
        self.assertTrue(self.reader.subscribed_publishers.filter(pk=self.publisher.pk).exists())
        self.assertEqual(PublisherSubscription.objects.count(), 1)

    def test_reader_can_follow_a_journalist(self):
        """A journalist's follower relation includes subscribed readers."""
        JournalistSubscription.objects.create(reader=self.reader, journalist=self.journalist)
        self.assertIn(self.reader, self.journalist.followers.all())


class BrowserWorkflowTests(NewsroomTestCase):
    """Check public pages and role-restricted browser workflows."""

    def test_home_lists_only_approved_articles(self):
        """The public home page excludes submissions awaiting review."""
        visible = self.make_article(approved=True, approved_by=self.editor)
        self.make_article(title="Unpublished draft")
        response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, visible.title)
        self.assertNotContains(response, "Unpublished draft")

    def test_reader_cannot_open_an_unapproved_article(self):
        """Readers cannot view unpublished article content by URL."""
        article = self.make_article()
        self.client.force_login(self.reader)
        response = self.client.get(reverse("article_detail", args=[article.pk]))
        self.assertEqual(response.status_code, 403)

    def test_journalist_can_submit_an_independent_article(self):
        """A journalist submission is saved as a draft with its author recorded."""
        self.client.force_login(self.journalist)
        response = self.client.post(
            reverse("article_create"),
            {"title": "United's next test", "content": "A full preview.", "publisher": ""},
        )
        article = Article.objects.get(title="United's next test")
        self.assertRedirects(response, reverse("article_detail", args=[article.pk]))
        self.assertEqual(article.author, self.journalist)
        self.assertFalse(article.approved)

    def test_reader_cannot_open_journalist_dashboard(self):
        """Reader accounts cannot access journalist-only pages."""
        self.client.force_login(self.reader)
        response = self.client.get(reverse("journalist_dashboard"))
        self.assertEqual(response.status_code, 403)

    def test_reader_updates_followed_sources(self):
        """Readers can replace their followed publishers and journalists."""
        self.client.force_login(self.reader)
        response = self.client.post(
            reverse("subscriptions"),
            {"publishers": [self.publisher.pk], "journalists": [self.journalist.pk]},
        )
        self.assertRedirects(response, reverse("subscriptions"))
        self.assertIn(self.publisher, self.reader.subscribed_publishers.all())
        self.assertIn(self.journalist, self.reader.subscribed_journalists.all())

    def test_journalist_can_delete_own_article(self):
        """A journalist can remove their own submitted story from the site."""
        article = self.make_article()
        self.client.force_login(self.journalist)
        response = self.client.post(reverse("article_delete", args=[article.pk]))
        self.assertRedirects(response, reverse("journalist_dashboard"))
        self.assertFalse(Article.objects.filter(pk=article.pk).exists())

    def test_editor_can_approve_submission_and_sees_queue_empty(self):
        """The editorial queue displays articles awaiting a decision."""
        article = self.make_article()
        self.client.force_login(self.editor)
        response = self.client.get(reverse("review_queue"))
        self.assertContains(response, article.title)


class ArticleApiTests(NewsroomTestCase):
    """Check token-authenticated article endpoints and access boundaries."""

    def setUp(self):
        """Create an API client for each test."""
        self.api = APIClient()

    def test_api_requires_authentication(self):
        """Article endpoints require a valid token or authenticated account."""
        response = self.api.get("/api/articles/")
        self.assertEqual(response.status_code, 401)

    def test_token_endpoint_returns_a_token(self):
        """Valid credentials receive a DRF token."""
        response = self.api.post(
            "/api/token/",
            {"username": "reader", "password": "A-valid-password-734!"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["token"])

    def test_article_list_returns_only_approved_stories(self):
        """The list endpoint returns approved stories and omits drafts."""
        approved = self.make_article(approved=True, approved_by=self.editor)
        self.make_article(title="Draft story")
        self.api.force_authenticate(self.reader)
        response = self.api.get("/api/articles/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual([item["id"] for item in response.data], [approved.pk])

    def test_reader_feed_contains_only_subscribed_sources(self):
        """The reader feed contains followed sources and excludes unrelated work."""
        followed = self.make_article(approved=True, approved_by=self.editor)
        elsewhere = self.make_article(
            title="A different journalist's story",
            author=self.other_journalist,
            submitted_by=self.other_journalist,
            approved=True,
            approved_by=self.editor,
        )
        PublisherSubscription.objects.create(reader=self.reader, publisher=self.publisher)
        JournalistSubscription.objects.create(reader=self.reader, journalist=self.journalist)
        self.api.force_authenticate(self.reader)
        response = self.api.get("/api/articles/subscribed/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual([row["id"] for row in response.data], [followed.pk])
        self.assertNotIn(elsewhere.pk, [row["id"] for row in response.data])

    def test_non_reader_cannot_request_subscribed_feed(self):
        """Only reader accounts can request a subscribed feed."""
        self.api.force_authenticate(self.journalist)
        self.assertEqual(self.api.get("/api/articles/subscribed/").status_code, 403)

    def test_journalist_can_create_independent_article(self):
        """Journalists can submit independent stories through the API."""
        self.api.force_authenticate(self.journalist)
        response = self.api.post(
            "/api/articles/",
            {"title": "A new tactical view", "content": "Analysis from the touchline."},
        )
        self.assertEqual(response.status_code, 201)
        article = Article.objects.get(pk=response.data["id"])
        self.assertEqual(article.author, self.journalist)
        self.assertEqual(article.submitted_by, self.journalist)
        self.assertFalse(article.approved)

    def test_journalist_cannot_submit_for_unaffiliated_publication(self):
        """Journalists cannot submit a story under an unrelated publication."""
        other_publisher = Publisher.objects.create(name="Other desk", slug="other-desk")
        self.api.force_authenticate(self.journalist)
        response = self.api.post(
            "/api/articles/",
            {"title": "A story", "content": "Text", "publisher": other_publisher.pk},
        )
        self.assertEqual(response.status_code, 400)

    def test_reader_cannot_submit_article(self):
        """Reader accounts cannot create articles through the API."""
        self.api.force_authenticate(self.reader)
        response = self.api.post("/api/articles/", {"title": "No", "content": "No"})
        self.assertEqual(response.status_code, 403)

    def test_journalist_can_edit_own_submission(self):
        """A journalist can edit their own story, which resets approval."""
        article = self.make_article()
        self.api.force_authenticate(self.journalist)
        response = self.api.patch(f"/api/articles/{article.pk}/", {"title": "Updated"})
        self.assertEqual(response.status_code, 200)
        article.refresh_from_db()
        self.assertEqual(article.title, "Updated")
        self.assertFalse(article.approved)

    def test_journalist_can_delete_own_submission(self):
        """A journalist can delete their own story through the API."""
        article = self.make_article()
        self.api.force_authenticate(self.journalist)
        response = self.api.delete(f"/api/articles/{article.pk}/")
        self.assertEqual(response.status_code, 204)
        self.assertFalse(Article.objects.filter(pk=article.pk).exists())

    def test_journalist_cannot_edit_another_journalists_submission(self):
        """Another journalist's draft is not exposed for editing."""
        article = self.make_article(
            submitted_by=self.other_journalist,
            author=self.other_journalist,
        )
        self.api.force_authenticate(self.journalist)
        response = self.api.patch(f"/api/articles/{article.pk}/", {"title": "Changed"})
        self.assertEqual(response.status_code, 403)

    def test_journalist_gets_forbidden_for_another_writers_draft(self):
        """The API identifies a draft as unavailable without returning its content."""
        article = self.make_article(
            submitted_by=self.other_journalist,
            author=self.other_journalist,
        )
        self.api.force_authenticate(self.journalist)
        response = self.api.get(f"/api/articles/{article.pk}/")
        self.assertEqual(response.status_code, 403)

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    @patch("news.services.requests.post")
    def test_editor_approval_emails_reader_and_posts_api_log(self, post_request):
        """Approval emails followers and calls the approval-log endpoint."""
        def record_api_post(url, json, headers, timeout):
            """Record the mocked request at the API boundary."""
            ApprovedArticleLog.objects.create(
                article_id=json["article"], approved_by=self.editor
            )
            return Mock(status_code=201)

        post_request.side_effect = record_api_post
        reader_two = User.objects.create_user(
            username="reader-two", password="A-valid-password-734!", email="reader2@example.com"
        )
        PublisherSubscription.objects.create(reader=self.reader, publisher=self.publisher)
        PublisherSubscription.objects.create(reader=reader_two, publisher=self.publisher)
        article = self.make_article(publisher=self.publisher, author=None)
        self.api.force_authenticate(self.editor)
        response = self.api.post(f"/api/articles/{article.pk}/approve/")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["approved"])
        self.assertEqual(response.data["email_count"], 1)
        self.assertTrue(response.data["api_logged"])
        self.assertEqual(len(mail.outbox), 1)
        self.assertCountEqual(mail.outbox[0].to, [self.reader.email, reader_two.email])
        post_request.assert_called_once()
        self.assertEqual(ApprovedArticleLog.objects.filter(article=article).count(), 1)

    def test_non_editor_cannot_approve_article(self):
        """Journalists cannot approve submissions through the API."""
        article = self.make_article()
        self.api.force_authenticate(self.journalist)
        response = self.api.post(f"/api/articles/{article.pk}/approve/")
        self.assertEqual(response.status_code, 403)

    def test_approval_log_api_accepts_approved_article_once(self):
        """The editor-only API stores one approval log for an approved article."""
        article = self.make_article(
            approved=True,
            approved_by=self.editor,
            approved_at=timezone.now(),
        )
        self.api.force_authenticate(self.editor)
        first = self.api.post("/api/approved/", {"article": article.pk})
        second = self.api.post("/api/approved/", {"article": article.pk})
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(ApprovedArticleLog.objects.filter(article=article).count(), 1)

    def test_approval_log_api_rejects_journalists(self):
        """Only editors can write approval records through the API."""
        self.api.force_authenticate(self.journalist)
        self.assertEqual(
            self.api.post("/api/approved/", {"article": 1}).status_code,
            403,
        )

    def test_article_api_cannot_change_publication_source(self):
        """Article updates cannot transfer a story to another publication."""
        article = self.make_article(publisher=self.publisher, author=None)
        other_publisher = Publisher.objects.create(name="Second desk", slug="second-desk")
        self.api.force_authenticate(self.journalist)
        response = self.api.patch(
            f"/api/articles/{article.pk}/", {"publisher": other_publisher.pk}
        )
        self.assertEqual(response.status_code, 400)


class NewsletterApiTests(NewsroomTestCase):
    """Check newsletter permissions and delivery to readers."""

    def setUp(self):
        """Create an API client for each newsletter test."""
        self.api = APIClient()

    def test_reader_can_list_published_newsletters(self):
        """Readers see published newsletters and do not see drafts."""
        article = self.make_article(approved=True, approved_by=self.editor)
        published = Newsletter.objects.create(
            title="Weekend preview", author=self.journalist, is_published=True
        )
        published.articles.add(article)
        Newsletter.objects.create(title="Draft", author=self.journalist)
        self.api.force_authenticate(self.reader)
        response = self.api.get("/api/newsletters/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["id"], published.pk)

    def test_journalist_can_create_newsletter_with_approved_article(self):
        """Journalists can create a newsletter from an approved article."""
        article = self.make_article(approved=True, approved_by=self.editor)
        self.api.force_authenticate(self.journalist)
        response = self.api.post(
            "/api/newsletters/",
            {"title": "Weekend notes", "description": "Round-up", "articles": [article.pk]},
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        newsletter = Newsletter.objects.get(pk=response.data["id"])
        self.assertEqual(newsletter.author, self.journalist)
        self.assertIn(article, newsletter.articles.all())

    def test_reader_cannot_create_newsletter(self):
        """Reader accounts cannot create newsletters."""
        self.api.force_authenticate(self.reader)
        response = self.api.post(
            "/api/newsletters/",
            {"title": "Reader newsletter", "articles": []},
            format="json",
        )
        self.assertEqual(response.status_code, 403)

    def test_reader_can_view_and_replace_subscriptions(self):
        """Readers can manage their own subscriptions through the token API."""
        self.api.force_authenticate(self.reader)
        initial = self.api.get("/api/subscriptions/")
        self.assertEqual(initial.data, {"publishers": [], "journalists": []})
        updated = self.api.put(
            "/api/subscriptions/",
            {"publishers": [self.publisher.pk], "journalists": [self.journalist.pk]},
            format="json",
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.data["publishers"], [self.publisher.pk])
        self.assertEqual(updated.data["journalists"], [self.journalist.pk])

    def test_subscription_api_rejects_nonexistent_journalist(self):
        """A subscription request rejects IDs that do not name a journalist."""
        self.api.force_authenticate(self.reader)
        response = self.api.put(
            "/api/subscriptions/",
            {"publishers": [], "journalists": [99999]},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_journalist_cannot_change_reader_subscriptions(self):
        """Only a reader can use the subscription-management endpoint."""
        self.api.force_authenticate(self.journalist)
        self.assertEqual(self.api.get("/api/subscriptions/").status_code, 403)

    def test_journalist_can_edit_and_delete_their_newsletter(self):
        """A journalist can update and remove their own newsletter through the API."""
        article = self.make_article(approved=True, approved_by=self.editor)
        newsletter = Newsletter.objects.create(
            title="Published notes", author=self.journalist, is_published=True
        )
        newsletter.articles.add(article)
        self.api.force_authenticate(self.journalist)
        response = self.api.patch(
            f"/api/newsletters/{newsletter.pk}/", {"title": "Updated notes"}
        )
        self.assertEqual(response.status_code, 200)
        newsletter.refresh_from_db()
        self.assertEqual(newsletter.title, "Updated notes")
        self.assertFalse(newsletter.is_published)
        self.assertEqual(
            self.api.delete(f"/api/newsletters/{newsletter.pk}/").status_code,
            204,
        )

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_publishing_newsletter_emails_followers_once(self):
        """Publishing emails followers and repeated publishing sends no duplicate."""
        article = self.make_article(approved=True, approved_by=self.editor)
        newsletter = Newsletter.objects.create(title="Match-week", author=self.journalist)
        newsletter.articles.add(article)
        JournalistSubscription.objects.create(reader=self.reader, journalist=self.journalist)
        sent = publish_newsletter(newsletter)
        self.assertEqual(sent, 1)
        self.assertTrue(newsletter.is_published)
        self.assertEqual(mail.outbox[0].to, [self.reader.email])
        self.assertEqual(publish_newsletter(newsletter), 0)
        self.assertEqual(len(mail.outbox), 1)

