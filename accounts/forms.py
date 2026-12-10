from django import forms
from django.conf import settings
from django.utils.translation import gettext_lazy as _

from .avatars import MAX_UPLOAD_BYTES, AvatarError, process_avatar
from .models import User

AVATAR_ERRORS = {
    'too_big': _('La imagen es demasiado grande. Máximo: %(mb)s MB.'),
    'too_many_pixels': _('La imagen tiene demasiada resolución. Redúcela o súbela en JPG.'),
    'format': _('Usa una imagen JPG, PNG, WebP o GIF.'),
    'invalid': _('No se ha podido leer la imagen. Prueba con otra.'),
}


class ProfileSettingsForm(forms.ModelForm):
    avatar = forms.ImageField(label=_('Foto'), required=False,
                              widget=forms.FileInput(attrs={'accept': 'image/jpeg,image/png,image/webp,image/gif'}))
    remove_avatar = forms.BooleanField(label=_('Quitar la foto'), required=False)
    language = forms.ChoiceField(label=_('Idioma'), choices=settings.LANGUAGES, widget=forms.RadioSelect)

    class Meta:
        model = User
        fields = ['language']

    def clean_avatar(self):
        upload = self.cleaned_data.get('avatar')
        if not upload:
            return None
        try:
            return process_avatar(upload)
        except AvatarError as error:
            raise forms.ValidationError(
                AVATAR_ERRORS[error.code], code=error.code,
                params={'mb': MAX_UPLOAD_BYTES // (1024 * 1024)}) from error

    def save(self, commit=True):
        user = super().save(commit=False)
        old = user.avatar.name if user.avatar else ''
        new = self.cleaned_data.get('avatar')
        if new:
            user.avatar.save(new.name, new, save=False)
        elif self.cleaned_data.get('remove_avatar'):
            user.avatar = ''
        user.save()
        # La foto anterior se borra del disco cuando ya no la usa nadie.
        if old and old != user.avatar.name:
            user.avatar.storage.delete(old)
        return user
