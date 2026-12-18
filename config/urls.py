from django.contrib import admin
from django.contrib.auth import views as auth
from django.urls import path
from django.views.generic import TemplateView
from registry import views, workspace, account, cms_views

urlpatterns = [
    path(
        "manifest.webmanifest",
        TemplateView.as_view(
            template_name="manifest.webmanifest",
            content_type="application/manifest+json",
        ),
        name="web_manifest",
    ),
    path("cms-search/", cms_views.cms_search, name="cms_search"),
    path("account/", account.profile, name="profile"),
    path("account/password/", account.password, name="account_password"),
    path("account/photo/", account.photo, name="account_photo"),
    path("account/theme/", account.theme, name="account_theme"),
    path("registers/<str:key>/", workspace.workspace, name="workspace"),
    path("registers/<str:key>/new/", workspace.workspace_entry, name="workspace_create"),
    path("registers/<str:key>/<int:pk>/", workspace.workspace_entry, name="workspace_edit"),
    path("registers/<str:key>/<int:pk>/remove/", workspace.workspace_remove, name="workspace_remove"),
    path("registers/<str:key>/api/", workspace.workspace_api, name="workspace_api"),
    path("registers/<str:key>/export/", workspace.workspace_export, name="workspace_export"),
    path("admin/", admin.site.urls),
    path("login/", auth.LoginView.as_view(redirect_authenticated_user=True), name="login"),
    path("logout/", auth.LogoutView.as_view(), name="logout"),
    path("healthz/", views.health, name="health"),
    path("", views.dashboard, name="dashboard"),
    path("reports/", views.admin_reports, name="reports"),
    path("records/", views.records, name="records"),
    path("records/new/", views.submit_record, name="submit_record"),
    path("records/<int:pk>/", views.record_detail, name="record_detail"),
    path("records/<int:pk>/correct/", views.submit_record, name="correct_record"),
    path("approvals/", views.queue, name="queue"),
    path("cases/", views.cases, name="cases"),
    path("cases/new/", views.create_case, name="create_case"),
    path("cases/<int:pk>/", views.case_detail, name="case_detail"),
    path("alerts/", views.alerts, name="alerts"),
]
