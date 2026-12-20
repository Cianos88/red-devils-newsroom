from django import forms
from django.contrib.auth.forms import UserCreationForm

from .models import (
    Article,
    JournalistSubscription,
    Newsletter,
    Publisher,
    PublisherSubscription,
    User,
)


class ReaderRegistrationForm(UserCreationForm):
    """Create a reader account without exposing staff roles publicly."""

    email = forms.EmailField()

    class Meta:
        """Select public registration fields for new readers."""

        model = User
        fields = ["username", "email"]

    def save(self, commit=True):
        """Save the account with the reader role."""
        user = super().save(commit=False)
        user.email = self.cleaned_data["email"]
        user.role = User.Role.READER
        if commit:
            user.save()
        return user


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
            articles = articles.filter(
                author=user
            ) | articles.filter(publisher__memberships__user=user)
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
