from django import forms
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.forms import AdminUserCreationForm

from .models import User


class EldoriaUserCreationForm(AdminUserCreationForm):
    """Alta desde el admin: el email es obligatorio porque es único y sirve para entrar."""

    email = forms.EmailField(label='Correo electrónico', required=True)

    class Meta(AdminUserCreationForm.Meta):
        model = User
        fields = ('username', 'email')


@admin.register(User)
class EldoriaUserAdmin(UserAdmin):
    add_form = EldoriaUserCreationForm
    add_fieldsets = (
        (None, {'classes': ('wide',),
                'fields': ('username', 'email', 'usable_password', 'password1', 'password2')}),
    )
    fieldsets = UserAdmin.fieldsets + (('Preferencias', {'fields': ('language', 'avatar')}),)
    list_display = UserAdmin.list_display + ('language',)
    list_filter = UserAdmin.list_filter + ('language',)
