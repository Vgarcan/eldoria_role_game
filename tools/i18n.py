"""Traducciones sin GNU gettext: extraer, compilar y comprobar los catálogos.

Los textos del código están en español (idioma fuente). Este script mantiene
locale/en/LC_MESSAGES/django.po con sus traducciones al inglés y genera el .mo que lee Django.

Hay un segundo catálogo, locale/es/LC_MESSAGES/django.po, que no traduce el juego: sobrescribe
textos de Django y django-allauth que en español tratan de «usted» para que tratemos de «tú».
Se mantiene a mano (msgid en inglés, tal cual aparece en Django o allauth); `compile` también lo
compila y `check` avisa si algún msgid ya no existe tras actualizar Django o allauth.

Uso (desde la raíz del proyecto, con el entorno virtual):
    python tools/i18n.py update    # añade al .po los textos nuevos (vacíos) y quita los obsoletos
    python tools/i18n.py compile   # .po → .mo (Django solo lee el .mo)
    python tools/i18n.py check     # textos sin traducir o sobrescrituras huérfanas; código 1 si hay alguno

Flujo normal tras tocar textos: update → traducir los msgstr vacíos del .po → compile.
El test main/test_i18n.py ejecuta `check`, así que un texto sin traducir rompe la batería.

Qué se extrae:
- Plantillas de las apps (templatize de Django, como hace makemessages).
- Llamadas gettext/_/pgettext/ngettext… del código Python (sin tests ni migraciones).
- Nombres del catálogo del motor (razas, clases, armas, habilidades, monstruos…), que la
  interfaz traduce con el filtro `t`.
Si instalas GNU gettext, `manage.py makemessages -l en` y `compilemessages` también sirven.
"""
from __future__ import annotations

import array
import ast
import os
import re
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PO_PATH = ROOT / 'locale' / 'en' / 'LC_MESSAGES' / 'django.po'
MO_PATH = PO_PATH.with_suffix('.mo')
ES_PO_PATH = ROOT / 'locale' / 'es' / 'LC_MESSAGES' / 'django.po'
ES_MO_PATH = ES_PO_PATH.with_suffix('.mo')
SKIP_DIRS = {'.venv', 'venv', 'node_modules', 'staticfiles', 'static', 'docs', 'locale', 'tools', '.git',
             'migrations', '__pycache__'}
HEADER = (
    'Project-Id-Version: cronicas-eldoria\n'
    'Language: en\n'
    'MIME-Version: 1.0\n'
    'Content-Type: text/plain; charset=UTF-8\n'
    'Content-Transfer-Encoding: 8bit\n'
    'Plural-Forms: nplurals=2; plural=(n != 1);\n'
)
ES_HEADER = HEADER.replace('Language: en', 'Language: es')

# Qué argumentos de cada función son textos: (posición del contexto, del singular, del plural).
GETTEXT_CALLS = {
    '_': (None, 0, None), 'gettext': (None, 0, None), 'gettext_lazy': (None, 0, None),
    'gettext_noop': (None, 0, None), 'ngettext': (None, 0, 1), 'ngettext_lazy': (None, 0, 1),
    'pgettext': (0, 1, None), 'pgettext_lazy': (0, 1, None), 'npgettext': (0, 1, 2),
    'npgettext_lazy': (0, 1, 2),
}


# ------------------------------------------------------------------ extracción
class Catalog(dict):
    """(contexto, singular, plural) → lista de referencias «ruta:línea»."""

    def add(self, key, ref):
        self.setdefault(key, [])
        if ref not in self[key]:
            self[key].append(ref)


def _source_files(suffix):
    for path in sorted(ROOT.rglob(f'*{suffix}')):
        rel = path.relative_to(ROOT)
        if set(rel.parts[:-1]) & SKIP_DIRS:
            continue
        if suffix == '.py' and (path.name.startswith('test') or path.name == 'tests.py'):
            continue
        yield path, rel.as_posix()


def _key_from_args(spec, args):
    ctx_i, one_i, many_i = spec
    def const(i):
        if i is None:
            return None
        if i < len(args) and isinstance(args[i], ast.Constant) and isinstance(args[i].value, str):
            return args[i].value
        return False
    ctx, one, many = const(ctx_i), const(one_i), const(many_i)
    if one in (None, False) or ctx is False or many is False:
        return None  # texto dinámico: no se puede extraer (se traduce en tiempo de ejecución)
    return (ctx, one, many)


def extract_python(catalog):
    for path, rel in _source_files('.py'):
        tree = ast.parse(path.read_text(encoding='utf-8'), filename=rel)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            name = func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else None
            if name in GETTEXT_CALLS and (key := _key_from_args(GETTEXT_CALLS[name], node.args)):
                catalog.add(key, f'{rel}:{node.lineno}')


_CALL_RE = re.compile(
    r"\b(npgettext|pgettext|ngettext|gettext|_)\(((?:\s*u?(?:'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\")\s*,?)+)"
)
_STR_RE = re.compile(r"u?('(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\")")


def extract_templates(catalog):
    from django.utils.translation.template import templatize
    for path, rel in _source_files('.html'):
        if '/templates/' not in f'/{rel}':
            continue
        code = templatize(path.read_text(encoding='utf-8'), origin=str(path))
        for match in _CALL_RE.finditer(code):
            line = code.count('\n', 0, match.start()) + 1
            strings = [ast.literal_eval(s) for s in _STR_RE.findall(match.group(2))]
            fn = match.group(1)
            ctx, rest = (strings[0], strings[1:]) if fn in ('pgettext', 'npgettext') else (None, strings)
            one, many = rest[0], (rest[1] if fn in ('ngettext', 'npgettext') and len(rest) > 1 else None)
            catalog.add((ctx, one, many), f'{rel}:{line}')


def extract_engine_catalog(catalog):
    """Nombres del motor que la interfaz muestra traducidos con el filtro `t`."""
    from engine import bestiary
    from engine import catalog as data
    # Los escudos llevan contexto: «Mediano» también es una raza (filtro `|t:'escudo'`).
    for group, attrs, ctx in (
        (data.SKILLS, ('name',), None), (data.ARMORS, ('name',), None), (data.SHIELDS, ('name',), 'escudo'),
        (data.WEAPONS, ('name',), None), (data.RACES, ('name', 'bonus_text'), None), (data.CLASSES, ('name',), None),
        (bestiary.MONSTERS, ('name',), None),
    ):
        for item in group.values():
            for attr in attrs:
                if value := getattr(item, attr):
                    catalog.add((ctx, value, None), f'engine:{item.key}.{attr}')


def extract():
    sys.path.insert(0, str(ROOT))
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', '_core.settings')
    import django
    django.setup()
    catalog = Catalog()
    extract_templates(catalog)
    extract_python(catalog)
    extract_engine_catalog(catalog)
    return catalog


# ------------------------------------------------------------------- formato PO
def _unquote(text):
    return ast.literal_eval(text)


def _quote(text):
    escaped = text.replace('\\', '\\\\').replace('"', '\\"').replace('\t', '\\t').replace('\n', '\\n')
    return f'"{escaped}"'


def read_po(path=PO_PATH):
    """Devuelve {(ctx, singular, plural): [traducciones]} (sin la cabecera ni las difusas)."""
    entries, current, field, fuzzy = {}, {}, None, False

    def flush():
        nonlocal current, fuzzy
        if 'msgid' in current and current['msgid'] != '' and not fuzzy:
            key = (current.get('msgctxt'), current['msgid'], current.get('msgid_plural'))
            plurals = sorted((k, v) for k, v in current.items() if k.startswith('msgstr['))
            entries[key] = [v for _, v in plurals] if plurals else [current.get('msgstr', '')]
        current, fuzzy = {}, False

    if not path.exists():
        return entries
    for raw in path.read_text(encoding='utf-8').splitlines():
        line = raw.strip()
        if not line:
            flush()
            field = None
        elif line.startswith('#,') and 'fuzzy' in line:
            fuzzy = True
        elif line.startswith('#'):
            continue
        elif line.startswith('"'):
            current[field] += _unquote(line)
        else:
            field, _, value = line.partition(' ')
            if field == 'msgctxt' and 'msgid' in current:
                flush()
            current[field] = _unquote(value)
    flush()
    return entries


def write_po(catalog, translations, path=PO_PATH):
    out = ['# Traducción al inglés de Crónicas de Eldoria. Generado por tools/i18n.py update.',
           '# Rellena los msgstr vacíos y ejecuta `python tools/i18n.py compile`.',
           'msgid ""', 'msgstr ""']
    out += [f'"{line}\\n"' for line in HEADER.rstrip('\n').split('\n')]
    for key, refs in catalog.items():
        ctx, one, many = key
        found = translations.get(key, [])
        out.append('')
        out.append('#: ' + ' '.join(refs[:4]))
        if ctx is not None:
            out.append(f'msgctxt {_quote(ctx)}')
        out.append(f'msgid {_quote(one)}')
        if many is None:
            out.append(f'msgstr {_quote(found[0] if found else "")}')
        else:
            out.append(f'msgid_plural {_quote(many)}')
            for i in range(2):
                out.append(f'msgstr[{i}] {_quote(found[i] if len(found) > i else "")}')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('\n'.join(out) + '\n', encoding='utf-8', newline='\n')


def write_mo(translations, path=MO_PATH, header=HEADER):
    """Formato GNU .mo (como msgfmt.py de CPython). Omite las entradas sin traducir."""
    messages = {b'': header.encode('utf-8')}
    for (ctx, one, many), values in translations.items():
        if not all(values):
            continue
        source = one if many is None else f'{one}\x00{many}'
        if ctx is not None:
            source = f'{ctx}\x04{source}'
        messages[source.encode('utf-8')] = '\x00'.join(values).encode('utf-8')
    keys = sorted(messages)
    offsets, ids, strs = [], b'', b''
    for key in keys:
        offsets.append((len(ids), len(key), len(strs), len(messages[key])))
        ids += key + b'\0'
        strs += messages[key] + b'\0'
    keystart = 7 * 4 + 16 * len(keys)
    valuestart = keystart + len(ids)
    koffsets, voffsets = [], []
    for o1, l1, o2, l2 in offsets:
        koffsets += [l1, o1 + keystart]
        voffsets += [l2, o2 + valuestart]
    header = struct.pack('Iiiiiii', 0x950412DE, 0, len(keys), 7 * 4, 7 * 4 + len(keys) * 8, 0, 0)
    path.write_bytes(header + array.array('i', koffsets + voffsets).tobytes() + ids + strs)


# --------------------------------------------------------------------- órdenes
def missing_translations():
    """Textos del código sin traducción al inglés (lista de (clave, referencias))."""
    translations = read_po()
    return [(key, refs) for key, refs in extract().items() if not all(translations.get(key, ['']))]


def upstream_keys(language='es'):
    """Claves de los catálogos de Django y allauth en `language`: lo que se puede sobrescribir."""
    import gettext
    import importlib.util
    keys = set()
    for package in ('django', 'allauth'):
        spec = importlib.util.find_spec(package)
        for root in (spec.submodule_search_locations if spec else []):
            for mo in Path(root).glob(f'**/locale/{language}/LC_MESSAGES/django.mo'):
                with mo.open('rb') as fh:
                    keys.update(gettext.GNUTranslations(fh)._catalog)
    return keys


def stale_overrides():
    """msgid del catálogo español que ya no existen en Django ni en allauth (no sobrescriben nada)."""
    known = upstream_keys()
    stale = []
    for ctx, one, many in read_po(ES_PO_PATH):
        source = one if ctx is None else f'{ctx}\x04{one}'
        if (source if many is None else (source, 0)) not in known:
            stale.append(one)
    return stale


def main(argv):
    if hasattr(sys.stdout, 'reconfigure'):  # la consola de Windows no es UTF-8 por defecto
        sys.stdout.reconfigure(encoding='utf-8')
    command = argv[1] if len(argv) > 1 else ''
    if command == 'update':
        catalog, translations = extract(), read_po()
        obsolete = [key for key in translations if key not in catalog]
        write_po(catalog, translations)
        empty = sum(1 for key in catalog if not all(translations.get(key, [''])))
        print(f'{PO_PATH.relative_to(ROOT)}: {len(catalog)} textos, {empty} sin traducir, '
              f'{len(obsolete)} obsoletos quitados')
    elif command == 'compile':
        translations = read_po()
        write_mo(translations)
        print(f'{MO_PATH.relative_to(ROOT)}: {sum(1 for v in translations.values() if all(v))} traducciones')
        if ES_PO_PATH.exists():
            overrides = read_po(ES_PO_PATH)
            write_mo(overrides, ES_MO_PATH, ES_HEADER)
            print(f'{ES_MO_PATH.relative_to(ROOT)}: {len(overrides)} textos de Django y allauth con trato de «tú»')
    elif command == 'check':
        missing = missing_translations()
        for (ctx, one, _many), refs in missing:
            print(f'SIN TRADUCIR: {one!r}' + (f' [{ctx}]' if ctx else '') + f'  ({refs[0]})')
        print('Todo traducido.' if not missing else f'{len(missing)} textos sin traducir.')
        stale = stale_overrides()
        for one in stale:
            print(f'SOBRESCRITURA HUÉRFANA en {ES_PO_PATH.relative_to(ROOT)}: {one!r}')
        return 1 if missing or stale else 0
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
