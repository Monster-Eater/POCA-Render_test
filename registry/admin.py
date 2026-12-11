from django.contrib import admin
from .models import Alert, Case, CaseEntry, Officer, Profile, Record, Review

admin.site.site_header = "POCA & NOVA Administration"
admin.site.site_title = "POCA & NOVA Administration"
admin.site.index_title = "Administration overview"
admin.site.register([Alert, Case, CaseEntry, Officer, Profile, Record, Review])
