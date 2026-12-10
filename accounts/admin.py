from allauth.account.adapter import get_adapter
from django import forms
from django.contrib import admin
from django.contrib.admin.forms import AdminAuthenticationForm
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.forms import AdminUserCreationForm

from .models import User


class LimitedAdminAuthenticationForm(AdminAuthenticationForm):
    """Entrada al admin con el mismo límite de intentos fallidos que la de la web (B10): el de
    allauth, 10 por minuto desde una IP y 5 cada 5 minutos para una misma cuenta. Un acierto no
    cuenta. Se sigue entrando con usuario y contraseña, sin pasar por la verificación del email
    de allauth, para no dejar fuera al administrador si el correo del servidor no funciona."""

    def clean(self):
        username = self.cleaned_data.get('username')
        password = self.cleaned_data.get('password')
        if username is not None and password:
            # Como authenticate(), pero contando el intento (y deshaciéndolo si acierta).
            self.user_cache = get_adapter(self.request).authenticate(
                self.request, username=username, password=password)
            if self.user_cache is None:
                raise self.get_invalid_login_error()
            self.confirm_login_allowed(self.user_cache)
        return self.cleaned_data


admin.site.login_form = LimitedAdminAuthenticationForm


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
