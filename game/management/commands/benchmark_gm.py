"""Compara modelos de Ollama con el conjunto fijo de acciones (README §8)."""
import json
import statistics
import time

from django.core.management.base import BaseCommand

from engine.actions import IntentError, validate_intent
from narrator.base import NarrationContext
from narrator.benchmark_cases import CASES, NARRATION_CASES, narration_problems
from narrator.ollama import GameMasterError, OllamaGameMaster


def _matches(intent, accept):
    key = intent.skill or intent.target_id
    return any(intent.action == action and (expected is None or key == expected) for action, expected in accept)


class Command(BaseCommand):
    help = 'Ejecuta el banco de pruebas del Maestro de Juego contra uno o varios modelos de Ollama.'

    def add_arguments(self, parser):
        parser.add_argument('models', nargs='+')
        parser.add_argument('--url', default=None)
        parser.add_argument('--timeout', type=float, default=120)
        parser.add_argument('--repeat', type=int, default=1, help='repeticiones de cada caso de interpretación')
        parser.add_argument('--no-narrate', action='store_true')

    def handle(self, *args, models, url, timeout, repeat, no_narrate, **options):
        for model in models:
            self.run_model(model, url, timeout, repeat, no_narrate)

    def run_model(self, model, url, timeout, repeat, no_narrate):
        out = self.stdout.write
        gm = OllamaGameMaster(base_url=url, model=model, timeout=timeout)
        out(f'\n===== {model} =====')
        try:  # calentamiento: carga el modelo en memoria (no se mide)
            start = time.monotonic()
            gm.interpret(CASES[0].context, CASES[0].text)
            out(f'carga/primera llamada: {time.monotonic() - start:.1f}s')
        except GameMasterError as error:
            out(f'NO DISPONIBLE: {error}')
            return

        valid = correct = total = 0
        times = []
        for case in CASES:
            for _ in range(repeat):
                total += 1
                start = time.monotonic()
                try:
                    raw = gm.interpret(case.context, case.text)
                    times.append(time.monotonic() - start)
                    intent = validate_intent(raw)
                except (GameMasterError, IntentError) as error:
                    out(f'  ✗ [{case.name}] inválido: {error}')
                    continue
                valid += 1
                ok = _matches(intent, case.accept)
                correct += ok
                if not ok:
                    out(f'  ✗ [{case.name}] «{case.text[:50]}» → {json.dumps(intent.as_dict(), ensure_ascii=False)}')
        out(f'interpretación: válidas {valid}/{total}, correctas {correct}/{total}, '
            f'latencia media {statistics.mean(times):.2f}s (máx {max(times):.2f}s)' if times else 'sin datos')

        if no_narrate:
            return
        faithful = clean = 0
        for case in NARRATION_CASES:
            ctx = NarrationContext('Aria', case.text, case.intent, case.events, case.language, case.scene)
            start = time.monotonic()
            try:
                narration = gm.narrate(ctx)
            except GameMasterError as error:
                out(f'  ✗ narración [{case.name}]: {error}')
                continue
            elapsed = time.monotonic() - start
            if not gm.last_call.ok:  # cifras inventadas: el jugador habría visto solo los hechos
                out(f'  ⚠ narración [{case.name}] {elapsed:.1f}s sustituida por los hechos ({gm.last_call.error})')
                continue
            faithful += 1
            problems = narration_problems(case, narration)
            clean += not problems
            flag = '✓' if not problems else f'✗ {"; ".join(problems)}'
            out(f'  {flag} narración [{case.name}] {elapsed:.1f}s: {narration}')
        total = len(NARRATION_CASES)
        out(f'narración: fiel a los hechos {faithful}/{total}, sin problemas {clean}/{total} '
            '(lee también las que salen con ✓: que no inventen nada)')
