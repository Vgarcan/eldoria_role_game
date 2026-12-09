# Guía operativa

Cómo está montado Crónicas de Eldoria, cómo arrancarlo y dónde tocar para cada cosa.
Estado a 9 de diciembre de 2026. Si algo de aquí deja de ser cierto, se corrige aquí.

**Índice**

1. [Cómo encaja todo](#1-cómo-encaja-todo)
2. [Mapa del proyecto](#2-mapa-del-proyecto)
3. [Puesta en marcha desde cero](#3-puesta-en-marcha-desde-cero)
4. [Configuración (`.env` y `settings.py`)](#4-configuración-env-y-settingspy)
5. [Qué puede hacer hoy un jugador](#5-qué-puede-hacer-hoy-un-jugador)
6. [Cómo funciona un turno por dentro](#6-cómo-funciona-un-turno-por-dentro)
7. [El Maestro de Juego (falso y Ollama)](#7-el-maestro-de-juego-falso-y-ollama)
8. [Recetas: dónde tocar para cambiar algo](#8-recetas-dónde-tocar-para-cambiar-algo)
9. [Pruebas](#9-pruebas)
10. [Admin de Django y comandos](#10-admin-de-django-y-comandos)
11. [Base de datos y migraciones](#11-base-de-datos-y-migraciones)
12. [Solución de problemas](#12-solución-de-problemas)
13. [Interfaz: plantillas, CSS, JS y recursos](#13-interfaz-plantillas-css-js-y-recursos)
14. [Idiomas: español e inglés](#14-idiomas-español-e-inglés)

---

## 1. Cómo encaja todo

```text
Navegador ──► Vistas Django (game/views.py)
                 │  autoriza: solo partidas del usuario (404 si no es suya)
                 ▼
          Servicio de turnos (game/services.py)
            │                         │
            ▼                         ▼
   Maestro de Juego (narrator/)   Motor de reglas (engine/)
   - interpreta el texto          - valida la intención
     → propone una intención      - tira dados y resuelve
   - narra el resultado ya        - devuelve un resultado
     confirmado                     explícito
            │                         │
            └──────────►  Base de datos (game/models.py)  ◄──┘
                          Campaign, Hero, Foe, Turn, AIInvocation
```

Regla de oro del proyecto: **el motor decide, la IA solo propone y cuenta.**

- El motor (`engine/`) es Python puro: no importa Django ni hace peticiones de red. Hay una prueba que lo vigila.
- El modelo de IA nunca escribe en la base de datos ni fija PV, PX o recompensas. Su propuesta pasa un esquema estricto y, si no lo cumple, se convierte en una pregunta de aclaración sin efectos.

## 2. Mapa del proyecto

| Carpeta / archivo | Para qué sirve |
|---|---|
| `_core/` | Proyecto Django: `settings.py` (configuración), `urls.py` (rutas raíz), `wsgi.py`/`asgi.py` |
| `main/` | Páginas generales (portada, 404, 500), **layout base** `main/templates/main/base.html` con sus parciales (cabecera, pie, avisos, estilos, sprite de iconos) y las etiquetas `{% icon %}`, `{% ui_strings %}` y el filtro `t` (`main/templatetags/ui.py`) |
| `main/language.py`, `main/middleware.py` | Regla de idioma de cada visita (perfil, selector, navegador) y la cookie del selector (sección 14) |
| `main/js_strings.py` | Textos que usa el JS, traducidos en el servidor |
| `accounts/` | Usuario propio (`accounts.User`: email único, idioma y foto), **perfil** con KPI (`stats.py`) y ajustes (`forms.py`, `avatars.py`), adaptador de registro (`adapter.py`) y plantillas que sustituyen las de allauth (`templates/allauth/…`) |
| `game/` | Partidas: modelos, formularios, vistas, servicio de turnos, admin, comandos de gestión y sus pruebas |
| `game/services.py` | **Corazón de la aplicación**: `submit_turn`, `narrate_turn`, `spawn_foe` |
| `game/scenes.py` | Imágenes de cada escenario (escena del chat, mapa, exterior) según `Campaign.scenario` |
| `game/templatetags/game_ui.py` | Filtros de presentación: porcentajes de barras, segmentos de atributo, blasón de clase, nombres de habilidad, nombre numerado de cada enemigo (`foe_label`, `numbered`) y reloj de juego (`game_clock`, con la hora de inicio en `START_OF_ADVENTURE`) |
| `engine/` | Reglas del juego (ver tabla siguiente) |
| `narrator/` | Maestro de Juego: contrato (`base.py`), versión falsa (`fake.py`), adaptador Ollama (`ollama.py`), frases de hechos (`facts.py`), banco de pruebas (`benchmark_cases.py`) |
| `static/css/` | CSS por responsabilidad: `base/`, `layout/`, `components/`, `pages/` (detalle en la sección 13) |
| `static/js/` | `main.js` (entrada), `core/`, `components/` (detalle en la sección 13) |
| `static/fonts/`, `static/imgs/` | Tipografías Cinzel y Alegreya (OFL, con su licencia) e imágenes: `ui/` (paisajes, textura, Maestro de Juego), `scenes/`, `items/` |
| `tools/gen_landscape.py` | Genera los paisajes SVG de `static/imgs/ui/` (determinista) |
| `tools/i18n.py` | Extrae los textos traducibles, compila los catálogos y comprueba que no falte nada (sección 14) |
| `locale/en/LC_MESSAGES/` | Traducción al inglés: `django.po` (se edita) y `django.mo` (compilado, también en Git) |
| `locale/es/LC_MESSAGES/` | Textos de allauth y Django reescritos para tratar de «tú» (sección 14) |
| `docs/` | Documentación: esta guía, reglas, auditoría, roadmap, POC original y referencias visuales |

**Motor (`engine/`)**

| Archivo | Contenido |
|---|---|
| `dice.py` | Dados: `DiceSpec` («2d10+3»), `DiceRoll` (tirada real), `RandomDice`, `FixedDice` (pruebas) |
| `catalog.py` | Datos del reglamento: habilidades, armas, armaduras, escudos, razas, clases, kits iniciales |
| `ruleset.py` | `Ruleset`: todos los números del reglamento (dados, crítico, daño mínimo, PX, niveles, umbrales de muerte, dificultades, duración de cada acción). `AE_RULESET` es el de *Aventuras Épicas* |
| `character.py` | Fórmulas de personaje: bonos, PV, maná, CA, ataque/daño, habilidades, reparto de puntos de atributo, equipo puesto (`Loadout`) y perfil de combate (`combat_profile`) |
| `rules.py` | Pruebas, ataque, iniciativa, PX y niveles |
| `combat.py` | Ronda de combate: tira la iniciativa que falte, ordena a los participantes y hace actuar a todos los enemigos en pie |
| `actions.py` | Esquema de intenciones (`validate_intent`, que también fija la dificultad) y resolución de una acción (`resolve_intent`): atacar, pruebas, huir, descansar, estabilizarse, y el tiempo que pasa |
| `state.py` / `results.py` | Estado de entrada (`HeroState` con atributos, equipo, PV e iniciativa; `FoeState`; `Combatant`, que el motor deriva) y resultados de salida |
| `bestiary.py` | Monstruos (de momento, el lobo), con su bono de iniciativa |

**Rutas web**

| URL | Vista | Qué hace |
|---|---|---|
| `/` | `main:landing` | Portada |
| `/accounts/…` | allauth | Registro, login, logout, verificación de email, recuperar y cambiar contraseña, correos |
| `/perfil/` | `accounts:profile` | Perfil: retrato, KPI («Tus hazañas») y aventuras recientes |
| `/perfil/ajustes/` | `accounts:settings` | Cambiar la foto y el idioma |
| `/idioma/` | `main:set_language` | (POST) Selector de idioma de la cabecera |
| `/partidas/` | `game:campaign_list` | Mis partidas |
| `/partidas/nueva/` | `game:campaign_create` | Crear partida y héroe |
| `/partidas/<id>/` | `game:campaign_detail` | Pantalla de juego: Chat, Mundo, Héroe, Bolsa y Diario (`#chat`, `#mundo`… abre cada pestaña en móvil) |
| `/partidas/<id>/turno/` | `game:turn_submit` | (POST) Enviar una acción |
| `/partidas/<id>/habilidades/` | `game:hero_skills` | Repartir puntos de habilidad |
| `/partidas/<id>/atributos/` | `game:hero_attributes` | Repartir puntos de atributo |
| `/admin/` | Admin de Django | Gestión interna |

## 3. Puesta en marcha desde cero

En Windows, desde la carpeta del proyecto y con Git Bash (en PowerShell, cambia `/` por `\` en las rutas).

```bash
# 1. Entorno virtual y dependencias (el entorno actual usa Python 3.14)
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
#    → si ya tenías el entorno, repite este paso al actualizar: Pillow (fotos de perfil) es nuevo

# 2. Configuración
cp .env.example .env
.venv/Scripts/python.exe -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
#    → pega el valor en DJANGO_SECRET_KEY dentro de .env
#    → para desarrollo pon DJANGO_DEBUG=True (si no, runserver no sirve el CSS)

# 3. Base de datos y administrador
.venv/Scripts/python.exe manage.py migrate
.venv/Scripts/python.exe manage.py createsuperuser

# 4. Arrancar
.venv/Scripts/python.exe manage.py runserver
#    → http://127.0.0.1:8000/
```

**Verificación de email en desarrollo:** el registro exige confirmar el email. Los correos no se envían: se imprimen en la terminal donde corre `runserver`. Copia el enlace de confirmación desde ahí.

**Para jugar con IA real** pon en `.env` `GAME_MASTER=narrator.ollama.OllamaGameMaster` y la URL de tu Ollama (sección 7). Sin eso se usa el Maestro de Juego falso, que no necesita servidor.

## 4. Configuración (`.env` y `settings.py`)

`.env` está fuera de Git. `settings.py` lo carga con python-dotenv; una variable definida en el sistema tiene prioridad sobre la del archivo.

| Variable | Para qué | Por defecto si falta |
|---|---|---|
| `DJANGO_SECRET_KEY` | Clave secreta de Django | **Obligatoria**: sin ella Django no arranca |
| `DJANGO_DEBUG` | Modo depuración (`True`/`False`) | `False` |
| `DJANGO_ALLOWED_HOSTS` | Hosts permitidos, separados por comas | `localhost,127.0.0.1` |
| `DJANGO_DEFAULT_FROM_EMAIL` | Remitente de los correos | `Crónicas de Eldoria <no-reply@localhost>` |
| `GAME_MASTER` | Clase del Maestro de Juego | `narrator.fake.FakeGameMaster` |
| `OLLAMA_BASE_URL` | URL del servidor Ollama | `http://localhost:11434` |
| `OLLAMA_MODEL` | Modelo de Ollama | `qwen3.5:9b` |
| `OLLAMA_TIMEOUT` | Segundos máximos por llamada al modelo | `60` |
| `DJANGO_LOG_LEVEL` | Nivel del registro de Django (`INFO`, `WARNING`…) | `WARNING` |

Tu `.env` actual: `DJANGO_DEBUG=True`, Maestro de Juego Ollama con `qwen3.5:9b` en tu servidor de la red local.

**Lo que fija `settings.py` (sin variable de entorno)**

- **Orden de apps:** `main`, `accounts`, `game` van **antes** que allauth. Así nuestras plantillas sustituyen a las suyas.
- **Usuario:** `AUTH_USER_MODEL = 'accounts.User'`. Login por email, verificación obligatoria. El registro pide email, nombre de usuario y contraseña dos veces.
- **Redirecciones:** tras el login va a `/partidas/` y tras el logout a la portada.
- **Base de datos:** SQLite en `db.sqlite3`, en modo `IMMEDIATE` con 20 s de espera: si dos pestañas escriben a la vez, la segunda espera en vez de fallar con «database is locked». PostgreSQL está previsto, aún sin configurar.
- **Registro (`LOGGING`):** todo sale por la consola de `runserver`, también con DEBUG desactivado. `game` y `narrator` registran desde INFO (turnos rechazados por error interno, fallos del Maestro de Juego); Django desde `DJANGO_LOG_LEVEL`. En las pruebas la consola calla.
- **Email:** backend de consola (`MAILERS`).
- **Idioma:** español e inglés (`LANGUAGES`). Los textos se escriben en español (`LANGUAGE_CODE = 'es'`). Manda el idioma del perfil; sin sesión, el selector o el navegador; si no, inglés (`LANGUAGE_FALLBACK = 'en'`). El middleware de idioma va **después** de `AuthenticationMiddleware` porque necesita al usuario. Detalle en la sección 14.
- **Registro:** `ACCOUNT_ADAPTER = 'accounts.adapter.AccountAdapter'` guarda en el usuario el idioma con el que veía la web.
- **Fotos de perfil:** se guardan en `media/avatars/` (`MEDIA_ROOT`, fuera de Git). En desarrollo las sirve `runserver` (solo con `DEBUG=True`); en producción tendrá que servirlas el servidor web.
- **Hora:** UTC.
- **Estáticos:** `static/` en desarrollo; `collectstatic` los copia a `staticfiles/` para desplegar.
- **Solo al ejecutar `manage.py test`:** se usa un hasher de contraseñas rápido y el Maestro de Juego falso, para que **las pruebas nunca llamen a Ollama**. Además, el idioma por defecto pasa a español (`LANGUAGE_FALLBACK = 'es'`), porque las pruebas no envían cabecera de idioma; `main/test_i18n.py` prueba el inglés de forma explícita.

## 5. Qué puede hacer hoy un jugador

1. Elegir idioma en la cabecera si hace falta (ES / EN), registrarse, confirmar el email e iniciar sesión. La cuenta se crea con el idioma con el que se veía la web.
2. Crear una partida. Elige nombre, raza y clase, y el atributo racial si su raza lo pide (humano, elfo, semielfo). El servidor tira los atributos (4d6 sin el menor, el mayor al atributo principal de la clase), los PV (FUE + 1d6) y da el kit de equipo de la clase.
3. Jugar en la pantalla de partida, con cinco secciones (en móvil, pestañas en la barra inferior; en pantallas de 1200 px o más, tres columnas: Héroe y Bolsa, Chat, Mundo y Diario):
   - **Chat:** escena con el nombre del lugar, el turno y el día y la hora de juego encima (se puede plegar y la preferencia se recuerda), conversación con el Maestro de Juego, tiradas con los dados reales y cuadro de acción con ideas rápidas («Huir» en combate, «Descansar» fuera de él).
   - **Héroe:** atributos y bonos, PX, PV, maná (solo magos y clérigos), CA, ataque, daño, equipo y habilidades, con un aviso cuando hay puntos de atributo o de habilidad por repartir.
   - **Mundo:** enemigos a la vista y mapa del escenario. En combate, los enemigos van primero y numerados («Lobo 1», «Lobo 2») con un botón de ataque para cada uno.
   - **Bolsa:** vacía de momento (el inventario llega en la etapa 4).
   - **Diario:** turnos jugados, enemigos derrotados y crónica de hechos notables.
4. Repartir los 4 puntos de habilidad iniciales en `/partidas/<id>/habilidades/` y, al llegar a los niveles 3, 6, 9…, los puntos de atributo en `/partidas/<id>/atributos/` (+1 por punto; cambian ataque, CA, habilidades y maná, pero no los PV máximos).
5. Escribir acciones libres:
   - **Prueba de habilidad**, por ejemplo «busco huellas»: el motor tira 2d10 + bono contra 15, o contra 20 si el Maestro de Juego ve la tarea claramente difícil. El modelo nunca puede bajarla.
   - **Atacar** a un enemigo visible: una ronda de combate. Al empezar el combate se tira la iniciativa (2d10 + DES) y se mantiene hasta el final; en cada ronda actúan todos por orden y cada enemigo en pie ataca al héroe. Con varios enemigos iguales se distinguen por su número («Lobo 2»).
   - **Huir** de un combate: Atletismo contra 15. Si sale bien, escapa sin daño y los enemigos desaparecen de la escena sin dar PX; si falla, pierde la ronda y le atacan todos.
   - **Descansar** sin enemigos a la vista: recupera todos los PV y el maná.
   - **Conversar**: no tiene efecto mecánico ni gasta tiempo, tampoco en combate.
   - Si la acción es ambigua o imposible, el Maestro de Juego hace una **pregunta de aclaración**.
    Si una acción se rechaza (o falla el envío), el texto vuelve al cuadro de acción para corregirlo.
   Los turnos se envían sin recargar la página: la respuesta aparece en el chat y se actualizan los demás paneles. Sin JS, o si falla el envío, se usa el formulario normal.
6. Si cae a 0 PV o menos, solo puede «Intentar estabilizarse»: prueba de Sanación/Hierbas contra 10. Con éxito vuelve con 1 PV; si falla pierde 1 PV. A −10 muere.
   Cada acción hace pasar su tiempo de juego (provisional): una ronda de combate, 6 s; una prueba fuera de combate, 10 min; descansar, 8 h; conversar o aclarar, nada. La partida empieza el día 1 a las 8:00.

7. Jugar en español o en inglés (sección 14). El idioma del perfil manda en la web y en el Maestro de Juego: se puede escribir en cualquiera de los dos y siempre responde en el elegido.
8. Ver su **perfil** (`/perfil/`, desde su nombre en la cabecera): retrato, KPI (aventuras, turnos, enemigos derrotados, nivel más alto, pruebas superadas, acierto en combate, veces al borde de la muerte, clase favorita) y aventuras recientes. En **Ajustes** cambia la foto y el idioma.

**Todavía no hay mundo.** No hay lugares, NPC ni misiones, y los enemigos no aparecen solos: para probar combates se añaden a mano con `spawn_foe` (sección 10).

## 6. Cómo funciona un turno por dentro

Todo ocurre en `game/services.py → submit_turn`:

1. **Validación del texto:** no puede estar vacío ni superar 500 caracteres.
2. **Reclamar la petición:** se crea un `Turn` en estado `received`, único por partida e identificador de petición (`request_id`). Si la misma petición llega dos veces se devuelve el turno ya existente, sin repetir efectos. El mismo identificador con otro texto da error.
3. **Comprobaciones previas, sin gastar el modelo:** se rechaza el turno si la `revision` ya no es la que veía el jugador, si el héroe ha muerto o si la partida ya tiene otro turno en curso («Ya hay una acción en curso…»). Antes, los turnos `received` de más de 5 minutos (`STUCK_AFTER`) se dan por interrumpidos y se rechazan, para que ninguno bloquee la partida; también se hace al abrirla.
4. **Interpretar**, sin bloquear la base de datos. El Maestro de Juego propone una intención (`converse`, `skill_check`, `attack`, `flee`, `rest`, `clarify`) y el motor la valida al construirla (`validate_intent`), que además fija la dificultad de las pruebas (15, o 20 si el modelo la sube). Si la respuesta es inutilizable, se convierte en una aclaración. Si el Maestro de Juego **no está disponible** (Ollama apagado, sin red, error HTTP), el turno se rechaza con «El Maestro de Juego no está disponible ahora mismo…» y el texto vuelve al cuadro de acción. Si el héroe está moribundo no se interpreta nada: la acción es siempre `stabilize`.
5. **Resolver**, en una transacción corta con la partida y el héroe bloqueados. Si la `revision` cambió mientras tanto, el turno se **rechaza** (`rejected`). Si no, el motor resuelve con dados reales (las acciones van por una tabla explícita; una desconocida es un error, nunca un ataque) y se guardan enemigos, eventos y **solo los campos del héroe que cambian**, para no pisar un reparto de habilidades simultáneo. También se guarda la iniciativa del héroe y de cada enemigo mientras dura el combate (vuelve a vacía cuando acaba). Los enemigos derrotados y los que se quedan atrás al huir pasan a inactivos. El tiempo de la acción se suma a `Campaign.elapsed_seconds`. La `revision` sube solo si cambió el estado. El turno pasa a `pending_narration`. Si algo falla dentro (un error del motor o cualquier excepción), se deshace todo y el turno se rechaza sin efectos.
6. **Narrar**, ya fuera de la transacción. Si el narrador falla, el turno se queda en `pending_narration`, con el resultado mecánico ya confirmado y visible, y el chat ofrece **«Reintentar narración»** (`retry_narration`, vista `turn_narrate`). Las aclaraciones no pasan por el modelo: se muestran tal cual.

Estados de `Turn`: `received` → `rejected`, o bien `received` → `pending_narration` → `complete`. Ningún turno se queda en `received`: o se rechaza o caduca a los 5 minutos.

## 7. El Maestro de Juego (falso y Ollama)

| | Falso (`narrator/fake.py`) | Ollama (`narrator/ollama.py`) |
|---|---|---|
| Interpreta | Palabras clave en español e inglés («ataco», «attack», «busco», «search», «huyo», «flee», «descanso», «rest»…); si el texto nombra la referencia de un enemigo (`lobo_2`), ataca a ese | Modelo con salida JSON forzada por esquema |
| Narra | Frases fijas con los hechos, en el idioma de la partida | Modelo, a partir de la lista de hechos confirmados, en el idioma de la partida |
| Necesita servidor | No | Sí |
| Uso | Pruebas y desarrollo sin IA | Juego real |

**Cambiar entre ellos:** variable `GAME_MASTER` en `.env`, y reiniciar `runserver`.

**Comprobar que Ollama responde:**

```bash
curl http://<servidor>:11434/api/tags      # lista los modelos instalados
```

**Elegir o cambiar de modelo:** antes de cambiar `OLLAMA_MODEL`, pasa el banco de pruebas, que son 21 acciones fijas (válidas, ambiguas, imposibles, huidas, una dificultad inventada e intentos de inyección) y 5 narraciones.

```bash
PYTHONIOENCODING=utf8 .venv/Scripts/python.exe manage.py benchmark_gm qwen3.5:9b --url http://<servidor>:11434
# varios modelos a la vez:  ... benchmark_gm modelo_a modelo_b --url ...
# solo interpretación:      ... --no-narrate
```

Resultado de la última comparación (9-dic-2026, prompts `v6`), con `qwen3.5:9b` como elegido: 20/21 intenciones correctas en la primera pasada y 63/63 al repetir cada caso tres veces, unos 0,8-1 s por interpretación y unos 1,7 s por narración. El fallo suelto fue «ataque sin enemigos»: propuso un ataque sin objetivo, que el juego convierte en una aclaración. En narración, 3 de 5 incluyen todas las cifras; las otras dos las escriben con letras («tres», «doce»), sin contradecir los hechos (pendiente de la Etapa 6). El banco de pruebas está solo en español; en inglés se probó a mano (sección 14).

**Prompts:** viven en `narrator/ollama.py`: `INTERPRET_SYSTEM` y `NARRATE_SYSTEM` en español, `INTERPRET_SYSTEM_EN` y `NARRATE_SYSTEM_EN` en inglés, y las etiquetas de los mensajes en `PROMPTS`. Se elige según `language` del contexto, que es el idioma del perfil del jugador. Los prompts piden entender la acción en cualquier idioma y responder (narración y aclaraciones) siempre en el del jugador. Versión actual: `v6` (acción `flee` y dificultad 15 o 20). Si los cambias, cambia los dos idiomas, sube `PROMPT_VERSION` y vuelve a pasar el banco de pruebas.

**Frases de hechos:** `narrator/facts.py` las tiene en los dos idiomas (`_TEXTS`). Los nombres de enemigos y habilidades llegan ya traducidos desde `game/services.py`.

**Cuando falla:** `narrator/base.py` distingue `GameMasterUnavailable` (no se pudo hablar con el modelo: red, tiempo agotado, error HTTP) de `GameMasterError` (respondió algo inutilizable). Lo primero rechaza el turno sin efectos para que el jugador lo repita; lo segundo pide reformular con una aclaración.

**Trazas:** cada llamada al modelo queda en `AIInvocation`, visible en el admin, con tipo, modelo, versión de prompt, milisegundos y si fue bien o mal. No se guardan prompts ni respuestas completas.

## 8. Recetas: dónde tocar para cambiar algo

Después de cualquier cambio, pasa las pruebas (sección 9). Si cambias una regla, actualiza también `docs/reglas_aventuras_epicas.md`.

| Quiero… | Dónde | Ojo con |
|---|---|---|
| Cambiar un número del reglamento (PX por nivel, crítico, daño mínimo, dificultad de huir…) | `engine/ruleset.py` → `Ruleset` | Es la única fuente: `Ruleset` valida sus valores al crearse. Pruebas en `engine/tests/test_combat.py` |
| Cambiar cuánto dura cada acción o la hora de inicio | `engine/ruleset.py` (`round_seconds`, `skill_check_seconds`, `rest_seconds`) y `game/templatetags/game_ui.py` (`START_OF_ADVENTURE`) | Provisional hasta diseñar la jornada |
| Cambiar una fórmula (CA, maná, daño…) | `engine/character.py` | Pruebas en `engine/tests/test_character.py` |
| Añadir un monstruo | `engine/bestiary.py` → `MONSTERS` (con su `initiative_bonus` si lo tiene) | Después: `tools/i18n.py update`, traduce su nombre en el `.po` y `compile`; luego `manage.py spawn_foe <partida> <clave>` |
| Añadir un arma, armadura o escudo | `engine/catalog.py` | Los desplegables del modelo `Hero` salen del catálogo: ejecuta `makemigrations`. Traduce el nombre (sección 14) |
| Añadir una habilidad | `engine/catalog.py` → `SKILLS` | El esquema de Ollama se actualiza solo; añade palabras clave en los dos idiomas en `narrator/fake.py`, un caso en `narrator/benchmark_cases.py` y traduce el nombre (sección 14) |
| Cambiar el kit inicial de una clase | `engine/catalog.py` → `STARTER_KITS` | Solo afecta a héroes nuevos |
| Añadir una acción nueva (p. ej. lanzar un hechizo) | `engine/actions.py` (esquema y resolución), `narrator/` (prompts y frases de hecho en los dos idiomas, versión falsa), plantilla `_turn_events.html` | Cada `ActionError` lleva un código; su texto traducido va en `ACTION_ERROR_TEXTS` (`game/services.py`). Sube `PROMPT_VERSION` y pasa el banco de pruebas |
| Cambiar el texto de las pantallas | `game/templates/game/…` y `main/templates/main/…` | Todo texto va dentro de `{% translate %}` o `{% blocktranslate %}`; después, `tools/i18n.py update`, traducir y `compile` (sección 14) |
| Añadir un texto que use el JS | `main/js_strings.py` y `t('clave')` de `static/js/core/i18n.js` | Nunca escribas textos visibles directamente en el JS |
| Añadir un KPI al perfil | `accounts/stats.py` (`PlayerStats` y `player_stats`) y `accounts/templates/accounts/profile.html` | Se calculan con los eventos de los turnos; pruebas en `accounts/test_profile.py` |
| Cambiar los límites de la foto (tamaño, formatos, píxeles) | `accounts/avatars.py` | Siempre se recodifica a WebP de 256 px: así no se guardan metadatos ni otros tipos de archivo |
| Cambiar colores, tipografías o texturas | `static/css/base/variables.css` | Es la única fuente de tokens; el resto de CSS los usa |
| Cambiar estilos de una pieza | `static/css/<capa>/<pieza>.css` (sección 13) | Cada página carga solo su CSS en `{% block css %}` |
| Añadir o cambiar un icono | `main/templates/main/partials/_icons.html` | Se usa con `{% load ui %}{% icon 'nombre' %}`; trazo de 24×24 |
| Cambiar las imágenes de un escenario | `game/scenes.py` y `static/imgs/scenes/` | Un escenario desconocido usa el inicial |
| Cambiar el paisaje de la cabecera | `tools/gen_landscape.py` | Regenera los dos SVG (ver la cabecera del script) |
| Cambiar cómo se ve un resultado del motor | `game/partials/_turn_events.html` y `_dice.html` | Estilos en `components/rolls.css` |
| Cambiar el aspecto del login y registro | `accounts/templates/allauth/…` | El layout envuelve las páginas en `.auth-card` sobre el cielo nocturno |

## 9. Pruebas

```bash
# Todo (motor + Django + narrador): 390 pruebas, unos 10-20 s
PYTHONIOENCODING=utf8 .venv/Scripts/python.exe manage.py test

# Solo el motor, sin Django
PYTHONIOENCODING=utf8 .venv/Scripts/python.exe -m unittest discover -s engine/tests -t .
```

| Archivo | Cubre |
|---|---|
| `engine/tests/test_*.py` | Dados, catálogo, fórmulas, reglas, acciones e independencia del motor (analiza el código, no busca texto) |
| `engine/tests/test_hardening.py` | Etapa 1 del motor: intenciones validadas, acciones desconocidas, maná al subir de nivel, muerte de monstruos, PV hasta −10, PX coherentes, datos inmutables |
| `engine/tests/test_combat.py` | Etapa 2 del motor: iniciativa y orden, todos los enemigos actúan, fin del combate, acciones extra, huida, el combate contra dos lobos con huida, tiempo de cada acción, dificultad (S7), M13, `Ruleset`, `Loadout` y puntos de atributo |
| `accounts/tests.py` | Usuario, páginas de allauth con nuestro diseño, flujo de registro, verificación y login |
| `accounts/test_profile.py` | KPI del perfil, aislamiento entre jugadores, ajustes de idioma y foto (recorte, WebP sin metadatos, formatos y tamaños rechazados, borrado de la anterior) |
| `main/tests.py` | Portada, estáticos referenciados, página 404 y etiqueta de iconos |
| `main/test_i18n.py` | Regla de idioma (perfil, cookie, navegador), selector de la cabecera, idioma al registrarse, catálogos completos y compilados al día, trato de «tú» en las páginas de cuenta y sus errores, IA en el idioma del perfil aunque se escriba en el otro |
| `game/tests.py` | Modelos y restricciones, aislamiento entre usuarios, creación de héroe, equipo, habilidades |
| `game/test_turns.py` | Servicio de turnos: idempotencia, revisión obsoleta, fallos del modelo, narración pendiente, moribundo, descanso, vistas, trazas |
| `game/test_hardening.py` | Etapa 1 del servicio: comprobaciones sin llamar al modelo, un turno en curso, turnos atascados, error interno, Maestro de Juego caído, reparto de habilidades simultáneo, «Reintentar narración», errores 500 (revisión, habilidades, alta en el admin), `spawn_foe`, SQLite y `LOGGING` |
| `game/test_combat.py` | Etapa 2 en la aplicación: iniciativa y huida guardadas, reloj de juego, botón «Huir», tiradas con enemigos numerados, turnos antiguos sin referencias y pantalla de atributos |
| `game/test_ui.py` | Pantalla de juego: cinco pestañas, borrador conservado, rechazos sin duplicar, crónica, escenarios, escena plegable, enemigos numerados y primero en combate, filtros de presentación |
| `narrator/tests.py` | Maestro de Juego falso y adaptador Ollama con respuestas simuladas, en español y en inglés, incluidas iniciativa y huida |

Las pruebas usan una base de datos temporal y **nunca** llaman a Ollama. El banco de pruebas contra el modelo real es aparte (`benchmark_gm`).

## 10. Admin de Django y comandos

**Admin** (`/admin/`, con el superusuario):

- **Partidas:** cada una con su héroe y sus enemigos en línea, editables.
- **Turnos:** solo lectura, con texto, estado, revisiones, intención, eventos y narración.
- **Invocaciones de IA:** solo lectura.
- **Usuarios y emails:** allauth. El alta de usuario en el admin pide email (es único), además de nombre y contraseña. En la ficha están el idioma y la foto.

**Comandos propios**

| Comando | Qué hace |
|---|---|
| `manage.py spawn_foe <id_partida> lobo` | Añade un enemigo del bestiario a una partida. Herramienta de desarrollo mientras no hay encuentros |
| `manage.py benchmark_gm <modelos…> --url <ollama>` | Compara modelos de Ollama con el banco de pruebas fijo |

**Comandos estándar útiles:** `migrate`, `makemigrations`, `createsuperuser`, `check`, `showmigrations`, `collectstatic`, `shell`.

## 11. Base de datos y migraciones

- **Desarrollo:** `db.sqlite3`, fuera de Git. Tiene 1 superusuario y ninguna partida (9-dic-2026).
- **Migraciones de `game`:** `0001` inicial, `0002` héroe según el reglamento, `0003` equipo, `0004` enemigos y turnos, `0005` trazas de IA, `0006` idioma de la partida, `0007` lo quita: el idioma pasa al perfil (cada usuario hereda el de su partida más reciente), `0008` combate por rondas y reloj (iniciativa del héroe y de cada enemigo, bono de iniciativa y tiempo de juego de la partida).
- **Migraciones de `accounts`:** `0001` inicial, `0002` idioma y foto del usuario.
- **Empezar de cero en desarrollo:** borra `db.sqlite3`, ejecuta `migrate` y `createsuperuser`.
- **Comprobar que no faltan migraciones:** `manage.py makemigrations --check --dry-run`.

## 12. Solución de problemas

| Síntoma | Causa y solución |
|---|---|
| `ImproperlyConfigured: Falta DJANGO_SECRET_KEY` | No hay `.env` o falta la clave: ver sección 3 |
| La web sale sin estilos | `DJANGO_DEBUG=False` y `runserver`: con DEBUG desactivado Django no sirve estáticos. En desarrollo usa `True` |
| `UnicodeEncodeError` en la consola | La consola de Windows no usa UTF-8: antepón `PYTHONIOENCODING=utf8` al comando |
| No llega el email de verificación | No se envía: está impreso en la terminal de `runserver` |
| «El Maestro de Juego no está disponible ahora mismo» | Ollama está apagado, inaccesible o tarda más que `OLLAMA_TIMEOUT`. La acción no ha tenido efecto. Prueba `curl <OLLAMA_BASE_URL>/api/tags` y mira la consola de `runserver` |
| Todas las acciones responden «No he entendido bien la acción…» | El modelo responde, pero algo inutilizable (JSON roto, campos que faltan). Mira `AIInvocation` en el admin y pasa el banco de pruebas (`benchmark_gm`) |
| Un turno dice «el Maestro de Juego no ha podido narrarlo» | El narrador falló tras confirmar el resultado, que es válido. Pulsa «Reintentar narración» cuando Ollama vuelva |
| «Ya hay una acción en curso en esta partida» | Otra pestaña o un doble envío está procesando un turno. Espera a que termine. Si se colgó, caduca solo a los 5 minutos |
| «Algo falló al resolver tu acción…» | Error interno al resolver: el turno se deshizo sin efectos. El detalle está en la consola de `runserver` (logger `game.services`) |
| «Esos puntos ya estaban repartidos» | Se envió el reparto de habilidades o de atributos dos veces (o desde dos pestañas). El primero vale; el segundo no cambia nada |
| «No hay ningún combate del que huir» | Se intentó huir sin enemigos en pie. Es un rechazo normal: no gasta tiempo ni cambia nada |
| `no such column: game_hero.initiative` (o `elapsed_seconds`) | Falta aplicar la migración `game 0008`: `manage.py migrate` |
| «El estado de la partida cambió mientras actuabas» | Se envió una acción desde una página desactualizada (otra pestaña, doble envío). Recarga y repite |
| Se necesita un enemigo para probar combate | `manage.py spawn_foe <id_partida> lobo` |
| En el móvil solo se ve una sección de la partida | Es lo previsto: se cambia con la barra inferior. Sin JS se ven todas seguidas |
| La 404 propia no aparece | Con `DJANGO_DEBUG=True` Django muestra su página técnica; la propia (`main/templates/404.html`) sale con DEBUG desactivado |
| Un cambio de CSS o JS no se ve | El navegador guarda en caché los estáticos: recarga forzada (Ctrl+F5) |
| La web sale en un idioma inesperado | Con sesión manda el idioma del perfil (cámbialo con ES / EN o en Ajustes). Sin sesión, la cookie `django_language` del selector y, si no hay, el navegador. Comprueba con `curl -H "Accept-Language: en" http://127.0.0.1:8000/` |
| Parte de la crónica está en un idioma y parte en otro | Es lo previsto: al cambiar de idioma, lo nuevo sale en el idioma nuevo y lo ya narrado no se traduce |
| La foto de perfil no se ve | En desarrollo hace falta `DJANGO_DEBUG=True` para que `runserver` sirva `media/`. En producción la debe servir el servidor web |
| «Sube una imagen válida» o «Usa una imagen JPG…» al subir la foto | El archivo no es una imagen o es de otro formato (BMP, HEIC…). Se admiten JPG, PNG, WebP y GIF de hasta 5 MB |
| Un texto sale en español con el navegador en inglés | Falta su traducción o falta compilar: `tools/i18n.py check` lo lista. Los textos escritos por el jugador o guardados de una partida en español no se traducen |

## 13. Interfaz: plantillas, CSS, JS y recursos

Estilo fantasía alineado con el POC (`docs/poc/`) y las referencias (`docs/references/`): pergamino con textura, oro, verde bosque y azul noche. Todo funciona sin JS; el JS solo mejora (pestañas, animaciones, envío cómodo).

**Plantillas**

| Pantalla | Plantilla | Parciales principales (`partials/`) |
|---|---|---|
| Layout de todo el sitio | `main/base.html` | `_styles`, `_icons` (sprite SVG), `_header`, `_messages`, `_footer`. Bloques: `title`, `css`, `body_class`, `header`, `messages`, `main`/`content`, `footer`, `js` |
| Portada | `main/landing.html` | Cielo nocturno con ascuas, «Así se juega», ejemplo de partida |
| Errores | `main/templates/404.html`, `500.html` | La 500 se pinta sin contexto: no usa `user` ni avisos |
| Login, registro… | `accounts/templates/allauth/layouts/base.html` | `elements/` adapta los botones y campos de allauth |
| Perfil y ajustes | `accounts/profile.html`, `accounts/profile_settings.html` | `_portrait` (foto o blasón), `game/partials/_campaign_card` |
| Cabecera | `main/partials/_header.html` | `_language_switch` (ES / EN), enlace al perfil con la foto |
| Mis partidas | `game/campaign_list.html` | `_campaign_card` |
| Crear héroe | `game/campaign_form.html` | `_choice_cards` (raza y clase como tarjetas) |
| Partida | `game/campaign_detail.html` | `_chat_panel` (escena con título y turno encima, `_mini_hero`, `_status_banner`, `_turn`, `_turn_events`, `_dice`, `_gm_bubble`, `_composer`), `_hero_panel` (`_attr`), `_foes_panel` (primero en combate), `_world_panel`, `_bag_panel`, `_journal_panel`, `_bottom_nav`. La cabecera es más fina en esta página |
| Habilidades | `game/hero_skills.html` | `_skill_table` (filas con botones +/−) |

**CSS** (`static/css/`; `_styles.html` carga lo común y cada página añade lo suyo)

| Capa | Archivos |
|---|---|
| `base/` | `variables.css` (tokens y texturas de ruido SVG), `fonts.css`, `reset.css` (iconos, foco visible, movimiento reducido), `typography.css` (texto dorado `.gilded`), `textures.css` (superficies pergamino y noche) |
| `layout/` | `container.css`, `header.css` (paisaje animado y menú), `footer.css`, `game-shell.css` (pestañas en móvil y tres columnas desde 75rem; el ancho de las columnas laterales es `--side`), `bottom-nav.css` |
| `components/` | `ornaments.css` (esquinas doradas `.ornate`, títulos, separadores), `buttons.css`, `panels.css`, `forms.css`, `messages.css`, `badges.css`, `crest.css` (blasón de clase), `meters.css` (barras y atributos), `sky.css` (cielo nocturno), `chat.css`, `rolls.css` (tiradas y dados), `composer.css`, `status.css`, `choice-cards.css`, `steppers.css` |
| `pages/` | `landing.css`, `auth.css`, `campaigns.css` (lista, creación y habilidades), `game.css` (paneles de la partida), `profile.css` (perfil, KPI y ajustes), `errors.css` |

**JS** (`static/js/`; `main.js` inicializa cada módulo y cada uno comprueba si su marcado existe)

| Módulo | Qué hace |
|---|---|
| `core/dom.js`, `core/motion.js` | Utilidades de DOM; preferencia de movimiento reducido y punto de corte de escritorio |
| `core/i18n.js` | `t('clave')`: textos traducidos que el servidor deja en `#ui-strings` |
| `components/scene-toggle.js` | Pliega o despliega la escena del chat y lo recuerda (`localStorage`, clave `eldoria:scene`). El layout aplica la preferencia antes de pintar |
| `components/nav-toggle.js` | Menú móvil (sin JS, el menú se ve siempre) |
| `components/game-tabs.js` | Pestañas de la partida en móvil; recuerda la pestaña en la URL (`#heroe`) |
| `components/chat-scroll.js` | Lleva el chat al último mensaje |
| `components/avatar-preview.js` | Vista previa de la foto elegida en Ajustes, antes de guardar |
| `components/game-live.js` | Turnos sin recarga: envía el formulario con `fetch`, recibe la pantalla de partida ya renderizada por el servidor y sustituye el contenido de cada panel y la barra inferior. Si la respuesta no es la partida (sesión caducada, error), recurre al envío normal, que es idempotente. Avisa con el evento `game:updated` y `main.js` vuelve a enlazar el cuadro de acción y la escena. La última respuesta se anuncia a los lectores de pantalla (`data-live-announce`) |
| `components/turn-composer.js` | Cuadro de acción: crece con el texto, Intro envía, ideas rápidas, evita el doble envío, avisa cuando quedan 100 caracteres o menos y muestra al Maestro de Juego escribiendo mientras responde |
| `components/skill-points.js` | Botones +/− y contador de puntos (el servidor valida igualmente) |
| `components/race-choices.js` | Muestra solo los atributos raciales que pide la raza elegida |
| `components/embers.js`, `components/reveal.js` | Ascuas animadas en el cielo y aparición suave de bloques (se desactivan con movimiento reducido) |

**Recursos:** las ilustraciones del POC son de baja resolución, así que se usan solo a su tamaño (escena, mapa, objetos, Maestro de Juego). Lo estructural es vectorial: paisaje SVG, iconos, blasones, esquinas y texturas generadas. Los blasones dependen de la clase (no hay retratos por héroe).

## 14. Idiomas: español e inglés

**La regla:** solo hay dos idiomas. El del perfil del jugador manda en todo: la web y el Maestro de Juego. El jugador puede escribir sus acciones en cualquiera de los dos y la IA le entiende, pero responde siempre en el idioma elegido.

**Cómo se elige** (`main/language.py`, en cada visita):

1. Con sesión iniciada: el idioma del perfil (`User.language`).
2. Sin sesión: la cookie `django_language`, que escribe el selector ES / EN de la cabecera.
3. Si no hay cookie: el navegador (`Accept-Language`), en su orden de preferencia. Gana el primer idioma que sea español o inglés (`es-MX`, `en-GB`… también valen).
4. Si no aparece ninguno: inglés (`LANGUAGE_FALLBACK`).

La respuesta lleva `Content-Language` y `Vary: Accept-Language`, y `<html lang>` cambia con el idioma.

**Dónde se cambia:**

- **Al registrarse** la cuenta toma el idioma con el que se veía la web (`accounts/adapter.py`). Un hispanohablante que la ve en inglés puede pulsar ES antes de registrarse.
- **Selector ES / EN** de la cabecera (`main:set_language`, por POST): sin sesión guarda la cookie; con sesión también cambia el perfil.
- **Ajustes del perfil** (`/perfil/ajustes/`): cambia el perfil y la cookie, así el navegador lo recuerda tras cerrar sesión.

**El idioma en la partida:** cada turno se interpreta y se narra en el idioma del perfil en ese momento (`campaign_language` en `game/services.py`). Al cambiarlo, lo nuevo sale en el idioma nuevo; lo ya narrado se queda como está.

**Dónde viven los textos**

| Qué | Dónde | Cómo se traduce |
|---|---|---|
| Plantillas | `{% translate %}` y `{% blocktranslate %}` | Catálogo `locale/en/LC_MESSAGES/django.po` |
| Python de Django (vistas, formularios, servicios) | `gettext` / `gettext_lazy` | Catálogo |
| Nombres del reglamento (razas, clases, armas, escudos, habilidades, monstruos) | Datos en español en `engine/` | En pantalla con el filtro `\|t`; el extractor los añade al catálogo. Los tamaños de escudo usan el contexto `escudo` (`\|t:'escudo'`), porque «Mediano» también es una raza |
| Errores del motor | `ActionError(mensaje, código)` en `engine/actions.py` | El motor no conoce Django: `game/services.py` traduce por código con `ACTION_ERROR_TEXTS` |
| JS | `main/js_strings.py` | `{% ui_strings %}` los deja en la página y `t('clave')` los lee |
| Maestro de Juego | `narrator/facts.py`, `narrator/fake.py`, `narrator/ollama.py` | Diccionarios propios por idioma, sin Django. El falso entiende palabras clave de los dos idiomas |

Los textos se escriben en español; el catálogo `locale/en` solo tiene inglés.

**Trato de «tú» (`locale/es`):** allauth y Django traen su español en «usted» («¿Ha olvidado su contraseña?», «Introduzca…»). `locale/es/LC_MESSAGES/django.po` sobrescribe los que ve el jugador (entrar, registrarse, contraseña, verificación, correos que se envían, errores de formulario, ayudas de contraseña y la página de error CSRF), porque los catálogos de `LOCALE_PATHS` mandan sobre los de las apps. Se edita a mano: el `msgid` es el texto inglés original de Django o allauth, copiado tal cual. `tools/i18n.py compile` genera su `.mo`, y `check` avisa de las **sobrescrituras huérfanas**: msgid que ya no existen tras actualizar Django o allauth y que, por tanto, ya no sobrescriben nada. Si aparece una página de cuenta en «usted», busca su texto inglés en `.venv/Lib/site-packages/allauth/locale/es/LC_MESSAGES/django.po` y añádelo.

**Añadir o cambiar textos** (no hace falta instalar GNU gettext):

```bash
PYTHONIOENCODING=utf8 .venv/Scripts/python.exe tools/i18n.py update    # extrae los textos y actualiza el .po
# traduce en locale/en/LC_MESSAGES/django.po las entradas con msgstr vacío
PYTHONIOENCODING=utf8 .venv/Scripts/python.exe tools/i18n.py compile   # genera el .mo
PYTHONIOENCODING=utf8 .venv/Scripts/python.exe tools/i18n.py check     # lista lo que falte; sale con error si falta algo
```

Sube a Git los `.po` y los `.mo`. Una prueba falla si falta alguna traducción, si algún `.mo` no está compilado al día o si hay sobrescrituras huérfanas.

**Probar el inglés:**

- En el navegador: pulsa EN en la cabecera, o cámbialo en Ajustes.
- Desde la terminal, sin sesión: `curl -H "Accept-Language: en" http://127.0.0.1:8000/`.
- Pruebas: `main/test_i18n.py` y `EnglishNarratorTests` en `narrator/tests.py`.

**Prueba con Ollama real (9-dic-2026, prompt `v5`):**

- Perfil en inglés y acción en español: «Disparo una flecha al segundo lobo» → ataque a `lobo_2`; «Busco huellas en el barro» → Rastrear; la narración sale en inglés.
- Perfil en español y acción en inglés: «I shoot an arrow at the second wolf» → `lobo_2`; la narración sale en español.
- Las aclaraciones también salen en el idioma del perfil («Ataco al dragón» → pregunta en inglés).
- Unos 1–1,4 s por llamada. Con dos lobos, «I attack the wolf» a veces elige el primero en vez de preguntar cuál.

**Traducciones aprobadas (9-dic-2026):** «Villa del Roble» → «Oak Village». Los nombres del reglamento siguen el uso habitual en inglés (Halfling, Ranger, Wizard…).
