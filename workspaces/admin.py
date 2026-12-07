from django.contrib import admin

from .models import Invitation, Membership, Workspace

admin.site.register(Workspace)
admin.site.register(Membership)
admin.site.register(Invitation)