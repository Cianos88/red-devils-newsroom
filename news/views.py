"""Page views for the Red Devils Newsroom."""

from functools import wraps

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import (
    ArticleEditForm,
    ArticleSubmissionForm,
    NewsletterForm,
    PublicationForm,
    RegistrationForm,
    SubscriptionForm,
)
from .models import Article, Newsletter, Publisher, User
from .services import approve_article, publish_newsletter, reject_article


def role_required(*roles):
    """Restrict a page to signed-in users with one of the supplied roles."""

    def decorator(view_func):
        """Wrap a view with authentication and role checks."""

        @wraps(view_func)
        @login_required
        def wrapped_view(request, *args, **kwargs):
            """Check the user's role before running the wrapped page view."""
            if request.user.role not in roles:
                raise PermissionDenied(
                    "Your account does not have access to this page."
                )
            return view_func(request, *args, **kwargs)

        return wrapped_view

    return decorator


def home(request):
    """Show approved articles and recently published newsletters."""
    articles = Article.objects.filter(approved=True).select_related(
        "author", "publisher"
    )[:12]
    newsletters = Newsletter.objects.filter(is_published=True)[:4]
    return render(
        request,
        "news/home.html",
        {"articles": articles, "newsletters": newsletters},
    )


def register(request):
    """Sign in a new user and open the workspace for their role."""
    if request.user.is_authenticated:
        return redirect("home")
    form = RegistrationForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(request, f"Your {user.role} account is ready.")
        if user.role == User.Role.EDITOR:
            return redirect("publisher_list")
        if user.role == User.Role.JOURNALIST:
            return redirect("journalist_dashboard")
        return redirect("home")
    return render(request, "news/register.html", {"form": form})


def article_detail(request, pk):
    """Show an approved story or a draft to its writer or an editor."""
    article = get_object_or_404(
        Article.objects.select_related("author", "publisher", "submitted_by"),
        pk=pk,
    )
    can_view_draft = request.user.is_authenticated and (
        request.user.role == User.Role.EDITOR
        or article.submitted_by_id == request.user.pk
    )
    if not article.approved and not can_view_draft:
        raise PermissionDenied("This article has not been approved for publication.")
    return render(request, "news/article_detail.html", {"article": article})


def publisher_list(request):
    """List publications that readers can follow."""
    publishers = Publisher.objects.prefetch_related("memberships__user")
    return render(request, "news/publisher_list.html", {"publishers": publishers})


@role_required(User.Role.EDITOR)
def publisher_create(request):
    """Let editors start a publication from the website."""
    form = PublicationForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        publication = form.create_publication(request.user)
        messages.success(request, "Publication created.")
        return redirect("publisher_detail", slug=publication.slug)
    return render(request, "news/publisher_form.html", {"form": form})


def publisher_detail(request, slug):
    """Show a publication and its approved stories."""
    publisher = get_object_or_404(Publisher, slug=slug)
    articles = publisher.articles.filter(approved=True).select_related("author")
    return render(
        request,
        "news/publisher_detail.html",
        {"publisher": publisher, "articles": articles},
    )


@role_required(User.Role.READER)
def subscriptions(request):
    """Update the publications and journalists followed by a reader."""
    form = SubscriptionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save(request.user)
        messages.success(request, "Your followed sources have been updated.")
        return redirect("subscriptions")
    if request.method != "POST":
        form.fields["publishers"].initial = request.user.subscribed_publishers.all()
        form.fields["journalists"].initial = request.user.subscribed_journalists.all()
    return render(request, "news/subscriptions.html", {"form": form})


@role_required(User.Role.JOURNALIST)
def journalist_dashboard(request):
    """Show the journalist's submitted stories and newsletters."""
    articles = Article.objects.filter(submitted_by=request.user).select_related(
        "publisher", "author"
    )
    newsletters = Newsletter.objects.filter(author=request.user)
    return render(
        request,
        "news/journalist_dashboard.html",
        {"articles": articles, "newsletters": newsletters},
    )


@role_required(User.Role.JOURNALIST)
def article_create(request):
    """Accept an independent article or a story for an affiliated publisher."""
    form = ArticleSubmissionForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        article = form.save()
        messages.success(
            request, "Your article has been sent to the editor for review."
        )
        return redirect("article_detail", pk=article.pk)
    return render(
        request,
        "news/article_form.html",
        {"form": form, "heading": "Submit an article"},
    )


def _can_manage_article(article, user):
    """Return whether the user may edit or remove this article."""
    return user.is_authenticated and (
        user.role == User.Role.EDITOR
        or (user.role == User.Role.JOURNALIST and article.submitted_by_id == user.pk)
    )


@login_required
def article_edit(request, pk):
    """Edit an article and return it to the review queue if it was approved."""
    article = get_object_or_404(Article, pk=pk)
    if not _can_manage_article(article, request.user):
        raise PermissionDenied("You cannot edit this article.")
    form = ArticleEditForm(request.POST or None, instance=article)
    if request.method == "POST" and form.is_valid():
        article = form.save(commit=False)
        article.approved = False
        article.approved_by = None
        article.approved_at = None
        article.rejected_at = None
        article.editor_note = ""
        article.save()
        messages.success(request, "The article was updated and returned for review.")
        destination = (
            "journalist_dashboard"
            if request.user.role == User.Role.JOURNALIST
            else "review_queue"
        )
        return redirect(destination)
    return render(
        request,
        "news/article_form.html",
        {"form": form, "heading": "Edit article"},
    )


@login_required
@require_POST
def article_delete(request, pk):
    """Delete an article owned by a journalist or managed by an editor."""
    article = get_object_or_404(Article, pk=pk)
    if not _can_manage_article(article, request.user):
        raise PermissionDenied("You cannot delete this article.")
    article.delete()
    messages.success(request, "The article has been deleted.")
    destination = (
        "journalist_dashboard"
        if request.user.role == User.Role.JOURNALIST
        else "review_queue"
    )
    return redirect(destination)


@role_required(User.Role.EDITOR)
def review_queue(request):
    """Show unapproved article submissions to editors."""
    articles = Article.objects.filter(
        approved=False, rejected_at__isnull=True
    ).select_related("author", "publisher", "submitted_by")
    return render(request, "news/review_queue.html", {"articles": articles})


@role_required(User.Role.EDITOR)
@require_POST
def review_article(request, pk):
    """Approve or reject an article from a submitted review form."""
    article = get_object_or_404(Article, pk=pk)
    if article.approved:
        messages.info(request, "This article has already been approved.")
        return redirect("review_queue")
    decision = request.POST.get("decision")
    if decision == "approve":
        result = approve_article(article, request.user, request)
        if result["api_logged"]:
            messages.success(
                request,
                f"Article approved and logged. Emails sent: {result['email_count']}.",
            )
        else:
            messages.warning(
                request,
                "Article approved. The API could not record the approval.",
            )
    elif decision == "reject":
        reject_article(article, request.user, request.POST.get("editor_note", ""))
        messages.success(request, "The article was returned to the journalist.")
    else:
        messages.error(request, "Choose approve or reject.")
    return redirect("review_queue")


def newsletter_list(request):
    """List published newsletters."""
    newsletters = Newsletter.objects.filter(is_published=True).prefetch_related(
        "articles"
    )
    return render(request, "news/newsletter_list.html", {"newsletters": newsletters})


def newsletter_detail(request, pk):
    """Show a published newsletter or its owner's draft."""
    newsletter = get_object_or_404(
        Newsletter.objects.select_related("author"),
        pk=pk,
    )
    can_view_draft = request.user.is_authenticated and (
        request.user.role == User.Role.EDITOR or newsletter.author_id == request.user.pk
    )
    if not newsletter.is_published and not can_view_draft:
        raise PermissionDenied("This newsletter has not been published.")
    return render(
        request,
        "news/newsletter_detail.html",
        {
            "newsletter": newsletter,
            "stories": newsletter.articles.filter(approved=True).select_related(
                "author", "publisher"
            ),
        },
    )


@role_required(User.Role.JOURNALIST, User.Role.EDITOR)
def newsletter_create(request):
    """Create a newsletter using approved articles the author can access."""
    form = NewsletterForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        newsletter = form.save()
        messages.success(request, "Your newsletter draft has been created.")
        return redirect("newsletter_detail", pk=newsletter.pk)
    return render(request, "news/newsletter_form.html", {"form": form})


@role_required(User.Role.JOURNALIST, User.Role.EDITOR)
def newsletter_edit(request, pk):
    """Edit a newsletter while preserving its original author."""
    newsletter = get_object_or_404(Newsletter, pk=pk)
    if (
        request.user.role != User.Role.EDITOR
        and newsletter.author_id != request.user.pk
    ):
        raise PermissionDenied("You cannot edit this newsletter.")
    form = NewsletterForm(request.POST or None, instance=newsletter, user=request.user)
    if request.method == "POST" and form.is_valid():
        newsletter = form.save(commit=False)
        newsletter.is_published = False
        newsletter.published_at = None
        newsletter.save()
        form.save_m2m()
        messages.success(request, "The newsletter was updated and saved as a draft.")
        return redirect("newsletter_detail", pk=newsletter.pk)
    return render(
        request, "news/newsletter_form.html", {"form": form, "newsletter": newsletter}
    )


@role_required(User.Role.JOURNALIST, User.Role.EDITOR)
@require_POST
def newsletter_delete(request, pk):
    """Delete a newsletter owned by the journalist or managed by an editor."""
    newsletter = get_object_or_404(Newsletter, pk=pk)
    if (
        request.user.role != User.Role.EDITOR
        and newsletter.author_id != request.user.pk
    ):
        raise PermissionDenied("You cannot delete this newsletter.")
    newsletter.delete()
    messages.success(request, "The newsletter has been deleted.")
    destination = (
        "journalist_dashboard"
        if request.user.role == User.Role.JOURNALIST
        else "newsletter_list"
    )
    return redirect(destination)


@role_required(User.Role.JOURNALIST, User.Role.EDITOR)
@require_POST
def newsletter_publish(request, pk):
    """Publish an owned newsletter and notify readers who follow its sources."""
    newsletter = get_object_or_404(Newsletter, pk=pk)
    if (
        request.user.role != User.Role.EDITOR
        and newsletter.author_id != request.user.pk
    ):
        raise PermissionDenied("You cannot publish this newsletter.")
    try:
        sent_count = publish_newsletter(newsletter)
    except ValidationError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(
            request, f"Newsletter published. Email sent to {sent_count} reader(s)."
        )
    return redirect("newsletter_detail", pk=newsletter.pk)
