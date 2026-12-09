import re

from django.contrib.staticfiles import finders
from django.test import TestCase
from django.urls import reverse


class LandingTests(TestCase):
    def test_landing_responde_y_usa_plantillas(self):
        response = self.client.get(reverse('main:landing'))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'main/base.html')
        self.assertTemplateUsed(response, 'main/landing.html')
        self.assertTemplateUsed(response, 'main/partials/_header.html')
        self.assertContains(response, 'Crónicas de Eldoria')

    def test_todos_los_estaticos_referenciados_existen(self):
        html = self.client.get(reverse('main:landing')).content.decode()
        paths = re.findall(r'/static/([^"]+)"', html)
        self.assertTrue(paths)
        for path in paths:
            self.assertIsNotNone(finders.find(path), f'No existe el estático: {path}')


class ErrorPagesTests(TestCase):
    def test_404_usa_la_plantilla_del_sitio(self):
        response = self.client.get('/no-existe/')
        self.assertEqual(response.status_code, 404)
        self.assertTemplateUsed(response, '404.html')
        self.assertContains(response, 'Este sendero no lleva a ninguna parte', status_code=404)


class IconTagTests(TestCase):
    def test_icono_decorativo_y_con_etiqueta(self):
        from main.templatetags.ui import icon
        self.assertIn('aria-hidden="true"', icon('dice'))
        self.assertIn('href="#i-dice"', icon('dice'))
        labelled = icon('heart', label='Salud')
        self.assertIn('role="img"', labelled)
        self.assertIn('aria-label="Salud"', labelled)
