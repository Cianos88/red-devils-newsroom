from django.conf import settings
from django.db import transaction
from django.utils.crypto import constant_time_compare
from django.utils.text import slugify
from django import forms
from django.contrib.auth.forms import UserCreationForm

from .models import (
    Article,
    Newsletter,
    Publisher,
    User,
)


class RegistrationForm(UserCreationForm):
    """Choose a newsroom role without granting Django admin access."""

    email = forms.EmailField(max_length=254)
    role = forms.ChoiceField(choices=User.Role.choices, initial=User.Role.READER)
    editor_code = forms.CharField(
        required=False, widget=forms.PasswordInput, label="Editor invitation code",
        help_text="Only required for editors.",
    )

    class Meta:
        """Limit public registration to account and newsroom fields."""

        model = User
        fields = ["username", "email", "role"]

    def __init__(self, *args, **kwargs):
        """Hide the editor invitation field in the open local demo."""
        super().__init__(*args, **kwargs)
        if settings.DEBUG and not settings.EDITOR_SIGNUP_CODE:
            self.fields.pop("editor_code")

    def clean(self):
        """Check editor invitations when the site is outside demo mode."""
        data = super().clean()
        if data.get("role") == User.Role.EDITOR and "editor_code" in self.fields:
            code = settings.EDITOR_SIGNUP_CODE
            if not code or not constant_time_compare(data.get("editor_code", ""), code):
                self.add_error("editor_code", "Ask the newsroom for a valid editor code.")
        return data


class PublicationForm(forms.ModelForm):
    """Create a publication and select its journalists."""

    journalists = forms.ModelMultipleChoiceField(
        queryset=User.objects.filter(role=User.Role.JOURNALIST, is_active=True),
        required=False,
        widget=forms.CheckboxSelectMultiple,
        help_text="Selected journalists can submit stories for this publication.",
    )

    class Meta:
        """Collect the public details of the publication."""

        model = Publisher
        fields = ["name", "description"]
        widgets = {"description": forms.Textarea(attrs={"rows": 4})}

    def clean_name(self):
        """Check that the name produces a distinct, usable web address."""
        name = self.cleaned_data["name"]
        slug = slugify(name)
        if not slug or len(slug) > 140:
            raise forms.ValidationError("Choose a shorter name with letters or numbers.")
        if Publisher.objects.filter(slug=slug).exists():
            raise forms.ValidationError("A publication already uses this web address.")
        self.instance.slug = slug
        return name

    @transaction.atomic
    def create_publication(self, editor):
        """Add the creating editor and selected writers in one transaction."""
        publication = self.save()
        publication.members.add(editor, *self.cleaned_data["journalists"])
        return publication


class ArticleSubmissionForm(forms.ModelForm):
    """Let journalists submit independent or publisher articles."""

    publisher = forms.ModelChoiceField(
        queryset=Publisher.objects.none(),
        required=False,
        empty_label="Independent article",
    )

    class Meta:
        """Select the fields journalists can include in a submission."""

        model = Article
        fields = ["title", "content", "publisher"]
        widgets = {"content": forms.Textarea(attrs={"rows": 12})}

    def __init__(self, *args, user=None, **kwargs):
        """Limit publisher choices to the submitting journalist's memberships."""
        super().__init__(*args, **kwargs)
        self.user = user
        if user and user.role == User.Role.JOURNALIST:
            self.fields["publisher"].queryset = Publisher.objects.filter(
                memberships__user=user
            ).distinct()

    def save(self, commit=True):
        """Set the submitting journalist and article source before saving."""
        article = super().save(commit=False)
        article.submitted_by = self.user
        if article.publisher_id:
            article.author = None
        else:
            article.author = self.user
        if commit:
            article.save()
        return article


class ArticleEditForm(forms.ModelForm):
    """Edit an article's text while keeping its source unchanged."""

    class Meta:
        """Keep article edits limited to the story text."""

        model = Article
        fields = ["title", "content"]
        widgets = {"content": forms.Textarea(attrs={"rows": 12})}


class NewsletterForm(forms.ModelForm):
    """Create a newsletter from approved articles the user can manage."""

    articles = forms.ModelMultipleChoiceField(
        queryset=Article.objects.none(),
        widget=forms.CheckboxSelectMultiple,
        required=True,
    )

    class Meta:
        """Select newsletter fields available to its editor or journalist."""

        model = Newsletter
        fields = ["title", "description", "articles"]
        widgets = {"description": forms.Textarea(attrs={"rows": 4})}

    def __init__(self, *args, user=None, **kwargs):
        """Limit story choices to approved articles the user can curate."""
        super().__init__(*args, **kwargs)
        self.user = user
        articles = Article.objects.filter(approved=True)
        if user and user.role == User.Role.JOURNALIST:
            articles = articles.filter(author=user) | articles.filter(
                publisher__memberships__user=user
            )
        self.fields["articles"].queryset = articles.distinct()

    def save(self, commit=True):
        """Save the newsletter and its selected articles."""
        newsletter = super().save(commit=False)
        if newsletter.pk is None:
            newsletter.author = self.user
        if commit:
            newsletter.save()
            self.save_m2m()
        return newsletter


class SubscriptionForm(forms.Form):
    """Let a reader follow publications and journalists."""

    publishers = forms.ModelMultipleChoiceField(
        queryset=Publisher.objects.all(),
        widget=forms.CheckboxSelectMultiple,
        required=False,
    )
    journalists = forms.ModelMultipleChoiceField(
        queryset=User.objects.filter(role=User.Role.JOURNALIST, is_active=True),
        widget=forms.CheckboxSelectMultiple,
        required=False,
    )

    def save(self, reader):
        """Replace the reader's publication and journalist subscriptions."""
        reader.subscribed_publishers.set(self.cleaned_data["publishers"])
        reader.subscribed_journalists.set(self.cleaned_data["journalists"])
