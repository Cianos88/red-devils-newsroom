from django.apps import AppConfig


class NewsConfig(AppConfig):
    """Register application defaults and newsroom signals."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "news"

    def ready(self):
        """Load signal handlers after Django has registered the app models."""
        import news.signals  # noqa: F401 - register signal handlers
