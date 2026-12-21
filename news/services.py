import logging
from smtplib import SMTPException

import requests
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.mail import send_mass_mail
from django.urls import reverse
from django.utils import timezone
from rest_framework.authtoken.models import Token

from .models import User

logger = logging.getLogger(__name__)


def article_subscriber_emails(article):
    """Return unique email addresses following the article's source."""
    if article.publisher_id:
        readers = User.objects.filter(
            role=User.Role.READER,
            publisher_subscriptions__publisher=article.publisher,
        )
    else:
        readers = User.objects.filter(
            role=User.Role.READER,
            journalist_subscriptions__journalist=article.author,
        )
    return list(readers.exclude(email="").values_list("email", flat=True).distinct())


def notify_readers(subject, message, recipients):
    """Send individual messages so readers cannot see other addresses."""
    messages = [
        (subject, message, settings.DEFAULT_FROM_EMAIL, [email]) for email in recipients
    ]
    try:
        return send_mass_mail(messages, fail_silently=False)
    except (OSError, SMTPException):
        logger.exception("Could not deliver newsroom email")
        return 0


def send_approved_article(article):
    """Email an approved article to the readers who follow its source."""
    recipients = article_subscriber_emails(article)
    if not recipients:
        return 0
    return notify_readers(
        subject=f"New article from {article.source_name}: {article.title}",
        message=f"{article.title}\n\n{article.content}",
        recipients=recipients,
    )


def post_approved_article_log(article, editor, request):
    """Post an approval record to this application's authenticated API."""
    token, _ = Token.objects.get_or_create(user=editor)
    endpoint = request.build_absolute_uri(reverse("api_approved_log"))
    try:
        response = requests.post(
            endpoint,
            json={"article": article.pk},
            headers={"Authorization": f"Token {token.key}"},
            timeout=5,
        )
        response.raise_for_status()
        return True
    except requests.RequestException:
        logger.exception("Could not log approval for article %s", article.pk)
        return False


def approve_article(article, editor, request):
    """Approve an article, email subscribers, and record the API event."""
    if article.approved:
        return {"email_count": 0, "api_logged": hasattr(article, "api_log")}

    article.approved = True
    article.approved_by = editor
    article.approved_at = timezone.now()
    article.rejected_at = None
    article.editor_note = ""
    article.save(
        update_fields=[
            "approved",
            "approved_by",
            "approved_at",
            "rejected_at",
            "editor_note",
            "updated_at",
        ]
    )
    email_count = send_approved_article(article)
    api_logged = post_approved_article_log(article, editor, request)
    return {"email_count": email_count, "api_logged": api_logged}


def reject_article(article, editor, note=""):
    """Mark an unapproved submission as rejected with an optional note."""
    if article.approved:
        raise ValidationError(
            "An approved article cannot be rejected from the review queue."
        )
    article.rejected_at = timezone.now()
    article.approved_by = editor
    article.editor_note = note.strip()[:300]
    article.save(
        update_fields=["rejected_at", "approved_by", "editor_note", "updated_at"]
    )


def newsletter_subscriber_emails(newsletter):
    """Return unique reader emails following sources in a newsletter."""
    publisher_ids = (
        newsletter.articles.filter(approved=True)
        .exclude(publisher__isnull=True)
        .values_list("publisher_id", flat=True)
    )
    journalist_ids = (
        newsletter.articles.filter(approved=True)
        .exclude(author__isnull=True)
        .values_list("author_id", flat=True)
    )
    publisher_emails = (
        User.objects.filter(
            role=User.Role.READER,
            publisher_subscriptions__publisher_id__in=publisher_ids,
        )
        .exclude(email="")
        .values_list("email", flat=True)
    )
    journalist_emails = (
        User.objects.filter(
            role=User.Role.READER,
            journalist_subscriptions__journalist_id__in=journalist_ids,
        )
        .exclude(email="")
        .values_list("email", flat=True)
    )
    return sorted(set(publisher_emails).union(journalist_emails))


def publish_newsletter(newsletter):
    """Publish a newsletter and email its subscribed readers once."""
    if newsletter.is_published:
        return 0
    articles = newsletter.articles.filter(approved=True)
    if not articles.exists():
        raise ValidationError("Add at least one approved article before publishing.")
    newsletter.is_published = True
    newsletter.published_at = timezone.now()
    newsletter.save(update_fields=["is_published", "published_at"])
    recipients = newsletter_subscriber_emails(newsletter)
    if not recipients:
        return 0
    article_lines = "\n".join(
        f"- {article.title}\n  {article.content[:240]}" for article in articles
    )
    return notify_readers(
        subject=f"Red Devils Newsroom: {newsletter.title}",
        message=f"{newsletter.description}\n\n{article_lines}",
        recipients=recipients,
    )
