import re

from django.contrib.auth import get_user_model
from django.contrib.staticfiles import finders
from django.core import mail
from django.db import IntegrityError
from django.test import TestCase
from django.urls import reverse

User = get_user_model()

SIGNUP = {
    'email': 'heroe@example.com',
    'username': 'heroe',
    'password1': 'Clave-segura-8472',
    'password2': 'Clave-segura-8472',
}


class UserModelTests(TestCase):
    def test_usa_modelo_propio(self):
        self.assertEqual(User._meta.label, 'accounts.User')

    def test_email_unico(self):
        User.objects.create_user('a', 'dup@example.com', 'x')
        with self.assertRaises(IntegrityError):
            User.objects.create_user('b', 'dup@example.com', 'x')


class AuthPagesTests(TestCase):
    def test_pantallas_usan_layout_del_sitio(self):
        for name in ('account_login', 'account_signup', 'account_reset_password'):
            with self.subTest(name=name):
                response = self.client.get(reverse(name))
                self.assertEqual(response.status_code, 200)
                self.assertTemplateUsed(response, 'allauth/layouts/base.html')
                self.assertTemplateUsed(response, 'main/base.html')
                self.assertContains(response, 'auth-card')

    def test_estaticos_de_login_existen(self):
        html = self.client.get(reverse('account_login')).content.decode()
        for path in re.findall(r'/static/([^"]+)"', html):
            self.assertIsNotNone(finders.find(path), path)


class SignupFlowTests(TestCase):
    def test_registro_exige_confirmar_email(self):
        response = self.client.post(reverse('account_signup'), SIGNUP)
        self.assertEqual(response.status_code, 302)
        user = User.objects.get(email=SIGNUP['email'])
        self.assertEqual(len(mail.outbox), 1)
        # Sin verificar, no queda con sesión iniciada.
        self.assertNotIn('_auth_user_id', self.client.session)
        # Confirmar desde el enlace del correo permite entrar.
        link = re.search(r'https?://\S+/confirm-email/\S+/', mail.outbox[0].body).group(0)
        path = '/' + link.split('/', 3)[3]
        self.client.post(path)
        self.assertTrue(user.emailaddress_set.get().verified)

    def test_login_con_email_tras_verificar(self):
        user = User.objects.create_user('heroe', SIGNUP['email'], SIGNUP['password1'])
        user.emailaddress_set.create(email=SIGNUP['email'], verified=True, primary=True)
        response = self.client.post(
            reverse('account_login'),
            {'login': SIGNUP['email'], 'password': SIGNUP['password1']},
        )
        self.assertRedirects(response, reverse('game:campaign_list'))
        self.assertEqual(int(self.client.session['_auth_user_id']), user.pk)

    def test_cabecera_cambia_segun_sesion(self):
        self.assertContains(self.client.get(reverse('main:landing')), 'Iniciar sesión')
        user = User.objects.create_user('heroe', 'h@example.com', 'x')
        self.client.force_login(user)
        landing = self.client.get(reverse('main:landing'))
        self.assertContains(landing, 'Salir')
        self.assertContains(landing, 'heroe')
