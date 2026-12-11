from django.contrib.admin import AdminSite
from django.contrib.admin.apps import AdminConfig


class POCAAdminSite(AdminSite):
    def has_permission(self, request):
        return super().has_permission(request) and request.user.is_superuser


class POCAAdminConfig(AdminConfig):
    default_site = "registry.admin_site.POCAAdminSite"
