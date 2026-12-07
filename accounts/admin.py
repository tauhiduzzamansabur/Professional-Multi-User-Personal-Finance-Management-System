from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User


@admin.register(User)
class HisabTrackUserAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (("Preferences", {"fields": ("preferred_currency", "timezone_name")}),)
    add_fieldsets = UserAdmin.add_fieldsets + (("Profile", {"fields": ("email", "first_name")}),)
    list_display = ("username", "email", "first_name", "is_staff", "is_active")