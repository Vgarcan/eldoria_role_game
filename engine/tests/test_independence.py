"""El motor es Python puro: sin Django, sin red, sin archivos ni base de datos, y sin importaciones
que lo oculten (M14, E6)."""
import ast
import pathlib
import unittest

ENGINE_DIR = pathlib.Path(__file__).resolve().parent.parent

# Lo único que el motor puede importar, además de sí mismo: biblioteca estándar de cálculo puro.
# Una lista de lo permitido, no de lo prohibido: así nada nuevo (os, pathlib, sqlite3, pickle,
# una biblioteca de terceros…) entra sin que alguien lo decida aquí (E6).
ALLOWED_ROOTS = frozenset({
    '__future__', 'abc', 'bisect', 'collections', 'dataclasses', 'decimal', 'enum', 'fractions',
    'functools', 'heapq', 'itertools', 'math', 'operator', 'random', 're', 'statistics', 'string',
    'types', 'typing',
})
# Funciones integradas que hacen E/S o ejecutan código.
FORBIDDEN_CALLS = frozenset({'__import__', 'breakpoint', 'compile', 'eval', 'exec', 'input', 'open'})


def forbidden_uses(source: str) -> list[str]:
    """Importaciones o llamadas no permitidas en un archivo, con su línea."""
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
        found += [f'{m} en la línea {node.lineno}' for m in modules if m.split('.')[0] not in ALLOWED_ROOTS]
    return found


def engine_files():
    """Todo el código del motor, también el de subcarpetas que se añadan, salvo sus pruebas."""
    return sorted(p for p in ENGINE_DIR.rglob('*.py') if 'tests' not in p.relative_to(ENGINE_DIR).parts)


class EngineIndependenceTests(unittest.TestCase):
    def test_el_motor_solo_importa_calculo_puro(self):
        files = engine_files()
        self.assertTrue(files)
        for path in files:
            with self.subTest(file=path.name):
                self.assertEqual(forbidden_uses(path.read_text(encoding='utf8')), [])

    def test_el_detector_reconoce_cada_forma_de_importar(self):
        for source in ('import urllib.request', 'from socket import socket', 'import django',
                       'from http import client', 'x = __import__("socket")', 'import importlib',
                       'def f():\n    import requests',
                       # E/S local (E6)
                       'import os', 'from os import path', 'from pathlib import Path', 'import sqlite3',
                       'import shutil', 'import pickle', 'import io', 'import tempfile', 'import sys',
                       'import logging', 'data = open("partida.json").read()', 'import numpy'):
            with self.subTest(source=source):
                self.assertTrue(forbidden_uses(source))
        for source in ('from .dice import DiceSpec', 'from ..engine import x', 'import dataclasses',
                       'from collections import abc', 'import math', 'from typing import Protocol'):
            with self.subTest(source=source):
                self.assertEqual(forbidden_uses(source), [])
