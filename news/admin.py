from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .access import sync_user_role_group
from .models import (
    ApprovedArticleLog,
    Article,
    JournalistSubscription,
    Newsletter,
    Publisher,
    PublisherMembership,
    PublisherSubscription,
    User,
)


class PublisherMembershipInline(admin.TabularInline):
    """Manage newsroom membership from a publication's admin page."""

    model = PublisherMembership
    extra = 1


@admin.register(User)
class NewsUserAdmin(UserAdmin):
    """Show account roles in the Django user administration screens."""

    def save_related(self, request, form, formsets, change):
        """Keep the role group after the admin saves its group selection."""
        super().save_related(request, form, formsets, change)
        sync_user_role_group(User, form.instance)

    list_display = ["username", "email", "role", "is_staff", "is_active"]
    list_filter = ["role", "is_staff", "is_active"]
    fieldsets = UserAdmin.fieldsets + (("Newsroom role", {"fields": ("role",)}),)
    add_fieldsets = UserAdmin.add_fieldsets + (
        ("Newsroom role", {"fields": ("role",)}),
    )


@admin.register(Publisher)
class PublisherAdmin(admin.ModelAdmin):
    """Provide search, slug generation and membership editing for publishers."""

    list_display = ["name", "slug", "created_at"]
    search_fields = ["name"]
    prepopulated_fields = {"slug": ["name"]}
    inlines = [PublisherMembershipInline]


@admin.register(Article)
class ArticleAdmin(admin.ModelAdmin):
    """Provide article review fields and useful filters for administrators."""

    list_display = ["title", "source_name", "submitted_by", "approved", "created_at"]
    list_filter = ["approved", "publisher"]
    search_fields = ["title", "content", "submitted_by__username"]
    readonly_fields = ["created_at", "updated_at", "approved_at"]


@admin.register(Newsletter)
class NewsletterAdmin(admin.ModelAdmin):
    """Provide newsletter search and article selection in the admin."""

    list_display = ["title", "author", "is_published", "created_at"]
    list_filter = ["is_published"]
    search_fields = ["title", "description"]
    filter_horizontal = ["articles"]


admin.site.register(PublisherMembership)
admin.site.register(PublisherSubscription)
admin.site.register(JournalistSubscription)
admin.site.register(ApprovedArticleLog)
