from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Article, ApprovedArticleLog, Newsletter, Publisher, User
from .permissions import IsEditor, IsJournalistOrEditor, IsReader
from .serializers import (
    ArticleSerializer,
    ApprovedArticleLogSerializer,
    NewsletterSerializer,
    PublisherSerializer,
    ReaderSubscriptionsSerializer,
    UserSerializer,
)
from .services import approve_article, publish_newsletter


class ArticleViewSet(viewsets.ModelViewSet):
    """List approved articles and apply role checks to article changes."""

    serializer_class = ArticleSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        """Select visible articles, with draft checks applied to detail actions."""
        user = self.request.user
        if self.action in {"list", "subscribed"}:
            return Article.objects.filter(approved=True).select_related(
                "author", "publisher", "submitted_by"
            )
        if user.role == User.Role.EDITOR:
            return Article.objects.select_related("author", "publisher", "submitted_by")
        if user.role == User.Role.JOURNALIST:
            return Article.objects.select_related("author", "publisher", "submitted_by")
        return Article.objects.filter(approved=True).select_related(
            "author", "publisher", "submitted_by"
        )

    def create(self, request, *args, **kwargs):
        """Allow article submissions only from journalist accounts."""
        if request.user.role != User.Role.JOURNALIST:
            raise PermissionDenied("Only journalists can submit articles.")
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer):
        """Record the submitting journalist and verify publication membership."""
        user = self.request.user
        publisher = serializer.validated_data.get("publisher")
        if publisher:
            membership_exists = publisher.memberships.filter(
                user=user,
                user__role=User.Role.JOURNALIST,
            ).exists()
            if not membership_exists:
                raise PermissionDenied("You must be affiliated with this publication.")
            serializer.save(submitted_by=user, author=None)
        else:
            serializer.save(submitted_by=user, author=user)

    def update(self, request, *args, **kwargs):
        """Check article ownership before replacing the story fields."""
        article = self.get_object()
        if not self._can_manage(article, request.user):
            raise PermissionDenied("You cannot edit this article.")
        return super().update(request, *args, **kwargs)

    def partial_update(self, request, *args, **kwargs):
        """Check article ownership before updating selected story fields."""
        article = self.get_object()
        if not self._can_manage(article, request.user):
            raise PermissionDenied("You cannot edit this article.")
        return super().partial_update(request, *args, **kwargs)

    def perform_update(self, serializer):
        """Return changed articles to the editorial review queue."""
        serializer.save(approved=False, approved_by=None, approved_at=None, rejected_at=None)

    def retrieve(self, request, *args, **kwargs):
        """Return a visible article and reject access to another writer's draft."""
        article = self.get_object()
        if (
            not article.approved
            and request.user.role == User.Role.JOURNALIST
            and article.submitted_by_id != request.user.pk
        ):
            raise PermissionDenied("You cannot view another journalist's draft.")
        serializer = self.get_serializer(article)
        return Response(serializer.data)

    def destroy(self, request, *args, **kwargs):
        """Check article ownership before deleting a submission."""
        article = self.get_object()
        if not self._can_manage(article, request.user):
            raise PermissionDenied("You cannot delete this article.")
        return super().destroy(request, *args, **kwargs)

    @staticmethod
    def _can_manage(article, user):
        """Return whether the editor or submitting journalist may manage it."""
        return user.role == User.Role.EDITOR or (
            user.role == User.Role.JOURNALIST and article.submitted_by_id == user.pk
        )

    @action(detail=False, methods=["get"], url_path="subscribed")
    def subscribed(self, request):
        """Return approved articles from a reader's followed sources."""
        if request.user.role != User.Role.READER:
            raise PermissionDenied("Only readers can request their subscribed feed.")
        publisher_ids = request.user.subscribed_publishers.values_list("pk", flat=True)
        journalist_ids = request.user.subscribed_journalists.values_list("pk", flat=True)
        articles = Article.objects.filter(approved=True).filter(
            Q(publisher_id__in=publisher_ids) | Q(author_id__in=journalist_ids)
        ).select_related("author", "publisher", "submitted_by").distinct()
        return Response(self.get_serializer(articles, many=True).data)

    @action(detail=True, methods=["post"], url_path="approve", permission_classes=[IsEditor])
    def approve(self, request, pk=None):
        """Approve an article and trigger subscriber email and API logging."""
        article = get_object_or_404(Article, pk=pk)
        try:
            result = approve_article(article, request.user, request)
        except DjangoValidationError as exc:
            raise ValidationError(exc.messages) from exc
        return Response({"approved": article.approved, **result}, status=status.HTTP_200_OK)


class PublisherViewSet(viewsets.ReadOnlyModelViewSet):
    """Provide authenticated access to publication details."""

    queryset = Publisher.objects.prefetch_related("memberships__user")
    serializer_class = PublisherSerializer
    permission_classes = [IsAuthenticated]


class NewsletterViewSet(viewsets.ModelViewSet):
    """List published newsletters and allow staff to curate them."""

    serializer_class = NewsletterSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        """Limit newsletter drafts to their author and editors."""
        user = self.request.user
        queryset = Newsletter.objects.prefetch_related("articles", "author")
        if self.action == "list":
            return queryset.filter(is_published=True)
        if user.role == User.Role.EDITOR:
            return queryset
        if user.role == User.Role.JOURNALIST:
            return queryset.filter(Q(is_published=True) | Q(author=user))
        return queryset.filter(is_published=True)

    def create(self, request, *args, **kwargs):
        """Allow newsletter creation by journalists and editors."""
        if request.user.role not in {User.Role.JOURNALIST, User.Role.EDITOR}:
            raise PermissionDenied("Only journalists and editors can create newsletters.")
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer):
        """Set the signed-in curator as the newsletter author."""
        serializer.save(author=self.request.user)

    def perform_update(self, serializer):
        """Return an edited newsletter to draft status before saving it."""
        serializer.save(is_published=False, published_at=None)

    def update(self, request, *args, **kwargs):
        """Check newsletter ownership before replacing its details."""
        newsletter = self.get_object()
        if not self._can_manage(newsletter, request.user):
            raise PermissionDenied("You cannot edit this newsletter.")
        return super().update(request, *args, **kwargs)

    def partial_update(self, request, *args, **kwargs):
        """Check newsletter ownership before editing selected fields."""
        newsletter = self.get_object()
        if not self._can_manage(newsletter, request.user):
            raise PermissionDenied("You cannot edit this newsletter.")
        return super().partial_update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        """Check newsletter ownership before deleting it."""
        newsletter = self.get_object()
        if not self._can_manage(newsletter, request.user):
            raise PermissionDenied("You cannot delete this newsletter.")
        return super().destroy(request, *args, **kwargs)

    @staticmethod
    def _can_manage(newsletter, user):
        """Return whether the curator or an editor may manage the newsletter."""
        return user.role == User.Role.EDITOR or (
            user.role == User.Role.JOURNALIST and newsletter.author_id == user.pk
        )

    @action(detail=True, methods=["post"], permission_classes=[IsJournalistOrEditor])
    def publish(self, request, pk=None):
        """Publish the newsletter and email the readers who follow its sources."""
        newsletter = self.get_object()
        if not self._can_manage(newsletter, request.user):
            raise PermissionDenied("You cannot publish this newsletter.")
        try:
            sent_count = publish_newsletter(newsletter)
        except DjangoValidationError as exc:
            raise ValidationError(exc.messages) from exc
        return Response(
            {"published": newsletter.is_published, "email_count": sent_count},
            status=status.HTTP_200_OK,
        )


class CurrentUserView(APIView):
    """Return the signed-in user's safe profile details."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        """Return the signed-in account's safe profile fields."""
        serializer = UserSerializer(request.user)
        return Response(serializer.data)


class ReaderSubscriptionsView(APIView):
    """Read and replace the authenticated reader's followed sources."""

    permission_classes = [IsReader]

    def get(self, request):
        """Return the IDs of publications and journalists followed by the reader."""
        return Response(
            {
                "publishers": list(
                    request.user.subscribed_publishers.values_list("pk", flat=True)
                ),
                "journalists": list(
                    request.user.subscribed_journalists.values_list("pk", flat=True)
                ),
            }
        )

    def put(self, request):
        """Replace the reader's followed sources after validating each ID."""
        serializer = ReaderSubscriptionsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        request.user.subscribed_publishers.set(
            serializer.validated_data.get("publishers", [])
        )
        request.user.subscribed_journalists.set(
            serializer.validated_data.get("journalists", [])
        )
        return self.get(request)


class ApprovedArticleLogView(APIView):
    """Record approved articles posted by the editor approval workflow."""

    permission_classes = [IsEditor]

    def get(self, request):
        """List approval records for editor accounts."""
        logs = ApprovedArticleLog.objects.select_related("article", "approved_by")
        return Response(ApprovedArticleLogSerializer(logs, many=True).data)

    def post(self, request):
        """Create an approval record for the editor who approved the article."""
        article_id = request.data.get("article")
        article = get_object_or_404(Article, pk=article_id)
        if not article.approved or article.approved_by_id != request.user.pk:
            raise ValidationError("The article must be approved by this editor before logging.")
        log, created = ApprovedArticleLog.objects.get_or_create(
            article=article,
            defaults={"approved_by": request.user},
        )
        serializer = ApprovedArticleLogSerializer(log)
        response_status = status.HTTP_201_CREATED if created else status.HTTP_200_OK
        return Response(serializer.data, status=response_status)
