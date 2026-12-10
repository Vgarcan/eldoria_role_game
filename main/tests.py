import re

from django.contrib.staticfiles import finders
from django.test import RequestFactory, TestCase
from django.urls import reverse
from django.views.defaults import server_error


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

    def test_la_500_no_ofrece_un_selector_de_idioma_que_daria_403(self):
        """F6: se pinta sin petición, así que no hay token CSRF para el formulario de idioma."""
        response = server_error(RequestFactory().get('/'))
        self.assertEqual(response.status_code, 500)
        self.assertContains(response, 'Una tormenta ha cruzado el camino', status_code=500)
        self.assertNotContains(response, 'lang-switch', status_code=500)
        self.assertContains(self.client.get(reverse('main:landing')), 'lang-switch')  # en las demás, sí

    def test_si_el_js_no_arranca_la_pagina_vuelve_a_verse_sin_js(self):
        """F5: la marca `js` se quita si un script no carga o no arranca a tiempo, y en navegadores
        sin módulos; main.js la confirma al arrancar."""
        html = self.client.get(reverse('main:landing')).content.decode()
        self.assertIn("e.target.tagName === 'SCRIPT'", html)
        self.assertIn('setTimeout(off, 10000)', html)
        self.assertIn("<script nomodule>document.documentElement.classList.remove('js');</script>", html)
        main_js = finders.find('js/main.js')
        with open(main_js, encoding='utf-8') as source:
            self.assertIn("classList.add('js', 'js-ready')", source.read())


class IconTagTests(TestCase):
    def test_icono_decorativo_y_con_etiqueta(self):
        from main.templatetags.ui import icon
        self.assertIn('aria-hidden="true"', icon('dice'))
        self.assertIn('href="#i-dice"', icon('dice'))
        labelled = icon('heart', label='Salud')
        self.assertIn('role="img"', labelled)
        self.assertIn('aria-label="Salud"', labelled)
