"""
URL configuration for newsroom project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path
from rest_framework.authtoken.views import obtain_auth_token
from rest_framework.routers import DefaultRouter

from news import api_views, views


router = DefaultRouter()
router.register("articles", api_views.ArticleViewSet, basename="api-article")
router.register("publishers", api_views.PublisherViewSet, basename="api-publisher")
router.register("newsletters", api_views.NewsletterViewSet, basename="api-newsletter")

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", views.home, name="home"),
    path("register/", views.register, name="register"),
    path("login/", auth_views.LoginView.as_view(template_name="news/login.html"), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("articles/<int:pk>/", views.article_detail, name="article_detail"),
    path("articles/submit/", views.article_create, name="article_create"),
    path("articles/<int:pk>/edit/", views.article_edit, name="article_edit"),
    path("articles/<int:pk>/delete/", views.article_delete, name="article_delete"),
    path("publishers/", views.publisher_list, name="publisher_list"),
    path("publishers/<slug:slug>/", views.publisher_detail, name="publisher_detail"),
    path("subscriptions/", views.subscriptions, name="subscriptions"),
    path("journalist/", views.journalist_dashboard, name="journalist_dashboard"),
    path("editor/review/", views.review_queue, name="review_queue"),
    path("editor/review/<int:pk>/", views.review_article, name="review_article"),
    path("newsletters/", views.newsletter_list, name="newsletter_list"),
    path("newsletters/create/", views.newsletter_create, name="newsletter_create"),
    path("newsletters/<int:pk>/edit/", views.newsletter_edit, name="newsletter_edit"),
    path("newsletters/<int:pk>/delete/", views.newsletter_delete, name="newsletter_delete"),
    path("newsletters/<int:pk>/", views.newsletter_detail, name="newsletter_detail"),
    path("newsletters/<int:pk>/publish/", views.newsletter_publish, name="newsletter_publish"),
    path("api/", include(router.urls)),
    path("api/me/", api_views.CurrentUserView.as_view(), name="api_me"),
    path(
        "api/subscriptions/",
        api_views.ReaderSubscriptionsView.as_view(),
        name="api_subscriptions",
    ),
    path("api/approved/", api_views.ApprovedArticleLogView.as_view(), name="api_approved_log"),
    path("api/token/", obtain_auth_token, name="api_token"),
]
