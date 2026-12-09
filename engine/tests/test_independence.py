import pathlib
import re
import unittest

ENGINE_DIR = pathlib.Path(__file__).resolve().parent.parent
FORBIDDEN = re.compile(r'^\s*(?:from|import)\s+(django|requests|httpx|ollama|pydantic)\b', re.MULTILINE)


class EngineIndependenceTests(unittest.TestCase):
    def test_el_motor_no_importa_django_ni_clientes_externos(self):
        for path in ENGINE_DIR.glob('*.py'):
            with self.subTest(file=path.name):
                self.assertIsNone(FORBIDDEN.search(path.read_text(encoding='utf8')))
