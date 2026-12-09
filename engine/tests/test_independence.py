"""El motor es Python puro: sin Django, sin red y sin importaciones que lo oculten (M14)."""
import ast
import pathlib
import unittest

ENGINE_DIR = pathlib.Path(__file__).resolve().parent.parent

# Raíces de módulo que el motor no puede importar: frameworks, clientes de IA y red.
FORBIDDEN_ROOTS = frozenset({
    'django', 'requests', 'httpx', 'ollama', 'pydantic',
    'urllib', 'http', 'socket', 'ssl', 'asyncio', 'subprocess', 'importlib',
})
FORBIDDEN_CALLS = frozenset({'__import__', 'exec', 'eval'})


def forbidden_uses(source: str) -> list[str]:
    """Importaciones o llamadas prohibidas en un archivo, con su línea."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            modules = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            modules = [node.module or ''] if node.level == 0 else []  # «from .x» es del propio motor
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in FORBIDDEN_CALLS:
            found.append(f'{node.func.id}() en la línea {node.lineno}')
            continue
        else:
            continue
        found += [f'{m} en la línea {node.lineno}' for m in modules if m.split('.')[0] in FORBIDDEN_ROOTS]
    return found


class EngineIndependenceTests(unittest.TestCase):
    def test_el_motor_no_importa_django_red_ni_clientes_externos(self):
        files = sorted(ENGINE_DIR.glob('*.py'))
        self.assertTrue(files)
        for path in files:
            with self.subTest(file=path.name):
                self.assertEqual(forbidden_uses(path.read_text(encoding='utf8')), [])

    def test_el_detector_reconoce_cada_forma_de_importar(self):
        for source in ('import urllib.request', 'from socket import socket', 'import django',
                       'from http import client', 'x = __import__("socket")', 'import importlib',
                       'def f():\n    import requests'):
            with self.subTest(source=source):
                self.assertTrue(forbidden_uses(source))
        for source in ('from .dice import DiceSpec', 'import dataclasses', 'from collections import abc'):
            with self.subTest(source=source):
                self.assertEqual(forbidden_uses(source), [])
