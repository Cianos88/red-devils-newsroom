from django.db.models import Q
from rest_framework import serializers

from .models import (
    Article,
    ApprovedArticleLog,
    Newsletter,
    Publisher,
    User,
)


class UserSerializer(serializers.ModelSerializer):
    """Expose safe profile details for authenticated API clients."""

    class Meta:
        """Define the public user profile fields."""

        model = User
        fields = ["id", "username", "email", "first_name", "last_name", "role"]
        read_only_fields = fields


class PublisherSerializer(serializers.ModelSerializer):
    """Represent a publication and its editorial members."""

    editors = serializers.SerializerMethodField()
    journalists = serializers.SerializerMethodField()

    class Meta:
        """Define publication fields and newsroom member summaries."""

        model = Publisher
        fields = ["id", "name", "slug", "description", "editors", "journalists"]

    def get_editors(self, publisher):
        """Serialize the editors affiliated with a publication."""
        users = User.objects.filter(
            publisher_memberships__publisher=publisher,
            role=User.Role.EDITOR,
        )
        return UserSerializer(users, many=True).data

    def get_journalists(self, publisher):
        """Serialize the journalists affiliated with a publication."""
        users = User.objects.filter(
            publisher_memberships__publisher=publisher,
            role=User.Role.JOURNALIST,
        )
        return UserSerializer(users, many=True).data


class ArticleSerializer(serializers.ModelSerializer):
    """Represent an article without exposing approval fields to writers."""

    author = serializers.StringRelatedField(read_only=True)
    submitted_by = serializers.StringRelatedField(read_only=True)
    publisher = serializers.PrimaryKeyRelatedField(
        queryset=Publisher.objects.all(),
        required=False,
        allow_null=True,
    )

    class Meta:
        """Define fields clients can use to read or submit articles."""

        model = Article
        fields = [
            "id",
            "title",
            "content",
            "author",
            "publisher",
            "submitted_by",
            "created_at",
            "approved",
            "approved_at",
        ]
        read_only_fields = [
            "id",
            "author",
            "submitted_by",
            "created_at",
            "approved",
            "approved_at",
        ]

    def validate_publisher(self, publisher):
        """Keep a journalist's submitted story within their publication memberships."""
        request = self.context.get("request")
        if (
            publisher
            and request
            and request.user.role == User.Role.JOURNALIST
            and not publisher.memberships.filter(user=request.user).exists()
        ):
            raise serializers.ValidationError(
                "You must be affiliated with this publication."
            )
        return publisher

    def validate(self, attrs):
        """Prevent updates from changing an article's author or publication source."""
        if self.instance and "publisher" in attrs:
            if attrs["publisher"] != self.instance.publisher:
                raise serializers.ValidationError(
                    {"publisher": "The article source cannot be changed."}
                )
        return attrs


class NewsletterSerializer(serializers.ModelSerializer):
    """Represent a newsletter and its selected approved articles."""

    author = serializers.StringRelatedField(read_only=True)
    articles = serializers.PrimaryKeyRelatedField(
        queryset=Article.objects.filter(approved=True),
        many=True,
    )

    class Meta:
        """Define newsletter data exposed through the API."""

        model = Newsletter
        fields = [
            "id",
            "title",
            "description",
            "author",
            "articles",
            "created_at",
            "is_published",
            "published_at",
        ]
        read_only_fields = ["id", "author", "created_at", "is_published", "published_at"]

    def __init__(self, *args, **kwargs):
        """Limit journalist newsletter choices to their own approved stories."""
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        if request and request.user.role == User.Role.JOURNALIST:
            self.fields["articles"].queryset = Article.objects.filter(approved=True).filter(
                Q(author=request.user)
                | Q(publisher__memberships__user=request.user)
            ).distinct()


class ApprovedArticleLogSerializer(serializers.ModelSerializer):
    """Represent an approval log created by the internal API call."""

    approved_by = serializers.StringRelatedField(read_only=True)

    class Meta:
        """Keep API-created approval log details read-only."""

        model = ApprovedArticleLog
        fields = ["id", "article", "approved_by", "logged_at"]
        read_only_fields = fields


class ReaderSubscriptionsSerializer(serializers.Serializer):
    """Validate the publisher and journalist IDs a reader wants to follow."""

    publishers = serializers.PrimaryKeyRelatedField(
        queryset=Publisher.objects.all(),
        many=True,
        required=False,
    )
    journalists = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(role=User.Role.JOURNALIST, is_active=True),
        many=True,
        required=False,
    )
