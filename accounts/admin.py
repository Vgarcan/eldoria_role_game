from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User


@admin.register(User)
class EldoriaUserAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (('Preferencias', {'fields': ('language', 'avatar')}),)
    list_display = UserAdmin.list_display + ('language',)
    list_filter = UserAdmin.list_filter + ('language',)
