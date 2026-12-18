from django.contrib import admin
from .models import Alert, Case, CaseEntry, Officer, Profile, Record, Review

admin.site.site_header = "POCA-Nova Checklist Administration"
admin.site.site_title = "POCA-Nova Checklist Administration"
admin.site.index_title = "Administration overview"
admin.site.register([Alert, Case, CaseEntry, Officer, Profile, Record, Review])
