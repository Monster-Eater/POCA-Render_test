from django.contrib import admin
from .models import Alert, Case, CaseEntry, Officer, Profile, Record, Review

admin.site.site_header = "POCA & NOVA Administration"
admin.site.site_title = "POCA & NOVA Administration"
admin.site.index_title = "Administration overview"
admin.site.register([Alert, Case, CaseEntry, Officer, Profile, Record, Review])

from .models import SheetRow, SheetAudit

@admin.register(SheetRow)
class SheetRowAdmin(admin.ModelAdmin):
    list_display=('id','sheet','circle','revision','deleted','updated_at')
    list_filter=('sheet','circle','deleted')
    readonly_fields=('sheet','circle','values','revision','deleted','created_by','updated_at')
    def has_add_permission(self, request): return False
    def has_change_permission(self, request, obj=None): return False
    def has_delete_permission(self, request, obj=None): return False

@admin.register(SheetAudit)
class SheetAuditAdmin(admin.ModelAdmin):
    list_display=('row','actor','action','revision','created')
    list_filter=('action','created')
    readonly_fields=('row','actor','action','revision','created')
    def has_add_permission(self, request): return False
    def has_change_permission(self, request, obj=None): return False
    def has_delete_permission(self, request, obj=None): return False
