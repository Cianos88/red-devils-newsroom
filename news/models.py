from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q


class User(AbstractUser):
    """Store the account role and reader subscriptions."""

    class Role(models.TextChoices):
        """Roles available to accounts in the application."""

        READER = "reader", "Reader"
        JOURNALIST = "journalist", "Journalist"
        EDITOR = "editor", "Editor"

    role = models.CharField(max_length=12, choices=Role.choices, default=Role.READER)
    subscribed_publishers = models.ManyToManyField(
        "Publisher",
        through="PublisherSubscription",
        related_name="subscribers",
        blank=True,
    )
    subscribed_journalists = models.ManyToManyField(
        "self",
        through="JournalistSubscription",
        through_fields=("reader", "journalist"),
        symmetrical=False,
        related_name="followers",
        blank=True,
    )


class Publisher(models.Model):
    """Represent a curated publication."""

    name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(max_length=140, unique=True)
    description = models.TextField(blank=True)
    members = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        through="PublisherMembership",
        related_name="publishers",
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        """Set a predictable publisher listing order."""

        ordering = ["name"]

    def __str__(self):
        """Return the publisher's display name."""
        return self.name


class PublisherMembership(models.Model):
    """Link an editor or journalist to a publication."""

    publisher = models.ForeignKey(
        Publisher,
        on_delete=models.CASCADE,
        related_name="memberships",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="publisher_memberships",
    )
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        """Prevent duplicate memberships in the same publication."""

        ordering = ["publisher__name", "user__username"]
        constraints = [
            models.UniqueConstraint(
                fields=["publisher", "user"],
                name="unique_publisher_member",
            )
        ]

    def clean(self):
        """Limit publisher memberships to newsroom staff."""
        if self.user_id and self.user.role not in {
            User.Role.JOURNALIST,
            User.Role.EDITOR,
        }:
            raise ValidationError(
                "Only journalists and editors can join a publication."
            )

    def __str__(self):
        """Return the user's newsroom affiliation."""
        return f"{self.user.username} at {self.publisher.name}"


class PublisherSubscription(models.Model):
    """Record a reader following a publication."""

    reader = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="publisher_subscriptions",
    )
    publisher = models.ForeignKey(
        Publisher,
        on_delete=models.CASCADE,
        related_name="reader_subscriptions",
    )
    subscribed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        """Prevent duplicate follows of a publication."""

        constraints = [
            models.UniqueConstraint(
                fields=["reader", "publisher"],
                name="unique_reader_publisher_subscription",
            )
        ]

    def clean(self):
        """Limit publication subscriptions to reader accounts."""
        if self.reader_id and self.reader.role != User.Role.READER:
            raise ValidationError("Only readers can subscribe to publications.")


class JournalistSubscription(models.Model):
    """Record a reader following an independent journalist."""

    reader = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="journalist_subscriptions",
    )
    journalist = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="reader_subscriptions",
    )
    subscribed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        """Prevent duplicate follows and self-following."""

        constraints = [
            models.UniqueConstraint(
                fields=["reader", "journalist"],
                name="unique_reader_journalist_subscription",
            ),
            models.CheckConstraint(
                condition=~Q(reader=models.F("journalist")),
                name="reader_cannot_follow_self",
            ),
        ]

    def clean(self):
        """Require a reader to follow a journalist account."""
        if self.reader_id and self.reader.role != User.Role.READER:
            raise ValidationError("Only readers can follow journalists.")
        if self.journalist_id and self.journalist.role != User.Role.JOURNALIST:
            raise ValidationError("The followed account must be a journalist.")


class Article(models.Model):
    """Store a journalist's independent work or a publisher's article."""

    title = models.CharField(max_length=200)
    content = models.TextField()
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="independent_articles",
        limit_choices_to={"role": User.Role.JOURNALIST},
    )
    publisher = models.ForeignKey(
        Publisher,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="articles",
    )
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="article_submissions",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    approved = models.BooleanField(default=False)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="approved_articles",
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    rejected_at = models.DateTimeField(null=True, blank=True)
    editor_note = models.CharField(max_length=300, blank=True)

    class Meta:
        """Enforce a single article source and complete approval details."""

        ordering = ["-created_at"]
        permissions = [("approve_article", "Can approve articles")]
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(author__isnull=False, publisher__isnull=True)
                    | Q(author__isnull=True, publisher__isnull=False)
                ),
                name="article_has_one_source",
            ),
            models.CheckConstraint(
                condition=(
                    Q(approved=False)
                    | Q(approved_by__isnull=False, approved_at__isnull=False)
                ),
                name="approved_article_has_editor_and_date",
            ),
        ]

    def clean(self):
        """Check that the article source and submitting account are valid."""
        if self.author_id and self.author.role != User.Role.JOURNALIST:
            raise ValidationError(
                {"author": "An independent article needs a journalist author."}
            )
        if self.submitted_by_id and self.submitted_by.role not in {
            User.Role.JOURNALIST,
            User.Role.EDITOR,
        }:
            raise ValidationError(
                {"submitted_by": "Only journalists and editors can submit articles."}
            )

    @property
    def source_name(self):
        """Return the journalist or publication name shown as the source."""
        if self.publisher_id:
            return self.publisher.name
        return self.author.get_full_name() or self.author.username

    def __str__(self):
        """Return the article headline."""
        return self.title


class Newsletter(models.Model):
    """Represent a curated article collection."""

    title = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="newsletters",
    )
    articles = models.ManyToManyField(Article, related_name="newsletters", blank=True)
    is_published = models.BooleanField(default=False)
    published_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        """Show newest newsletters first."""

        ordering = ["-created_at"]

    def clean(self):
        """Limit newsletter authors to journalists and editors."""
        if self.author_id and self.author.role not in {
            User.Role.JOURNALIST,
            User.Role.EDITOR,
        }:
            raise ValidationError(
                {"author": "Only journalists and editors can create newsletters."}
            )

    def __str__(self):
        """Return the newsletter title."""
        return self.title


class ApprovedArticleLog(models.Model):
    """Record an approved article received by the REST API."""

    article = models.OneToOneField(
        Article,
        on_delete=models.CASCADE,
        related_name="api_log",
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="approval_api_logs",
    )
    logged_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        """Show the most recent approval logs first."""

        ordering = ["-logged_at"]

    def __str__(self):
        """Describe the article approval record."""
        return f"Article {self.article_id} logged by {self.approved_by.username}"
