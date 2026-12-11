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
15. [Despliegue y producción](#15-despliegue-y-producción)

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
            └──────────►  Base de datos  ◄───────────────────┘
                          game: Campaign, Hero, InventoryItem, Purchase, Foe, Turn, AIInvocation
                          world (contenido): Place, Route, Asset, Item, Shop, ShopItem, Scenario
```

Regla de oro del proyecto: **el motor decide, la IA solo propone y cuenta.**

- El motor (`engine/`) es Python puro: no importa Django ni hace peticiones de red. Hay una prueba que lo vigila.
- El modelo de IA nunca escribe en la base de datos ni fija PV, PX o recompensas. Su propuesta pasa un esquema estricto y, si no lo cumple, se convierte en una pregunta de aclaración sin efectos.
- El **contenido del mundo** (app `world`: lugares, mapas, objetos, tiendas) es igual para todas las partidas y lo edita el administrador. Lo que cambia al jugar (lugar, dinero, inventario, compras) vive en `game`, separado por partida. Diseño completo en [docs/mundo.md](mundo.md).

## 2. Mapa del proyecto

| Carpeta / archivo | Para qué sirve |
|---|---|
| `_core/` | Proyecto Django: `settings.py` (configuración, toda desde el entorno), `settings_test.py` (los de las pruebas), `env.py` (lectura de variables y `DATABASE_URL`), `storage.py` (almacén de estáticos de producción, sección 15), `urls.py` (rutas raíz), `wsgi.py`/`asgi.py` |
| `main/checks.py` | Comprobaciones de despliegue propias de `check --deploy` (base de datos, caché, remitente, licencia OGL) |
| `main/` | Páginas generales (portada, 404, 500), **layout base** `main/templates/main/base.html` con sus parciales (cabecera, pie, avisos, estilos, sprite de iconos) y las etiquetas `{% icon %}`, `{% ui_strings %}` y el filtro `t` (`main/templatetags/ui.py`). También **la entrada con Cloudflare Turnstile** (`turnstile.py`, `TurnstileGateMiddleware` en `middleware.py`, la vista `turnstile_pass` y la pantalla de carga `main/gate.html`; sección 15) |
| `main/language.py`, `main/middleware.py` | Regla de idioma de cada visita (perfil, selector, navegador) y la cookie del selector (sección 14) |
| `main/js_strings.py` | Textos que usa el JS, traducidos en el servidor |
| `main/images.py` | Imágenes subidas: formatos admitidos (JPG, PNG, WebP, GIF; nunca SVG), límites de tamaño y de píxeles, recodificación a WebP sin metadatos y sus mensajes de error. Lo usan la foto de perfil (`accounts/avatars.py`) y las imágenes del mundo (`world/images.py`) |
| `accounts/` | Usuario propio (`accounts.User`: email único, idioma y foto), **perfil** con KPI (`stats.py`) y ajustes (`forms.py`, `avatars.py`), adaptador de registro (`adapter.py`), login del admin con el límite de intentos fallidos de allauth (`admin.py`, B10) y plantillas que sustituyen las de allauth (`templates/allauth/…`) |
| `game/` | Partidas: modelos, formularios, vistas, servicio de turnos, admin, comandos de gestión y sus pruebas. En `game/demo/`, los datos (`content.py`) y los dibujos (`maps.py`, Pillow) de la demo de `seed_demo` ([docs/demo.md](demo.md)). Lo que lleva puesto el héroe no está en `Hero`: lo dice su inventario (`Hero.loadout`, E2) |
| `game/services.py` | **Corazón de la aplicación**: `submit_turn`, `narrate_turn`, `spawn_foe` |
| `game/limits.py` | Límites de uso: plazas para llamar al modelo, en total y por jugador (`model_slot`), acciones por jugador escritas y de botón (`turn_limit_reason`), intentos de narrar un turno (`MAX_NARRATION_ATTEMPTS`) y partidas nuevas al día (`campaign_limit_reason`) |
| `game/checks.py` | Comprobaciones de `manage.py check` sobre la configuración del Maestro de Juego (plazos, límites y conexión con Ollama) |
| `game/scenes.py` | Imágenes fijas de cada escenario (escena del chat, mapa, exterior) según `Campaign.scenario`. Solo se usan con partidas sin lugar: si no, manda el lugar |
| `game/world_state.py` | Puente entre la partida y el mundo: lugar de inicio (`start_place`, `ensure_place`), pack de inicio (`give_starting_pack`), lo que el motor ve del sitio (`surroundings`), existencias que quedan en la partida (`remaining_stock`) y cómo se guarda el resultado (`apply_world_outcome`) |
| `game/templatetags/game_ui.py` | Filtros de presentación: porcentajes de barras, segmentos de atributo, blasón de clase, nombres de habilidad, nombre numerado de cada enemigo (`foe_label`, `numbered`), reloj de juego (`game_clock`, con la hora de inicio en `START_OF_ADVENTURE`), dinero (`coins`), duración de un camino (`travel_time`), tipos de lugar y de objeto, e imagen o icono de cada objeto (`item_art`, `item_icon`) |
| `world/` | **Contenido del mundo** ([docs/mundo.md](mundo.md)): modelos (`models.py`: `Asset`, `Place`, `Route`, `Item`, `Shop`, `ShopItem`, `Scenario`), recortes del mapa (`maps.py`), imágenes del mundo (`images.py`: WebP de 4096 px de lado como mucho), formularios que comparten el taller y el admin (`forms.py`: el de imagen y `MoneyField`, dinero en tres casillas mo, mp y mc que se guarda en cobre), admin con vista previa del mapa (`admin.py`) y el comando `seed_world_demo` |
| `taller/` | **Taller del autor** (`/taller/`): crear y ajustar el contenido del mundo desde la web (sección 10). Permisos en un solo sitio (`access.py`), lo pendiente de revisar (`review.py`), formularios (`forms.py`: lugar con su zona, camino, objeto, tienda, artículo y escenario), vistas por sección (`views/`: `home`, `places` con los caminos y el borrado, `assets`, `items`, `shops` con los artículos, `scenarios`, `game` con la parte «Juego», que solo lee, y `common` con lo compartido) y plantillas |
| `engine/` | Reglas del juego (ver tabla siguiente) |
| `narrator/` | Maestro de Juego: contrato (`base.py`), versión falsa (`fake.py`), adaptador Ollama (`ollama.py`), frases de hechos (`facts.py`), banco de pruebas (`benchmark_cases.py`) |
| `static/css/` | CSS por responsabilidad: `base/`, `layout/`, `components/`, `pages/` (detalle en la sección 13) |
| `static/js/` | `main.js` (entrada), `core/`, `components/` (detalle en la sección 13) |
| `static/fonts/`, `static/imgs/` | Tipografías Cinzel y Alegreya (OFL, con su licencia) e imágenes: `ui/` (paisajes, textura, Maestro de Juego), `scenes/`, `items/`, `gate/` (anillos del mandala de la entrada) |
| `tools/gen_landscape.py` | Genera los paisajes SVG de `static/imgs/ui/` (determinista y quietos: sin animaciones dentro, que obligaban a repintar la página) |
| `tools/gen_mandala.py` | Genera los tres anillos del mandala rúnico de la pantalla de carga (`static/imgs/gate/`): runas de trazos rectos, sin depender de una fuente, y el brillo quieto dentro del SVG; el giro va en CSS |
| `tools/i18n.py` | Extrae los textos traducibles, compila los catálogos y comprueba que no falte nada (sección 14) |
| `locale/en/LC_MESSAGES/` | Traducción al inglés: `django.po` (se edita) y `django.mo` (compilado, también en Git) |
| `locale/es/LC_MESSAGES/` | Textos de allauth y Django reescritos para tratar de «tú» (sección 14) |
| `docs/` | Documentación: esta guía, el diseño del mundo (`mundo.md`), reglas, auditoría, roadmap, POC original, referencias visuales y `legal/ogl.md` (cumplimiento de la OGL) |
| `LICENSE-OGL.txt` | Open Game License 1.0a y su Sección 15 (se muestra en `/licencia/`) |
| `ruff.toml`, `requirements-dev.txt` | Configuración del linter y dependencias de desarrollo (Ruff) |
| `.github/workflows/ci.yml` | CI en GitHub Actions (sección 9) |

**Motor (`engine/`)**

| Archivo | Contenido |
|---|---|
| `dice.py` | Dados: `DiceSpec` («2d10+3»), `DiceRoll` (tirada real), `RandomDice`, `FixedDice` (pruebas) |
| `catalog.py` | Datos del reglamento: habilidades, armas, armaduras, escudos, razas, clases, lo que cada clase lleva puesto al empezar (`STARTER_KITS`) y los packs de inicio (`STARTER_PACKS`, `COMMON_PACK`) |
| `economy.py` | Monedas (1 mo = 10 mp = 100 mc; todo se guarda en cobre), dinero inicial (2d10 mo) y precio de venta |
| `ruleset.py` | `Ruleset`: todos los números del reglamento (dados, tirada de atributos, crítico, daño mínimo, PX, niveles y PV mínimos al subir, umbrales de muerte y PV al estabilizarse, dificultades, tope de unidades, duración de cada acción). `AE_RULESET` es el de *Aventuras Épicas*. El motor no tiene otros números de reglas (E7) |
| `character.py` | Fórmulas de personaje: bonos, PV, maná, CA, ataque/daño, habilidades, reparto de puntos de atributo, equipo puesto (`Loadout`) y perfil de combate (`combat_profile`) |
| `rules.py` | Pruebas, ataque, iniciativa, PX y niveles |
| `combat.py` | Ronda de combate: tira la iniciativa que falte, ordena a los participantes y hace actuar a todos los enemigos en pie |
| `actions.py` | Esquema de intenciones: `Intent` solo comprueba la forma; `validate_intent` limpia lo que propone el modelo y `_within_rules` aplica el reglamento con que se resuelve (dificultad normal y tope de unidades, E7). También la comprobación de que el estado es jugable (`check_state`: nivel, PX y enemigos sin repetir; E3) y la resolución de una acción (`resolve_intent`): atacar, pruebas, huir, descansar, estabilizarse, moverse, comprar, vender, equiparse y quitarse algo, y el tiempo que pasa. Las acciones del mundo (`WORLD_ACTIONS`) solo las construye la aplicación desde los botones |
| `state.py` / `results.py` | Estado de entrada (`HeroState` con atributos, PV, iniciativa, dinero y objetos, y el equipo puesto, que se deduce de los objetos con `loadout_of`; `FoeState`; `Combatant`, que el motor deriva; `Surroundings`, lo que hay en el sitio: caminos y lo que vende la tienda) y resultados de salida |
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
| `/partidas/<id>/turno/<turno>/narrar/` | `game:turn_narrate` | (POST) Narrar un turno ya resuelto: la página lo pide sola y también es el botón «Reintentar narración» |
| `/partidas/<id>/accion/` | `game:world_action` | (POST) Acción de un botón del mundo: ir, comprar, vender, equiparse o quitarse algo. Vuelve a la página de la que venía (`next`, solo direcciones de este sitio) |
| `/partidas/<id>/tienda/<tienda>/` | `game:shop` | Tienda: lo que vende, lo que compraría y el dinero del héroe. 404 si la tienda no está donde está el héroe |
| `/partidas/<id>/habilidades/` | `game:hero_skills` | Repartir puntos de habilidad |
| `/partidas/<id>/atributos/` | `game:hero_attributes` | Repartir puntos de atributo |
| `/taller/` | `taller:home` | Taller del autor: lo que hay y lo pendiente de revisar. Solo con permisos (sección 10) |
| `/taller/lugares/` | `taller:place_list` | Árbol de lugares |
| `/taller/lugares/nuevo/` | `taller:place_create` | Crear un lugar (`?dentro=<clave>`: dentro de ese lugar) |
| `/taller/lugares/<clave>/` | `taller:place_edit` | Ficha del lugar: textos, imágenes, su zona en el mapa de fuera, vista previa, caminos (`#caminos`), lo de dentro y borrarlo (`#borrar`) |
| `/taller/lugares/<clave>/borrar/` | `taller:place_delete` | Borrar un lugar (POST), con sus caminos, si nada lo impide (`Place.delete_blockers`); vuelve a la ficha del lugar de fuera |
| `/taller/lugares/<clave>/caminos/nuevo/` | `taller:route_create` | Añadir un camino desde ese lugar (POST); con un error, vuelve a la ficha con él |
| `/taller/caminos/<id>/` | `taller:route_edit` | Cambiar los minutos de un camino (POST; `desde=<clave>` dice a qué ficha volver); `…/borrar/` (POST) lo quita |
| `/taller/imagenes/` | `taller:asset_list` | Biblioteca de imágenes (`?tipo=map`, `illustration`, `portrait` o `item`) |
| `/taller/imagenes/nueva/` | `taller:asset_create` | Subir una imagen |
| `/taller/imagenes/<id>/` | `taller:asset_edit` | Ficha de la imagen y dónde se usa; `…/borrar/` (POST) la borra si no se usa |
| `/taller/objetos/` | `taller:item_list` | Catálogo de objetos (`?tipo=weapon`, `armor`, `shield`, `gear`, `consumable` o `treasure`) |
| `/taller/objetos/nuevo/` | `taller:item_create` | Crear un objeto (`?tipo=`: con ese tipo elegido) |
| `/taller/objetos/<clave>/` | `taller:item_edit` | Ficha del objeto, dónde se vende y quién lo lleva; `…/borrar/` (POST) lo borra si nadie lo usa |
| `/taller/tiendas/` | `taller:shop_list` | Tiendas |
| `/taller/tiendas/nueva/` | `taller:shop_create` | Crear una tienda (`?lugar=<clave>`: en ese lugar) |
| `/taller/tiendas/<clave>/` | `taller:shop_edit` | Ficha de la tienda y lo que vende (`#articulos`); `…/borrar/` (POST) la cierra |
| `/taller/tiendas/<clave>/articulos/nuevo/` | `taller:article_create` | Poner un objeto a la venta en esa tienda (POST); con un error, vuelve a la ficha con él |
| `/taller/articulos/<id>/` | `taller:article_edit` | Cambiar el precio o las existencias de un artículo (POST); `…/borrar/` (POST) lo deja de vender |
| `/taller/escenarios/` | `taller:scenario_list` | Escenarios: dónde empieza cada uno, cuántas partidas son suyas y cuál es el de las partidas nuevas (avisa si no existe) |
| `/taller/escenarios/nuevo/` | `taller:scenario_create` | Crear un escenario (`?clave=villa_del_roble`: con la clave de las partidas nuevas, desde el aviso de que falta) |
| `/taller/escenarios/<clave>/` | `taller:scenario_edit` | Ficha del escenario: así empieza la partida y cuántas son suyas; `…/borrar/` (POST) lo borra si ninguna partida lo busca |
| `/taller/juego/` | `taller:game_status` | Juego: si el Maestro de Juego responde y tiene el modelo, sus plazas, las llamadas y los rechazos de las últimas 24 horas, las partidas en juego y las narraciones sin contar. Solo lee (sección 10) |
| `/licencia/` | `main:license` | Texto de la OGL 1.0a (enlazado desde el pie) |
| `/salud/` | `main:health` | Comprobación de salud: `{"status": "ok"}` (200) o qué falla (503). Sin sesión ni redirección a HTTPS, y sin pasar por la entrada |
| `/paso/` | `main:turnstile_pass` | (POST, con CSRF) La pantalla de carga manda el token de Turnstile; si Cloudflare lo confirma, da el paso (cookie). Responde JSON (sección 15) |
| `/admin/` | Admin de Django | Gestión interna |

## 3. Puesta en marcha desde cero

En Windows, desde la carpeta del proyecto y con Git Bash (en PowerShell, cambia `/` por `\` en las rutas).

```bash
# 1. Entorno virtual y dependencias (el entorno actual usa Python 3.14)
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
#    → si ya tenías el entorno, repite este paso al actualizar (psycopg, para PostgreSQL, es nuevo)
.venv/Scripts/python.exe -m pip install -r requirements-dev.txt   # opcional: Ruff, el linter de la CI

# 2. Configuración
cp .env.example .env
.venv/Scripts/python.exe -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
#    → pega el valor en DJANGO_SECRET_KEY dentro de .env
#    → para desarrollo pon DJANGO_DEBUG=True (si no, runserver no sirve el CSS)

# 3. Base de datos y administrador
.venv/Scripts/python.exe manage.py migrate
.venv/Scripts/python.exe manage.py createsuperuser
.venv/Scripts/python.exe manage.py seed_world_demo   # opcional: mundo de ejemplo (sección 10)
.venv/Scripts/python.exe manage.py seed_demo         # opcional: demo grande con cuentas y partidas (docs/demo.md)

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
| `OLLAMA_TIMEOUT` | Plazo **total** de cada operación del modelo (interpretar o narrar), en segundos: incluye el reintento sin modo «pensar» y la lectura de la respuesta | `30` |
| `OLLAMA_MAX_CONCURRENT` | Llamadas simultáneas al modelo, contando todos los procesos del servidor | `2` |
| `OLLAMA_QUEUE_WAIT` | Segundos que una acción espera una plaza libre antes de rechazarse sin efectos | `5` |
| `OLLAMA_MAX_PER_PLAYER` | Llamadas simultáneas al modelo de un mismo jugador, sumando sus partidas (0 = sin tope). **Provisional** | `1` |
| `OLLAMA_API_KEY` | Clave que se envía como `Authorization: Bearer …`, para un Ollama detrás de un proxy con autenticación. Nunca se registra | vacía |
| `GAME_TURNS_PER_MINUTE` | Acciones por jugador y minuto, sumando todas sus partidas (0 = sin límite) | `12` |
| `GAME_TURNS_PER_DAY` | Acciones por jugador en 24 horas (0 = sin límite) | `500` |
| `GAME_ACTIONS_PER_MINUTE`, `GAME_ACTIONS_PER_DAY` | Acciones de botón (moverse, comerciar, equiparse) por jugador y minuto, y en 24 horas (0 = sin límite). **Provisionales** | `30`, `1000` |
| `GAME_CAMPAIGNS_PER_DAY` | Partidas nuevas por jugador en 24 horas (0 = sin límite). **Provisional** | `10` |
| `DJANGO_LOG_LEVEL` | Nivel del registro de Django (`INFO`, `WARNING`…) | `WARNING` |

Tu `.env` actual: `DJANGO_DEBUG=True`, Maestro de Juego Ollama con `qwen3.5:9b` en tu servidor de la red local y `OLLAMA_TIMEOUT=60`, que desde la Etapa 6 es el plazo total de cada operación. Las variables nuevas de la Etapa 6 son opcionales: sin ellas valen los valores por defecto.

**Plazos y servidor web (S1).** Desde la página, cada petición hace como mucho una llamada al modelo: el envío interpreta y la narración llega en una segunda petición (sección 6). Una petición tarda, por tanto, como mucho `OLLAMA_QUEUE_WAIT + OLLAMA_TIMEOUT` (35 s con los valores por defecto) más lo que tarde la base de datos. El plazo del servidor web (`--timeout` del servidor de aplicaciones, `proxy_read_timeout` del proxy) tiene que ser mayor; 60 s es un buen valor con los de por defecto. Sin JS, el envío también narra y puede tardar el doble. `manage.py check` da el error `game.E005` si `OLLAMA_TIMEOUT + OLLAMA_QUEUE_WAIT` llega a los 5 minutos tras los que un turno se da por interrumpido, y `game.E001`–`E004` si algún valor es imposible.

**Conexión con Ollama.** Ollama no tiene autenticación: quien alcance su puerto puede usar el modelo, y también descargar o borrar modelos. Hoy va por HTTP a otra máquina de tu red local, lo que vale para desarrollo en casa. Antes de que juegue otra gente:

1. Lo más sencillo: el cortafuegos de la máquina de Ollama solo deja entrar al puerto 11434 desde el servidor de Django. O bien Ollama en la misma máquina (`http://localhost:11434`).
2. Si la conexión cruza una red que no controlas: Ollama detrás de un proxy inverso con HTTPS que exija un token, y en `.env` `OLLAMA_BASE_URL=https://…` y `OLLAMA_API_KEY=…`.

Con `DJANGO_DEBUG=False`, `manage.py check` avisa (`game.W001`) si Ollama va por HTTP a otra máquina, y siempre (`game.W002`) si la clave viajaría por HTTP. Una respuesta de más de 1 MB se corta, y la URL de Ollama sale solo de la configuración, nunca de lo que escribe el jugador.

**Lo que fija `settings.py` (sin variable de entorno)**

- **Orden de apps:** `main`, `accounts`, `world`, `game` van **antes** que allauth. Así nuestras plantillas sustituyen a las suyas.
- **Usuario:** `AUTH_USER_MODEL = 'accounts.User'`. Login por email, verificación obligatoria. El registro pide email, nombre de usuario y contraseña dos veces.
- **Redirecciones:** tras el login va a `/partidas/` y tras el logout a la portada.
- **Base de datos:** sin `DATABASE_URL`, SQLite en `db.sqlite3`, en modo `IMMEDIATE` con 20 s de espera: si dos pestañas escriben a la vez, la segunda espera en vez de fallar con «database is locked». Con `DATABASE_URL=postgres://…`, PostgreSQL (sección 15).
- **Caché:** propia de cada proceso; con `DJANGO_CACHE=db`, compartida en una tabla (sección 15).
- **Registro (`LOGGING`):** todo sale por la consola de `runserver`, también con DEBUG desactivado. `game` y `narrator` registran desde INFO (turnos rechazados por error interno, fallos del Maestro de Juego); Django desde `DJANGO_LOG_LEVEL`. En las pruebas la consola calla.
- **Email:** sin `DJANGO_EMAIL_HOST`, los correos se imprimen en la consola; con él, SMTP (sección 15). Django 6.1 lo configura con `MAILERS`: los ajustes antiguos `EMAIL_*` están prohibidos junto a él.
- **Seguridad HTTPS y tamaño de petición:** todo desactivado salvo con `DJANGO_HTTPS=True` (sección 15). Una petición de más de 6 MB se rechaza con 413 antes de leerla (`main.middleware.RequestSizeLimitMiddleware`).
- **La entrada (Turnstile):** `main.middleware.TurnstileGateMiddleware` va justo después del de idioma (la pantalla de carga sale en el idioma del visitante) y después del de CSRF (lleva su token). Sin `TURNSTILE_SITE_KEY` y `TURNSTILE_SECRET_KEY` no hace nada; con una sola, Django no arranca (sección 15).
- **Idioma:** español e inglés (`LANGUAGES`). Los textos se escriben en español (`LANGUAGE_CODE = 'es'`). Manda el idioma del perfil; sin sesión, el selector o el navegador; si no, inglés (`LANGUAGE_FALLBACK = 'en'`). El middleware de idioma va **después** de `AuthenticationMiddleware` porque necesita al usuario. Detalle en la sección 14.
- **Registro:** `ACCOUNT_ADAPTER = 'accounts.adapter.AccountAdapter'` guarda en el usuario el idioma con el que veía la web.
- **Archivos subidos:** las fotos de perfil en `media/avatars/` y las imágenes del mundo (mapas e ilustraciones) en `media/mundo/` (`MEDIA_ROOT`, fuera de Git). En desarrollo las sirve `runserver` (solo con `DEBUG=True`); en producción tendrá que servirlas el servidor web.
- **Hora:** UTC.
- **Estáticos:** `static/` en desarrollo; `collectstatic` los copia a `staticfiles/` para desplegar.
- **Pruebas:** `manage.py test` usa su propio módulo, `_core/settings_test.py` (lo elige `manage.py`; S14). Parte de los normales y cambia solo esto: Maestro de Juego falso y una URL de Ollama que no resuelve, para que **las pruebas nunca llamen a Ollama** aunque `.env` lo configure; hasher de contraseñas rápido; sin clave de Ollama ni límites de acciones (las pruebas que los usan los activan con `override_settings`); SQLite salvo con `TEST_DATABASE_URL`; caché local; almacenamiento de estáticos sin manifiesto (`StaticFilesStorage`, porque no se ejecuta `collectstatic`); idioma por defecto español (`LANGUAGE_FALLBACK = 'es'`, porque las pruebas no envían cabecera de idioma; `main/test_i18n.py` prueba el inglés); sin Turnstile aunque `.env` tenga sus claves (`main/test_turnstile.py` lo activa con `override_settings` y simula a Cloudflare); y la consola calla. Si no hay `DJANGO_SECRET_KEY`, usa una de pruebas.

## 5. Qué puede hacer hoy un jugador

1. Elegir idioma en la cabecera si hace falta (ES / EN), registrarse, confirmar el email e iniciar sesión. La cuenta se crea con el idioma con el que se veía la web.
2. Crear una partida. Elige nombre (solo letras, espacios, guiones y apóstrofos, hasta 40), raza y clase, y el atributo racial si su raza lo pide (humano, elfo, semielfo). El servidor tira los atributos (4d6 sin el menor, el mayor al atributo principal de la clase), los PV (FUE + 1d6) y el dinero (2d10 mo), y da el pack de inicio de la clase con su equipo puesto. La partida empieza en el lugar de inicio de su escenario, si existe (sección 10, `seed_world_demo`).
3. Jugar en la pantalla de partida, con cinco secciones (en móvil, pestañas en la barra inferior; en pantallas de 1200 px o más, tres columnas: Héroe y Bolsa, Chat, Mundo y Diario):
   - **Chat:** escena con el nombre y la ilustración del lugar donde está el héroe, el turno y el día y la hora de juego encima (se puede plegar y la preferencia se recuerda), conversación con el Maestro de Juego, tiradas con los dados reales y cuadro de acción con ideas rápidas («Huir» en combate, «Descansar» fuera de él).
   - **Héroe:** atributos y bonos, PX, PV, maná (solo magos y clérigos), CA, ataque, daño, equipo y habilidades, con un aviso cuando hay puntos de atributo o de habilidad por repartir.
   - **Mundo:** el lugar actual con su mapa (entero, o el recorte de su zona en el mapa de fuera) y su descripción, los **caminos** con su duración y un botón «Ir», las **tiendas** del lugar con el botón «Entrar», y los enemigos a la vista. En combate, los enemigos van primero y numerados («Lobo 1», «Lobo 2») con un botón de ataque para cada uno, y los botones «Ir» se desactivan.
   - **Bolsa:** el dinero y lo que lleva, con un botón para equiparse o quitarse cada arma, armadura o escudo.
   - **Diario:** turnos jugados, enemigos derrotados y crónica de hechos notables.
   - **Tienda** (página propia): lo que queda a la venta en esta partida, con cantidad y «Comprar» (desactivado si no llega el dinero o no quedan), y, si la tienda compra, lo que le pagaría por cada cosa que lleva, con «Vender».
4. Repartir los 4 puntos de habilidad iniciales en `/partidas/<id>/habilidades/` y, al llegar a los niveles 3, 6, 9…, los puntos de atributo en `/partidas/<id>/atributos/` (+1 por punto; cambian ataque, CA, habilidades y maná, pero no los PV máximos).
5. Escribir acciones libres:
   - **Prueba de habilidad**, por ejemplo «busco huellas»: el motor tira 2d10 + bono contra 15, o contra 20 si el Maestro de Juego ve la tarea claramente difícil. El modelo nunca puede bajarla.
   - **Atacar** a un enemigo visible: una ronda de combate. Al empezar el combate se tira la iniciativa (2d10 + DES) y se mantiene hasta el final; en cada ronda actúan todos por orden y cada enemigo en pie ataca al héroe. Con varios enemigos iguales se distinguen por su número («Lobo 2»): si la acción no dice a cuál («ataco al lobo»), el Maestro de Juego pregunta en vez de elegir. Vale el número, un ordinal («el segundo lobo») o el botón de ataque de cada enemigo.
   - **Huir** de un combate: Atletismo contra 15. Si sale bien, escapa sin daño y los enemigos desaparecen de la escena sin dar PX; si falla, pierde la ronda y le atacan todos.
   - **Descansar** sin enemigos a la vista: recupera todos los PV y el maná.
   - **Conversar**: no tiene efecto mecánico ni gasta tiempo, tampoco en combate.
   - Si la acción es ambigua o imposible, el Maestro de Juego hace una **pregunta de aclaración**.
    Si una acción se rechaza (o falla el envío), el texto vuelve al cuadro de acción para corregirlo.
   Los turnos se envían sin recargar la página: el resultado de los dados aparece enseguida con «El Maestro de Juego está narrando…» y la narración llega después, sin hacer nada. Sin JS, o si falla el envío, se usa el formulario normal y la respuesta llega completa.
   Hay un límite de acciones por jugador (por defecto 12 por minuto y 500 al día, sumando todas sus partidas).
6. Si cae a 0 PV o menos, solo puede «Intentar estabilizarse»: prueba de Sanación/Hierbas contra 10. Con éxito vuelve con 1 PV; si falla pierde 1 PV. A −10 muere.
   Cada acción hace pasar su tiempo de juego (provisional): una ronda de combate, 6 s; una prueba fuera de combate, 10 min; descansar, 8 h; conversar o aclarar, nada. La partida empieza el día 1 a las 8:00.

7. Jugar en español o en inglés (sección 14). El idioma del perfil manda en la web y en el Maestro de Juego: se puede escribir en cualquiera de los dos y siempre responde en el elegido.
8. Ver su **perfil** (`/perfil/`, desde su nombre en la cabecera): retrato, KPI (aventuras, turnos, enemigos derrotados, nivel más alto, pruebas superadas, acierto en combate, veces al borde de la muerte, clase favorita) y aventuras recientes. En **Ajustes** cambia la foto y el idioma.

9. **Moverse, comerciar y cambiarse de equipo** con los botones de Mundo, Bolsa y la tienda. Sin enemigos en pie:
   - **Ir** a un lugar cuesta el tiempo del camino.
   - **Comprar o vender** cuesta 5 minutos de juego; el comerciante paga la mitad del valor.
   - **Equiparse o quitarse algo** cuesta 1 minuto, con las armaduras y escudos que permite su clase.

   Cada botón crea un turno que se ve en el chat («Ir a…», «Comprar Cuerda (10 m) ×2») con su resultado, sin pasar por el modelo. Escribir «voy a la posada» todavía no mueve al héroe: el Maestro de Juego no puede proponer estas acciones (roadmap, Etapa 4b). Lo toma como una charla y el narrador cuenta que el héroe sigue donde está y qué caminos salen de allí.

**El mundo es todavía de ejemplo.** Hay lugares, caminos, objetos y tiendas, pero no NPC ni misiones, y los enemigos no aparecen solos: para probar combates se añaden a mano con `spawn_foe` (sección 10).

## 6. Cómo funciona un turno por dentro

Todo ocurre en `game/services.py → submit_turn`:

1. **Validación del texto:** no puede estar vacío ni superar 500 caracteres.
2. **Reenvío:** si ya hay un turno con ese identificador de petición, se devuelve tal cual (no cuenta para el límite).
3. **Límite por jugador** (`game/limits.py → turn_limit_reason`): se cuentan sus turnos de todas sus partidas en el último minuto y en las últimas 24 horas, también los rechazados, para frenar un envío en bucle. Si se pasa, no se crea turno: sale «Vas demasiado rápido…» o «Has llegado al límite de N acciones en 24 horas…» y el texto vuelve al cuadro de acción.
4. **Reclamar la petición:** se crea un `Turn` en estado `received`, único por partida e identificador de petición (`request_id`). Si la misma petición llega dos veces se devuelve el turno ya existente, sin repetir efectos. El mismo identificador con otro texto da error.
5. **Comprobaciones previas, sin gastar el modelo:** se rechaza el turno si la `revision` ya no es la que veía el jugador, si el héroe ha muerto, si la partida ya tiene otro turno en curso («Ya hay una acción en curso…») o si sus datos no los admite el motor (`check_state`: por ejemplo, un objeto puesto que ya no se puede llevar o un enemigo cuyo daño no son dados), con «Los datos de esta partida no son válidos…» y el detalle en el registro (E3). Antes, los turnos `received` de más de 5 minutos (`STUCK_AFTER`) se dan por interrumpidos y se rechazan, para que ninguno bloquee la partida; también se hace al abrirla.
6. **Interpretar**, sin bloquear la base de datos y con una **plaza del modelo** (`model_slot`): hay `OLLAMA_MAX_CONCURRENT` plazas, se reservan con una sola sentencia `UPDATE` sobre `ModelSlot` (así el tope vale entre procesos) y se devuelven al terminar, también si falla. Un jugador no ocupa más de `OLLAMA_MAX_PER_PLAYER` plazas a la vez, aunque juegue en varias partidas: cada plaza guarda de quién es (`ModelSlot.player`) y la reserva bloquea al jugador un instante para que dos peticiones suyas no cuenten a la vez (B7). Si no hay plaza en `OLLAMA_QUEUE_WAIT` segundos, el turno se rechaza sin efectos con «El Maestro de Juego está atendiendo otras partidas…», o con «El Maestro de Juego aún está con tu acción anterior…» si lo que falta es una plaza suya. Una plaza de un proceso caído caduca sola. El Maestro de Juego falso no usa plazas. El Maestro de Juego propone una intención (`converse`, `skill_check`, `attack`, `flee`, `rest`, `clarify`) y el motor la valida al construirla (`validate_intent`), que además fija la dificultad de las pruebas (15, o 20 si el modelo la sube). Si la respuesta es inutilizable, se convierte en una aclaración. Si el Maestro de Juego **no está disponible** (Ollama apagado, sin red, error HTTP), el turno se rechaza con «El Maestro de Juego no está disponible ahora mismo…» y el texto vuelve al cuadro de acción. Si el héroe está moribundo no se interpreta nada: la acción es siempre `stabilize`. El intérprete recibe el nombre del héroe, los enemigos a la vista, las habilidades y las **3 últimas acciones escritas** de la partida con la intención que salió de cada una (`RECENT_TURNS`, `_last_turns`), para entender «otra vez» o la respuesta a una aclaración («al segundo»). Las de los botones no cuentan.
7. **Objetivo ambiguo** (`_check_target`): si hay varios enemigos con el mismo nombre y el texto no dice a cuál (ni su número, «lobo 2»; ni un ordinal, «el segundo lobo»; ni su referencia, `lobo_2`), la intención se cambia por la pregunta «¿A cuál atacas? Di su número…», sin efectos, aunque el modelo hubiera elegido uno. También si el modelo elige uno distinto del que dice el jugador. El objetivo lo decide el jugador, no el modelo (S7).
8. **Resolver**, en una transacción corta con la partida y el héroe bloqueados. Si la `revision` cambió mientras tanto, el turno se **rechaza** (`rejected`). Si no, el motor resuelve con dados reales (las acciones van por una tabla explícita; una desconocida es un error, nunca un ataque) y se guardan enemigos, eventos y **solo los campos del héroe que cambian**, para no pisar un reparto de habilidades simultáneo. También se guarda la iniciativa del héroe y de cada enemigo mientras dura el combate (vuelve a vacía cuando acaba). Los enemigos derrotados y los que se quedan atrás al huir pasan a inactivos. El tiempo de la acción se suma a `Campaign.elapsed_seconds`. La `revision` sube solo si cambió el estado. El turno pasa a `pending_narration`. Si algo falla dentro (un error del motor o cualquier excepción), se deshace todo y el turno se rechaza sin efectos.
9. **Narrar**, ya fuera de la transacción y en otra petición cuando el envío viene de la página:
   - Desde la página (cabecera `X-Requested-With: fetch`), el envío termina al resolver y devuelve la pantalla con el resultado y «El Maestro de Juego está narrando…». La página pide la narración sola (vista `turn_narrate`) y, si otra petición la está haciendo, consulta la pantalla cada 2,5 s hasta que llega (40 veces como mucho, contando también las consultas que fallan por la red o el servidor). Así ninguna petición espera dos llamadas al modelo.
   - Sin JS, se narra en el mismo envío (`submit_turn(..., narrate=True)`).
   - Antes de llamar al modelo, `narrate_turn` **reserva el turno** (`Turn.narration_started_at`) con una sola sentencia: si dos pestañas lo piden a la vez, solo una llama al modelo. La reserva caduca a los `OLLAMA_TIMEOUT + OLLAMA_QUEUE_WAIT + 15` s (proceso caído) y entonces se puede volver a pedir. Si la reserva ya no es suya al terminar, no pisa nada.
   - También usa una plaza del modelo. Si falla (o no hay plaza), el turno sigue en `pending_narration` con el resultado mecánico confirmado y visible, suma un intento (`narration_attempts`) y el chat ofrece **«Reintentar narración»**. Solo se avisa arriba si falla un reintento. Tras `MAX_NARRATION_ATTEMPTS` (5, provisional) intentos fallidos, el siguiente ya no llama al modelo: el turno se completa con los hechos tal cual (B7).
   - Las aclaraciones no pasan por el modelo: se muestran tal cual y el turno se completa al momento.
   - **Qué recibe el narrador** (`NarrationContext`): los hechos confirmados del turno y la **escena** tal como queda después (`_scene` → `SceneContext`, prompts `v8`):
     - el lugar y el de fuera, en el idioma del jugador;
     - la descripción del lugar tal como la escribió el autor;
     - los caminos que salen de allí, los comerciantes del lugar y los enemigos a la vista;
     - los 3 últimos turnos ya contados (lo que hizo el jugador y lo que se le contó), solo para dar continuidad.

     Todo sale del mundo o de la partida: el narrador no recibe nada que el héroe no pueda ver. Si no hay hechos (una charla o una pregunta), responde desde la escena; antes recibía «No ocurre nada que cambie la situación» y lo repetía a cada pregunta. Una partida sin lugar (mundo sin cargar) no tiene escena: carga el mundo y la partida se coloca en el inicio de su escenario al abrirla (`ensure_place`).

Estados de `Turn`: `received` → `rejected`, o bien `received` → `pending_narration` → `complete`. Ningún turno se queda en `received`: o se rechaza o caduca a los 5 minutos.

Con la narración pendiente, `Turn.narration_state` dice qué muestra el chat: `queued` (aún no se ha pedido: la página la pide sola), `running` (alguien la está pidiendo: la página espera) o `failed` (falló: botón «Reintentar narración»).

**Acciones del mundo (botones).** Ir, comprar, vender, equiparse y quitarse algo no pasan por `submit_turn`, sino por `submit_action` (vista `world_action`):

1. El formulario (`WorldActionForm`) construye la intención (`move`, `buy`, `sell`, `equip`, `unequip`) a partir de claves: el lugar, el objeto, la tienda y la cantidad. Solo se aceptan esas cinco acciones (`WORLD_ACTIONS`).
2. El turno se guarda con `source = action` y con un texto como «Ir a Bosque cercano» o «Comprar Cuerda (10 m) ×2» (`action_label`). Ese texto es el que se ve en el chat como lo que hace el jugador.
3. Las garantías son las mismas que las de un turno escrito:
   - Idempotencia por `request_id`: un doble clic no compra dos veces.
   - Revisión vigente.
   - Comprobaciones previas.
   - Una sola transacción con la partida y el héroe bloqueados.
4. Antes de resolver, `surroundings` le da al motor solo lo que hay en el sitio: los caminos que salen del lugar, o lo que vende **esa** tienda si está aquí, con las existencias que le quedan en esta partida. `apply_world_outcome` guarda el dinero, el inventario (con lo que lleva puesto), el lugar y las compras.
5. No se llama al modelo. La narración son las frases de hechos («Aria compra Cuerda (10 m) ×2 por 2 mo.») y, al llegar a un lugar, su descripción. El turno queda completo al momento. No ocupa plazas del modelo y no cuenta para el límite de acciones escritas: tiene el suyo, `GAME_ACTIONS_PER_MINUTE` y `GAME_ACTIONS_PER_DAY` (B7), porque cada acción deja un turno. Un doble clic (mismo `request_id`) no cuenta.

El intérprete no puede proponer estas acciones: `validate_intent` las rechaza (S7). Si un día se pueden escribir, el intérprete tendrá que elegir entre los lugares y objetos visibles, como hace con los enemigos.

## 7. El Maestro de Juego (falso y Ollama)

| | Falso (`narrator/fake.py`) | Ollama (`narrator/ollama.py`) |
|---|---|---|
| Interpreta | Palabras clave en español e inglés («ataco», «attack», «busco», «search», «huyo», «flee», «descanso», «rest»…); si el texto nombra la referencia de un enemigo (`lobo_2`), ataca a ese | Modelo con salida JSON forzada por esquema |
| Narra | Frases fijas con los hechos, en el idioma de la partida. Sin hechos, dónde está el héroe: el lugar, su descripción y los caminos | Modelo, a partir de los hechos confirmados y la escena (sección 6, paso 9), en el idioma de la partida |
| Necesita servidor | No | Sí |
| Uso | Pruebas y desarrollo sin IA | Juego real |

**Cambiar entre ellos:** variable `GAME_MASTER` en `.env`, y reiniciar `runserver`.

**Comprobar que Ollama responde:** Taller → Juego (`/taller/juego/`) lo dice sin entrar al servidor: si responde, si tiene el modelo y si lo tiene cargado (sección 10). Lo hace `OllamaGameMaster.check()`, una petición corta de solo lectura (`/api/tags` y `/api/ps`, 3 s como mucho) que devuelve un `ServiceCheck` con un código de problema (`unreachable`, `http`, `bad_response`, `model_missing`), nunca la dirección. Desde el servidor:

```bash
curl http://<servidor>:11434/api/tags      # lista los modelos instalados
curl http://<servidor>:11434/api/ps        # los que tiene cargados ahora
```

**Elegir o cambiar de modelo:** antes de cambiar `OLLAMA_MODEL`, pasa el banco de pruebas (`narrator/benchmark_cases.py`): 42 acciones fijas, 29 en español y 13 en inglés (válidas, ambiguas, imposibles, un lobo concreto entre dos, huidas, una dificultad inventada, intentos de inyección y, desde `v8`, preguntar dónde está, moverse o comprar escribiendo, hacerse daño, «otra vez» y responder a una aclaración), y 14 narraciones, 4 en inglés, varias con escena. Una narración con cifras que no están en los hechos ni en la escena se marca con ⚠ («sustituida por los hechos»): es lo que vería el jugador. Las demás se comprueban con `narration_problems`: que salgan las cifras que deben (daño, experiencia, nivel), que no recite tiradas, dificultades ni CA, que no hable del sistema («sistema», «normas», «tirada», «system», «roll»…) y, en algunos casos, palabras que no deben salir. Lee también las que salen con ✓: que no inventen personajes, encargos ni caminos no lo comprueba ninguna regla.

```bash
PYTHONIOENCODING=utf8 .venv/Scripts/python.exe manage.py benchmark_gm qwen3.5:9b --url http://<servidor>:11434
# varios modelos a la vez:  ... benchmark_gm modelo_a modelo_b --url ...
# solo interpretación:      ... --no-narrate
```

Resultado con `v8` (10-dic-2026, `qwen3.5:9b`): 126/126 intenciones válidas y correctas con `--repeat 3` (0,72 s de media, máximo 1,34 s), también los casos nuevos. En narración, 14/14 fieles a los hechos y 12/14 sin avisos, a unos 1,6-2,6 s cada una (la escena alarga el mensaje). Lo que queda:

- En la subida de nivel aún escribe a veces las cifras con letras («tres puntos de experiencia»). Los valores son los buenos, pero la comprobación de cifras no lo ve.
- La gente del lugar reacciona pero apenas conversa: lo más que permite el prompt sin dar ni aceptar nada (roadmap, decisión 11).
- A veces se le escapa la segunda persona («tu espíritu»).

Lección de esa pasada: la primera versión de `v8` juntaba en una frase «no menciones tiradas» con «escribe las cifras con números», y el modelo dejó de escribir cifras («siete puntos de daño»). Separadas en dos reglas, vuelve a escribirlas. Al repetir tu chat de la posada (turnos 25-29 de la partida de prueba), prohibir sin más que la gente diera nada hacía que el modelo recitara la prohibición («nadie le entrega nada»); dejarla hablar sin límite hacía que el mozo sirviera una cerveza y se guardara el oro sin que el motor moviera nada. La regla final dice lo que sí pueden hacer y pide contar lo que pasa, no lo que no pasa.

Pasada anterior (9-dic-2026, prompts `v7`, `qwen3.5:9b`, `--repeat 3`): 99/99 intenciones válidas y correctas, en español y en inglés, con 0,74 s de media por interpretación (máximo 1,35 s). En narración, 7/7 fieles a los hechos y con todas las cifras escritas con números, unos 1,1-1,7 s cada una (con `v6`, 2 de 5 las escribían con letras).

Lección de esa pasada: una primera versión de `v7` decía en la línea de `attack` que, con varios enemigos posibles, se usara `clarify`. El modelo respondía `attack` con `"target_id": "clarify"` (0/6 en el caso ambiguo y peor en «ataque sin enemigos»). Se quitó: la pregunta «¿A cuál atacas?» la garantiza el servicio (sección 6, paso 7), no el prompt. Si una frase nueva del prompt hace bajar el banco, esa es la primera sospechosa.

**Prompts:** viven en `narrator/ollama.py`: `INTERPRET_SYSTEM` y `NARRATE_SYSTEM` en español, `INTERPRET_SYSTEM_EN` y `NARRATE_SYSTEM_EN` en inglés, y las etiquetas de los mensajes en `PROMPTS`. Se elige según `language` del contexto, que es el idioma del perfil del jugador. Los prompts piden entender la acción en cualquier idioma y responder (narración y aclaraciones) siempre en el del jugador. Versión actual: `v8` (10-dic): el narrador recibe la escena y los últimos turnos y, sin hechos, responde desde la escena; no recita tiradas ni dificultades (el jugador ya ve los dados); nunca habla del juego, del sistema ni de normas; si el héroe intenta hacerse daño a sí mismo, no llega a hacerlo (provisional, roadmap, decisión 10); y la gente que es normal encontrar en el lugar (quien sirve en una posada, los clientes) habla y reacciona, pero servir, vender, cobrar o regalar solo pasa si está en los hechos, y nadie da nombres, rumores, encargos ni precios (provisional hasta que haya NPC, roadmap, decisión 11). El intérprete ve sus acciones anteriores y toma como charla mirar alrededor, moverse o comerciar escribiendo y hacerse daño. `v7` trajo el texto del jugador y el nombre del héroe como cadenas JSON y las cifras siempre con números; `v6`, `flee` y la dificultad 15 o 20. Si los cambias, cambia los dos idiomas, sube `PROMPT_VERSION` y vuelve a pasar el banco de pruebas.

**Frases de hechos:** `narrator/facts.py` las tiene en los dos idiomas (`_TEXTS`). Los nombres de enemigos y habilidades llegan ya traducidos desde `game/services.py`.

**Cuando falla:** `narrator/base.py` distingue `GameMasterUnavailable` (no se pudo hablar con el modelo: red, plazo agotado, error HTTP) de `GameMasterError` (respondió algo inutilizable: JSON roto, fuera del esquema, respuesta demasiado grande). Lo primero rechaza el turno sin efectos para que el jugador lo repita; lo segundo pide reformular con una aclaración. Sin plaza libre para llamar al modelo (`ModelBusy`, `game/limits.py`) también se rechaza sin efectos.

**Defensas del adaptador Ollama (Etapa 6):**

- **Plazo total (S1):** `OLLAMA_TIMEOUT` cuenta desde que empieza la operación. El reintento sin modo «pensar» usa lo que quede. La respuesta se lee con `read1`, que devuelve lo que haya llegado sin esperar a llenar el trozo, y antes de cada lectura el socket solo espera lo que quede del plazo: una respuesta que llega a gotas tampoco lo alarga (B5).
- **Esquema completo (S12):** la intención se valida contra todo el esquema (`schema_errors`: campos desconocidos, tipos, valores permitidos, longitudes) antes de normalizarla. Lo que no lo cumple es un `GameMasterError` y acaba en aclaración.
- **Texto como dato (S7):** el texto del jugador y el nombre del héroe van al modelo como cadenas JSON escapadas (`as_data`): unas comillas o un salto de línea no pueden cerrar el dato ni añadir reglas. Igual los nombres y la descripción de la escena y los textos de turnos anteriores, que además se recortan por una frase (`MAX_DESCRIPTION_LEN`, 800 caracteres; `MAX_RECENT_LEN`, 300) para que quepan en `num_ctx`. Además, el nombre del héroe solo admite letras y separadores (`NewCampaignForm.clean_name`).
- **Comprobación de hechos (S7):** si la narración tiene alguna cifra que no está en los hechos confirmados (ni en el nombre del héroe ni en la escena: «3 mesas» si lo escribió el autor), se descarta y el jugador ve los hechos tal cual, con las frases del Maestro de Juego falso (en una charla, dónde está el héroe). Las cifras de turnos anteriores no cuentan: repetir «7 de daño» sería contar otra vez un daño ya hecho. La traza queda como fallo con «cifras no confirmadas». Límite conocido: una cifra escrita con letras («doce») no se detecta; el prompt pide escribirlas con números.
- **Aclaraciones del intérprete (B8):** la pregunta de `clarify` se muestra tal cual, así que pasa una comprobación parecida (`invented_numbers_in_question`): solo puede llevar cifras que estén en el texto del jugador, en el nombre del héroe o en los enemigos visibles («¿Al lobo 2?»). Si trae otras («Encuentras 50 mo, ¿qué haces?»), la traza queda como fallo y el jugador ve la aclaración genérica «No he entendido bien la acción…».

**Trazas:** cada llamada al modelo queda en `AIInvocation`, visible en el admin, con tipo, modelo, versión de prompt, milisegundos y si fue bien o mal. No se guardan prompts ni respuestas completas, ni la clave de Ollama.

## 8. Recetas: dónde tocar para cambiar algo

Después de cualquier cambio, pasa las pruebas (sección 9). Si cambias una regla, actualiza también `docs/reglas_aventuras_epicas.md`.

| Quiero… | Dónde | Ojo con |
|---|---|---|
| Cambiar un número del reglamento (PX por nivel, crítico, daño mínimo, dificultad de huir…) | `engine/ruleset.py` → `Ruleset` | Es la única fuente: `Ruleset` valida sus valores al crearse. Pruebas en `engine/tests/test_combat.py` |
| Cambiar cuánto dura cada acción o la hora de inicio | `engine/ruleset.py` (`round_seconds`, `skill_check_seconds`, `rest_seconds`) y `game/templatetags/game_ui.py` (`START_OF_ADVENTURE`) | Provisional hasta diseñar la jornada |
| Cambiar una fórmula (CA, maná, daño…) | `engine/character.py` | Pruebas en `engine/tests/test_character.py` |
| Añadir un monstruo | `engine/bestiary.py` → `MONSTERS` (con su `initiative_bonus` si lo tiene) | Después: `tools/i18n.py update`, traduce su nombre en el `.po` y `compile`; luego `manage.py spawn_foe <partida> <clave>` |
| Añadir un tipo de arma, armadura o escudo **del reglamento** (una mecánica nueva) | `engine/catalog.py` | El desplegable de mecánica de `world.Item` sale del catálogo: ejecuta `makemigrations`. Traduce el nombre (sección 14). Después, créale un objeto en el taller para que se pueda tener |
| Añadir un objeto (una «Espada élfica», una poción, una gema) | Taller → Objetos → «Nuevo objeto» (también en Admin → Mundo → Objetos) | Sin código. Si es arma, armadura o escudo, elige su «mecánica del manual». Nombre en los dos idiomas, valor en mo, mp y mc (en el admin, todo en mc). Una vez que alguien lo lleve puesto ya no se le cambian el tipo ni la base; a los de los packs de inicio, tampoco la clave ([docs/mundo.md §6](mundo.md#6-objetos-inventario-y-equipo)) |
| Cambiar un precio | Taller → la ficha del objeto (valor) o la de la tienda → «A la venta» → «Cambiar» (precio en esa tienda). También en el admin | El precio de la tienda manda; vacío, el valor del objeto. Lo que paga al comprar es el 50 % del **valor**, y ninguna tienda puede cobrar menos que eso: el taller y el admin lo impiden ([docs/mundo.md §7](mundo.md#7-tiendas-y-dinero)) |
| Crear un lugar o marcar su zona en un mapa | Taller → Lugares (`/taller/lugares/`): la zona se dibuja arrastrando sobre el mapa del lugar de fuera | Paso a paso en [docs/mundo.md §10](mundo.md#10-receta-construir-la-península). En el taller la clave se fija al crear el lugar; en el admin se puede cambiar, pero no lo hagas si ya hay partidas allí |
| Unir dos lugares con un camino | Taller → la ficha de uno de los dos → «Caminos» → «Camino nuevo» | Se recorre en los dos sentidos y se ve desde las dos fichas. No hace falta (ni se puede) entre un lugar y el de fuera: para eso están sus «minutos para entrar o salir». Al quitar el último camino de un sitio, el taller avisa de que se queda sin salida. También en el admin (Lugares o Caminos), con las mismas reglas |
| Dar acceso al taller a alguien | Admin → Grupos: un grupo con permisos de `world` (ver y cambiar lugares e imágenes, añadir y borrar lugares, añadir y borrar imágenes; añadir, cambiar y borrar caminos; y ver, añadir, cambiar y borrar objetos, tiendas, artículos de tienda y escenarios) y la cuenta en ese grupo | No hace falta que sea del equipo (`is_staff`). Quién puede qué se decide solo en `taller/access.py` (sección 10) |
| Dejar a alguien vigilar el juego sin tocar el mundo | Admin → Grupos: un grupo con «Can view campaign» (`game.view_campaign`) y, si debe ver más, «Can view ai invocation» y «Can view turn» | Entra en Taller → Juego, que solo lee. No ve nada del mundo ni datos de los jugadores |
| Crear una tienda | Taller → la ficha de su lugar → «Tienda aquí» (o Taller → Tiendas → «Nueva tienda»; también en el admin) | En un lugar concreto, no en una región ni en un reino; «Compra objetos al jugador» decide si se puede vender en ella. Lo que vende se añade después en su panel «A la venta». Existencias vacías: sin límite |
| Crear un escenario o cambiar dónde empieza | Taller → Escenarios (también en el admin) | Solo en un lugar concreto. Cambiar el lugar de inicio vale para las partidas nuevas y las que aún no tenían lugar; las ya empezadas no se mueven. Las partidas nuevas son del escenario `villa_del_roble` (`Campaign.scenario`): si no existe, la portada del taller lo avisa |
| Borrar un lugar | Taller → su ficha → «Borrar el lugar» | Se van con él sus caminos. Antes hay que quitar lo de dentro, sus tiendas, el escenario que empiece en él y las partidas que estén allí, y no deja sin salida otro lugar con partidas: la ficha dice qué lo impide |
| Cambiar cuánto paga un comerciante, el dinero inicial o el tope por compra | `engine/ruleset.py` (`sell_percent`, `starting_gold`, `max_quantity`) | Pruebas en `engine/tests/test_world_actions.py` |
| Cambiar cuánto tarda comerciar o equiparse | `engine/ruleset.py` (`trade_seconds`, `equip_seconds`) | Moverse tarda lo que diga el camino o `entry_minutes` del lugar |
| Añadir una habilidad | `engine/catalog.py` → `SKILLS` | El esquema de Ollama se actualiza solo; añade palabras clave en los dos idiomas en `narrator/fake.py`, un caso en `narrator/benchmark_cases.py` y traduce el nombre (sección 14) |
| Cambiar lo que lleva una clase al empezar | `engine/catalog.py` → `STARTER_PACKS` y `COMMON_PACK` (qué lleva) y `STARTER_KITS` (qué lleva puesto, que debe salir de su pack) | Solo afecta a héroes nuevos. Los objetos se nombran por su clave del catálogo; una prueba comprueba que existen (`world/tests.py`) |
| Añadir una acción nueva (p. ej. lanzar un hechizo) | `engine/actions.py` (esquema y resolución), `narrator/` (prompts y frases de hecho en los dos idiomas, versión falsa), plantilla `_turn_events.html` | Cada `ActionError` lleva un código; su texto traducido va en `ACTION_ERROR_TEXTS` (`game/services.py`). Sube `PROMPT_VERSION` y pasa el banco de pruebas |
| Cambiar el texto de las pantallas | `game/templates/game/…` y `main/templates/main/…` | Todo texto va dentro de `{% translate %}` o `{% blocktranslate %}`; después, `tools/i18n.py update`, traducir y `compile` (sección 14) |
| Añadir un texto que use el JS | `main/js_strings.py` y `t('clave')` de `static/js/core/i18n.js` | Nunca escribas textos visibles directamente en el JS |
| Añadir un KPI al perfil | `accounts/stats.py` (`PlayerStats` y `player_stats`) y `accounts/templates/accounts/profile.html` | Se calculan con los eventos de los turnos; pruebas en `accounts/test_profile.py` |
| Cambiar los límites de uso (acciones escritas y de botón, partidas nuevas, llamadas simultáneas en total y por jugador, plazos) | `.env` (sección 4); la lógica, en `game/limits.py` | Comprueba con `manage.py check`: el plazo más la espera deben caber en el del servidor web |
| Cambiar los límites de las imágenes subidas (tamaño, formatos, píxeles) | `main/images.py` (para todas); el tamaño final, `accounts/avatars.py` (foto, 256 px) y `world/images.py` (mundo, `MAX_SIDE`) | Siempre se recodifica a WebP: así no se guardan metadatos ni otros tipos de archivo. El límite de la petición (`DJANGO_MAX_REQUEST_BYTES`) tiene que seguir por encima |
| Cambiar colores, tipografías o texturas | `static/css/base/variables.css` | Es la única fuente de tokens; el resto de CSS los usa |
| Cambiar estilos de una pieza | `static/css/<capa>/<pieza>.css` (sección 13) | Cada página carga solo su CSS en `{% block css %}` |
| Añadir o cambiar un icono | `main/templates/main/partials/_icons.html` | Se usa con `{% load ui %}{% icon 'nombre' %}`; trazo de 24×24 |
| Cambiar la imagen o el mapa de un lugar | Taller → Imágenes (subir) y la ficha del lugar (elegir) | Un lugar sin ilustración usa la del lugar de fuera. Una imagen que se usa como mapa no deja de ser mapa, y una imagen en uso no se borra |
| Cambiar las imágenes fijas de un escenario (partidas sin lugar) | `game/scenes.py` y `static/imgs/scenes/` | Un escenario desconocido usa el inicial |
| Cambiar el paisaje de la cabecera | `tools/gen_landscape.py` | Regenera los dos SVG (ver la cabecera del script). Que sigan quietos: un SVG animado en un `<img>` se vuelve a rasterizar entero en cada fotograma |
| Subir o bajar el nivel de animación (sobre todo en el móvil) | `static/css/base/motion.css` | Se carga la última y manda. En pantallas táctiles (`hover: none`) apaga el movimiento decorativo que no para. Regla para animaciones nuevas: las que no paran, solo `transform` u `opacity`; las que animan sombras, fondos, filtros o un SVG, unas pocas veces y paran. Mide con el perfil de rendimiento de Chrome (móvil, CPU 4× más lenta) |
| Cambiar cómo se ve un resultado del motor | `game/partials/_turn_events.html` y `_dice.html` | Estilos en `components/rolls.css` |
| Cambiar el aspecto del login y registro | `accounts/templates/allauth/…` | El layout envuelve las páginas en `.auth-card` sobre el cielo nocturno |

## 9. Pruebas

```bash
# Todo (motor + Django + narrador): 801 pruebas, unos 15-30 s (8 se omiten sin PostgreSQL)
PYTHONIOENCODING=utf8 .venv/Scripts/python.exe manage.py test

# Solo el motor, sin Django
PYTHONIOENCODING=utf8 .venv/Scripts/python.exe -m unittest discover -s engine/tests -t .

# Linter (requirements-dev.txt)
.venv/Scripts/ruff.exe check .
```

**Contra PostgreSQL.** Las pruebas de concurrencia (`game/test_postgres.py`) solo corren con PostgreSQL: en SQLite toda la base de datos se bloquea a la vez y `select_for_update` no hace nada. Para pasarlas en local, una sola vez (te pedirá la clave del usuario `postgres` que elegiste al instalar PostgreSQL):

```powershell
& "C:\Program Files\PostgreSQL\16\bin\psql.exe" -U postgres -c "CREATE ROLE eldoria LOGIN CREATEDB PASSWORD 'elige-una-clave';"
```

Después añade a `.env` `TEST_DATABASE_URL=postgres://eldoria:elige-una-clave@localhost:5432/eldoria` y ejecuta `manage.py test` como siempre: Django crea y borra su propia base `test_eldoria`. La base de datos de desarrollo no cambia (esa la elige `DATABASE_URL`).

**CI** (`.github/workflows/ci.yml`, en cada push a `main` y en cada pull request): Ruff; migraciones al día, traducciones completas, motor sin Django y batería con SQLite; batería con PostgreSQL 16, incluida la concurrencia; y `check --deploy --fail-level WARNING` con una configuración de producción completa y una clave aleatoria de un solo uso. Nunca llama a Ollama. Como el trabajo de PostgreSQL pasa la misma batería, una prueba sobre la configuración de SQLite no debe leer `settings.DATABASES` (allí es PostgreSQL): que cargue los settings en otro proceso con `settings_with` de `main/test_deploy.py`.

| Archivo | Cubre |
|---|---|
| `engine/tests/test_*.py` | Dados, catálogo, fórmulas, reglas, acciones e independencia del motor: analiza el código y solo admite importar una lista cerrada de módulos de cálculo puro, sin E/S ni `open()` (E6) |
| `engine/tests/test_hardening.py` | Etapa 1 del motor: intenciones validadas, acciones desconocidas, maná al subir de nivel, muerte de monstruos, PV hasta −10, PX coherentes, datos inmutables. Cada número sale del reglamento que se pasa: dificultad normal, tirada de atributos, PV mínimos al subir y estabilización (E7) |
| `engine/tests/test_combat.py` | Etapa 2 del motor: iniciativa y orden, todos los enemigos actúan, fin del combate, acciones extra, huida, el combate contra dos lobos con huida, tiempo de cada acción, dificultad (S7), M13, `Ruleset`, `Loadout` y puntos de atributo |
| `engine/tests/test_world_actions.py` | Etapa 4a del motor: monedas, dinero inicial y precio de venta, packs, objetos del héroe, campos de cada acción del mundo, que el intérprete no las pueda proponer, moverse, comprar, vender (también lo que no se lleva puesto), equiparse y quitarse algo, y sus rechazos (sin camino, sin dinero, sin existencias, clase, dos manos con escudo en los dos sentidos, en combate, moribundo). Precio mínimo de compra (E5) |
| `world/tests.py` | Lugares (salidas y todas las maneras de salir, con la que cuenta, ancestros, ciclos, contenedores, zona dentro del mapa, también en la base de datos, ilustración heredada, idiomas), recortes del mapa (la zona «aquí» se ve entera, F2), caminos (ni repetidos al revés, ni entre un lugar y el de fuera), vista previa del admin con mapa (B2), catálogo inicial con todo lo de los packs, objetos de los packs que no se cambian ni se borran (E1), precios mínimos de tienda (E5), el dinero en tres casillas (de monedas a cobre y vuelta, vacío, negativo y demasiado), lugares en uso y nombres repetidos desde el modelo (lo que valida también el admin) y mundo de ejemplo que se puede crear dos veces |
| `accounts/tests.py` | Usuario, páginas de allauth con nuestro diseño, flujo de registro, verificación y login, y límite de intentos del login del admin (B10) |
| `accounts/test_profile.py` | KPI del perfil, aislamiento entre jugadores, ajustes de idioma y foto (recorte, WebP sin metadatos, formatos, tamaños y resoluciones rechazados, JPG descodificado ya reducido y con su orientación, borrado de la anterior) |
| `main/tests.py` | Portada, estáticos referenciados, páginas 404 y 500 (esta, sin selector de idioma, F6), etiqueta de iconos y vuelta a la página sin JS si los módulos no arrancan (F5) |
| `main/test_deploy.py` | Etapa 7: settings de pruebas (S14), `DATABASE_URL`, settings de producción y de desarrollo leídos del entorno, límite de tamaño de petición, comprobación de salud, comprobaciones de despliegue, licencia OGL y almacén de estáticos que pone la huella también en los `import` de los módulos JS (F5). Turnstile: sus claves leídas del entorno y las dos o ninguna |
| `main/test_turnstile.py` | La entrada con Turnstile (Cloudflare simulado, nunca el real): sin claves no hay entrada; quien navega sin paso ve la pantalla de carga (403, sin caché, `noindex`, con su CSRF y nunca la clave secreta, en los dos idiomas) y los demás un 403 corto; `/salud/` y `/paso/` exentas; vuelve a la misma página o, tras un formulario, a la de antes, nunca a otra web; el paso firmado, que caduca, cuánto dura y uno falso; `/paso/` confirmado, rechazado (token malo, caducado o de otra acción), clave secreta mal puesta, Cloudflare sin responder o con una respuesta rara, token vacío o enorme sin llamar a Cloudflare, la IP solo si es pública, límite por IP, solo POST y con CSRF; y los avisos `main.W005` y `W006` |
| `main/test_i18n.py` | Regla de idioma (perfil, cookie, navegador), selector de la cabecera, idioma al registrarse, catálogos completos y compilados al día, trato de «tú» en las páginas de cuenta y sus errores, IA en el idioma del perfil aunque se escriba en el otro |
| `game/tests.py` | Modelos y restricciones, aislamiento entre usuarios, creación de héroe, equipo, habilidades |
| `game/test_turns.py` | Servicio de turnos: idempotencia, revisión obsoleta, fallos del modelo, narración pendiente, moribundo, descanso, vistas, trazas, carácter nulo en la acción (B6) |
| `game/test_hardening.py` | Etapa 1 del servicio: comprobaciones sin llamar al modelo, un turno en curso, turnos atascados, error interno, Maestro de Juego caído, reparto de habilidades simultáneo, «Reintentar narración», errores 500 (revisión, habilidades, alta en el admin), `spawn_foe`, SQLite y `LOGGING` |
| `game/test_combat.py` | Etapa 2 en la aplicación: iniciativa y huida guardadas, reloj de juego, botón «Huir», tiradas con enemigos numerados, turnos antiguos sin referencias y pantalla de atributos |
| `game/test_robust_ai.py` | Etapa 6: plazas del modelo (ocupadas, caducadas, liberadas tras un fallo), límite de acciones por minuto y por día, uso justo (B7: plazas por jugador, reintentos de narración con tope, partidas nuevas al día), narración en segundo plano (en cola, en curso, reserva caducada, intentos, reserva perdida), objetivo ambiguo con dos lobos, vistas de la narración pendiente, nombre del héroe y comprobaciones de `manage.py check` |
| `game/test_postgres.py` | Etapa 7, solo con PostgreSQL: dos turnos a la vez en una partida (solo aplica uno), el mismo turno resuelto dos veces, la misma petición dos veces, reparto de puntos desde dos pestañas, plazas del modelo con cinco llamadas (y las de un mismo jugador, de una en una), la misma narración pedida dos veces y enemigos que aparecen a la vez |
| `game/test_ui.py` | Pantalla de juego: cinco pestañas, borrador conservado, rechazos sin duplicar, crónica, escenarios, escena plegable, enemigos numerados y primero en combate, chip de ataque sin el código interno (F7), aviso de que el chat solo enseña las últimas acciones (F7), horas con su zona horaria para el JS (F8), filtros de presentación |
| `game/test_consistency.py` | Segunda auditoría, punto 2: el equipo sale del inventario (E2), un objeto puesto no cambia de tipo ni de mecánica (E1), datos que el motor no admite rechazan el turno sin llamar al modelo y la partida se sigue viendo (E3), admin de partidas (héroe obligatorio, sube la revisión, avisa si se jugó mientras se editaba, rechaza un héroe o un enemigo que el motor no admite) y partidas sin héroe fuera de las listas (B11). También la migración `game 0012` con un inventario desincronizado |
| `game/test_demo.py` | La demo (`seed_demo`): mundo que pasa `full_clean`, lugares con salida, partidas que el motor acepta y turnos sin rechazos, repetir sin duplicar, `--reset`, `--remove` solo borra lo suyo y `--yes` sin `DEBUG` |
| `game/test_world.py` | Etapa 4a en la aplicación: lugar y pack de inicio, partidas sin escenario, moverse, comprar y vender (existencias por partida, doble clic, revisión vieja, límite de acciones escritas y el propio de los botones, B7), equiparse, el intérprete no mueve al héroe, vistas (Mundo, Bolsa, tienda solo donde está, tope de unidades, motivo de cada botón desactivado a la vista (F3), escena del lugar, `next` solo de este sitio, partida de otro), inglés, partidas antiguas y admin (inventario y compras de solo lectura). `NarratorSceneTests`: la escena que recibe el narrador (lugar, el de fuera, descripción, caminos, comerciantes, enemigos, últimos turnos y en inglés) y las acciones anteriores del intérprete |
| `taller/tests.py` | Taller del autor: acceso (al login sin sesión, 404 sin permisos, con un grupo de autores sin ser del equipo, solo ver no deja editar), lo pendiente de revisar, árbol de lugares, crear un lugar dentro de otro con su zona, clave única y fija, reglas del modelo (zona dentro del mapa, ciclos, reinos), zona que se quita al cambiar de lugar de fuera, zonas de los demás en el editor, caminos (los ve desde las dos fichas, añadir, cambiar minutos, quitar con aviso si un lugar se queda sin salida, errores en su panel, uno antiguo que ya no vale, permisos de cada acción, solo por POST), objetos (lista por tipo con su mecánica, crear con el valor en monedas, reglas del modelo, tipo y mecánica bloqueados en los de los packs y en los que alguien lleva puestos, borrar solo lo que nadie usa, permisos), tiendas (crear desde un lugar y no en una región, poner a la venta, cambiar y quitar un artículo con sus avisos en su panel, precio por debajo del mínimo con su formulario abierto, no ofrecer lo que ya vende, cerrarla con sus artículos, tiendas vacías en lo pendiente, permisos), auditoría del 10-dic (una zona a medias no rompe la página, lugares en uso que no pasan a región, nada sin salida donde hay partidas y aviso donde no las hay, mapa quitado con zonas dentro, claves en minúsculas y sin «nuevo»/«nueva», un choque al guardar se dice en el formulario, los paneles piden poder cambiar la ficha, lo pendiente solo de lo que se puede ver), nombres repetidos (lugares en el mismo sitio, objetos en los dos idiomas, tiendas del mismo lugar, imágenes del mismo tipo, los que ya estaban, en lo pendiente), la mecánica con su tipo para filtrarla y sin valor no se culpa a la mecánica, borrar lugares (se van sus caminos, lo que lo impide, nunca deja atrapada una partida, aviso de lo que se queda sin salida, alguien que lo usa justo entonces, permisos, el admin igual), escenarios (crear, solo en lugares concretos, así empieza la partida, el de las partidas nuevas y uno con partidas no se borran, el aviso si falta y crearlo con su clave, nombres repetidos y claves reservadas, clave fija en el admin si la buscan partidas, permisos), inglés, imágenes recodificadas (WebP, sin metadatos, 4096 px), formatos rechazados (SVG, BMP), dónde se usa, no borrar ni cambiar de tipo lo que se usa, y el admin con las mismas reglas (también para los caminos) |
| `taller/test_game.py` | Parte «Juego» del taller: quién entra (al login sin sesión, 404 a un jugador y a quien solo edita el mundo, entra con ver partidas sin ser del equipo y sin ver llamadas ni narraciones, el superusuario lo ve todo), el Maestro de Juego falso, Ollama con el modelo cargado, sin cargar, sin responder, sin el modelo y con error HTTP (simulado, nunca el real), rechazos por el servicio en los dos idiomas, llamadas de las últimas 24 horas, errores sin direcciones, partidas en juego, datos no válidos y partidas sin lugar, y narraciones sin contar |
| `narrator/tests.py` | Maestro de Juego falso y adaptador Ollama con respuestas simuladas, en español y en inglés, incluidas iniciativa y huida. Etapa 6: esquema completo, texto y nombre como datos JSON, plazo total (también con respuestas a gotas, simuladas y de un servidor local de verdad, y en el reintento), respuesta enorme, cabecera `Authorization` y comprobación de cifras de la narración y de las aclaraciones (B8). El falso entiende el nombre numerado que ve el jugador («Ataco a lobo 2», F7). Prompts `v8`: la escena y los turnos anteriores en el mensaje (como datos, recortados), cifras de la escena, el narrador falso con escena, las reglas de los prompts y el banco `benchmark_gm` entero con el modelo simulado. `ServiceCheckTests`: la comprobación de solo lectura de la parte «Juego» (`check`: responde, modelo instalado y cargado, `:latest`, sin responder, error HTTP, respuesta que no es de Ollama, clave en la cabecera, el resultado sin la dirección) |

Las pruebas usan una base de datos temporal y **nunca** llaman a Ollama. El banco de pruebas contra el modelo real es aparte (`benchmark_gm`). Los textos de las pruebas son ficticios: no uses nunca datos reales de personas.

## 10. Admin de Django y comandos

**Admin** (`/admin/`, con el superusuario):

- **Partidas:** cada una con su lugar actual, su héroe y sus enemigos en línea, editables (B11):
  - El héroe es obligatorio y no se borra desde aquí. Lo que lleva puesto no se edita: lo dice su inventario.
  - Al guardar se comprueba con el motor: un héroe que no admite (por ejemplo, con los PX del nivel siguiente sin haber subido) sale como «El motor no admite este héroe: …», y el daño de un enemigo tiene que ir en dados («1d6+1»).
  - Guardar sube la `revision` (se ve, pero no se edita), como un turno: una pantalla de juego abierta antes ya no puede actuar sobre datos viejos. Si se jugó en la partida mientras se editaba, no se guarda: «Se ha jugado en esta partida mientras la editabas…». Recarga y repite el cambio.
  - La iniciativa y el tiempo de juego no se editan: los lleva el motor.
- **Objetos del inventario y compras:** solo lectura, para consultar qué lleva cada héroe y qué ha comprado cada partida. Se cambian jugando: editados a mano podrían dejar al héroe con dos armaduras puestas, y el motor rechazaría su siguiente turno.
- **Turnos:** solo lectura, con origen (texto escrito o botón), texto, estado, revisiones, intención, eventos y narración.
- **Mundo** ([docs/mundo.md](mundo.md)), lo mismo que el taller, para casos raros (cambiar muchos a la vez, buscar en todo): imágenes (subidas con las mismas reglas que en el taller), lugares (con sus caminos y la vista previa «así se ve en el juego»), caminos, objetos, tiendas (con sus artículos) y escenarios. Todo editable: es el contenido del juego. Excepciones (E1): un objeto que alguien lleva puesto no cambia de tipo ni de base, y los de los packs de inicio tampoco de clave, ni se borran ([docs/mundo.md §6](mundo.md#6-objetos-inventario-y-equipo)).
- **Invocaciones de IA:** solo lectura.
- **Usuarios y emails:** allauth. El alta de usuario en el admin pide email (es único), además de nombre y contraseña. En la ficha están el idioma y la foto.
- **Entrada al admin:** con usuario y contraseña, sin la verificación del email de allauth, pero con su mismo límite de intentos fallidos: 10 por minuto desde una IP y 5 cada 5 minutos para una cuenta (B10, `accounts/admin.py`). Al pasarse sale «Demasiados intentos fallidos. Inténtalo más tarde.», también con la clave buena. Los contadores viven en la caché (`DJANGO_CACHE=db` para que valgan entre procesos).

**Taller del autor** (`/taller/`, enlace «Taller» en la cabecera para quien puede entrar). La herramienta para crear el mundo sin tocar el admin: ya lo cubre todo y el admin queda para casos raros. Hoy:

- **Inicio:** cuánto hay de cada cosa y lo **pendiente de revisar** (`taller/review.py`): que las partidas nuevas no tengan dónde empezar (no existe su escenario), lugares sin salida, sin zona en el mapa de fuera o sin ilustración, tiendas sin nada a la venta, lugares, tiendas y objetos sin inglés, e imágenes sin usar. Cada aviso dice qué pasa en la partida y enlaza a lo que hay que arreglar.
- **Lugares:** el árbol (península → reino → ciudad → edificio → estancia) y la ficha de cada uno. La zona se dibuja arrastrando sobre el mapa del lugar de fuera, con ratón o con el dedo, junto a las zonas de los demás lugares; también se puede escribir en «Medidas exactas» (y sin JS, solo así). Al lado, «Así se ve en la partida». Si se cambia el lugar de fuera, la zona de antes se quita (era una fracción del otro mapa) y se avisa. La clave se fija al crear el lugar.
- **Caminos:** en la ficha de cada lugar, adónde se puede ir desde él, lo mismo que verá el jugador: el lugar de fuera, los de dentro y los caminos, cada uno con sus minutos (`Place.connections`, la misma lista de la que sale `exits`, lo que usa el juego). Desde ahí se añade un camino (el destino se elige agrupado por su lugar de fuera, y solo entre los que aún no tienen camino con este), se cambian sus minutos o se quita. Si dos maneras llevan al mismo sitio, cuenta la más corta y la otra sale marcada «No cuenta». Al quitar el último camino de un lugar, se avisa de que se ha quedado sin salida: quien juegue allí no podrá irse. Los avisos de los caminos salen en su panel, que es adonde vuelve la página.
- **Imágenes:** la biblioteca, por tipo; subir (JPG, PNG, WebP o GIF de hasta 5 MB, que se guardan en WebP sin metadatos y con 4096 px de lado como mucho, igual que desde el admin); y dónde se usa cada una. Solo se borra una imagen que no se usa.
- **Objetos:** el catálogo, por tipo, con la mecánica, el valor y en cuántas tiendas se vende cada uno. En la ficha, la «mecánica del manual» (agrupada en armas, armaduras y escudos, con su daño o su CA) y el valor en tres casillas, mo, mp y mc (`MoneyField`, `world/forms.py`; se guarda en cobre). Al lado, cómo se ve en la partida, dónde se vende y cuántos héroes lo llevan. En los de los packs de inicio y en los que alguien lleva puestos, el tipo y la mecánica salen bloqueados con el motivo (E1); solo se borra un objeto que nadie usa.
- **Tiendas:** dónde está cada una, si compra y sus textos; se crean también desde la ficha de su lugar («Tienda aquí»). Su panel «A la venta» (`#articulos`) lista los artículos con su precio, sus existencias por partida y lo que paga el comerciante por cada uno, y desde ahí se ponen a la venta, se cambian o se quitan; sus avisos salen en el panel, como los de los caminos. Un precio por debajo del mínimo (E5) se rechaza con el mínimo en el mensaje. Cerrar una tienda borra sus artículos y lo comprado en ella en cada partida (solo cuenta para las existencias); lo que los héroes compraron se lo quedan.
- **Borrar lugares:** al final de su ficha (`#borrar`). Se van con él sus caminos; lo que lo impide sale en la ficha (`Place.delete_blockers`): lugares dentro, tiendas, un escenario que empieza en él, partidas allí, o que otro lugar con partidas se quede sin salida (`Place.stranded_by_delete`). Si ese otro lugar no tiene partidas, se deja y se avisa antes y después. Lo mismo en el admin (`get_deleted_objects` de `PlaceAdmin`).
- **Escenarios:** dónde empieza cada aventura (`Scenario.start`, solo en lugares concretos). La lista marca el de las partidas nuevas (`new_campaign_scenario()`, el valor por defecto de `Campaign.scenario`: hoy `villa_del_roble`) y avisa si no existe, con un botón que lo crea con esa clave. La ficha enseña cómo empieza la partida (recorte del mapa, ilustración y adónde se puede ir) y cuántas partidas son suyas. La clave se fija al crearlo; en el admin tampoco cambia mientras alguna partida lo busque. No se borra el de las partidas nuevas ni uno con partidas (`Scenario.delete_blockers`, también en el admin). Su descripción aún no se ve en la partida.
- **Protecciones** (en el modelo, así que también en el admin; lista completa en [guia_taller.md §9](guia_taller.md#9-lo-que-el-taller-no-te-deja-hacer-y-por-qué)):
  - **Nombres repetidos:** no deja dos lugares con el mismo nombre en el mismo sitio, dos tiendas en el mismo lugar, dos objetos o dos escenarios, ni dos imágenes del mismo tipo. Compara sin mayúsculas, tildes ni espacios de más (`name_key`), también el nombre en inglés. Los que ya estuvieran repetidos salen en lo pendiente.
  - **Lugares en uso** (`Place._clean_in_use`): no pasa a región o reino si tiene tiendas, caminos, partidas o un escenario que empieza en él; no deja de ser contenedor con regiones o reinos dentro; y ningún cambio de tipo o de lugar de fuera deja sin salida un lugar con partidas (`left_without_exit`). Sin partidas se permite y la ficha avisa de lo que se ha quedado sin salida.
  - **Claves:** en minúsculas, y nunca «nuevo» ni «nueva», que usan las direcciones de crear (`RESERVED_SLUGS`, `taller/forms.py`).
  - **Un formulario rechazado** dibuja la ficha con lo guardado (`as_saved`), no con lo enviado; **un choque al guardar** (dos personas a la vez: la misma clave, el mismo artículo) sale como aviso del formulario (`save_form`), no como error 500. Los dos, en `taller/views/common.py`.
  - **Cambiar o quitar el mapa propio** con zonas dentro avisa de que hay que revisarlas, y las que se quedan sin mapa salen en lo pendiente.
- **Juego** (`/taller/juego/`, `taller/views/game.py`): la única parte que no es contenido del mundo, y **solo lee**: no cambia nada, no narra ni reintenta. Dice si el Maestro de Juego responde y tiene el modelo cargado (`OllamaGameMaster.check()`, sección 7; la página no espera más de 3 s), sus plazas (`ModelSlot` ocupadas de `OLLAMA_MAX_CONCURRENT`, las de cada jugador y el plazo), las acciones rechazadas por el servicio en las últimas 24 horas (`service_rejections`, `game/services.py`: no disponible, sin plaza, error interno o interrumpidas, buscando el texto guardado en los dos idiomas), las llamadas al modelo de esas 24 horas (`AIInvocation` por tipo, fallos, media y máximo, versión de prompts y modelo, y los cinco últimos errores), las partidas con alguna acción en ese tiempo (hasta 20, con «Datos no válidos» si el motor no acepta su estado, `state_error`, y «Sin lugar») y las narraciones sin contar (fallidas, narrándose o en cola). **Nunca enseña la dirección del servidor:** los errores pasan por `masked()`, que tapa URL e IP. **Ni datos de los jugadores:** de cada partida, su título, su héroe y dónde está.
- **Ayudas en el navegador:** avisa al salir con cambios sin guardar y evita el doble envío (`form-guard.js`); el desplegable de mecánica de un objeto solo ofrece las entradas de su tipo (`item-form.js`).
- **El admin** queda para casos raros (cambiar muchos a la vez, buscar en todo), con las mismas reglas.

**Quién entra.** Lo decide solo `taller/access.py`, con los permisos de Django de la app `world`: basta uno de ver o cambiar lugares, imágenes, objetos, tiendas o escenarios, y cada acción pide además el suyo (crear un lugar, `world.add_place`; borrar un lugar, `world.delete_place`; borrar una imagen, `world.delete_asset`; añadir, cambiar o quitar un camino, `world.add_route`, `change_route` y `delete_route`, más `change_place`, porque su error se ve en la ficha del lugar; poner algo a la venta, `world.add_shopitem` y `change_shop`…). Lo pendiente del inicio solo enseña lo que cada cuenta puede ver. La parte «Juego» pide ver partidas (`game.view_campaign`), que también deja entrar al taller; sus llamadas al modelo piden además `game.view_aiinvocation`, y las narraciones sin contar y los rechazos, `game.view_turn`. Quien solo tiene esos permisos ve el inicio y Juego, nada del mundo. El superusuario lo puede todo. A otra cuenta se le da acceso con un grupo que tenga esos permisos, **sin hacerla del equipo**: si algún día los jugadores crean sus propias historias, el cambio (por ejemplo, que cada uno edite solo lo suyo) se hará en ese archivo. Sin sesión, el taller lleva al login; sin permiso, responde 404, como todo lo que no es tuyo. Dos personas editando a la vez el mismo lugar: gana la última en guardar.

**Comandos propios**

| Comando | Qué hace |
|---|---|
| `manage.py spawn_foe <id_partida> lobo` | Añade un enemigo del bestiario a una partida. Herramienta de desarrollo mientras no hay encuentros |
| `manage.py benchmark_gm <modelos…> --url <ollama>` | Compara modelos de Ollama con el banco de pruebas fijo |
| `manage.py seed_demo` | Demo completa para probar el juego, el taller y el Maestro de Juego: 4 reinos y 30 lugares con 9 mapas e 11 ilustraciones dibujados con Pillow, 25 objetos, 9 tiendas, 4 escenarios, tres cuentas (`demo_jugador`, `demo_player`, `demo_autor`) y 7 partidas en situaciones distintas. Vale con SQLite y PostgreSQL y se puede repetir. Opciones `--yes` (obligatoria con `DEBUG=False`), `--password`, `--with-ai`, `--reset`, `--redraw`, `--no-campaigns` y `--remove`. Guía: [docs/demo.md](demo.md) |
| `manage.py seed_world_demo` | Crea o actualiza el mundo de ejemplo: Villa del Roble con posada, almacén con tienda y bosque, y el escenario `villa_del_roble`. Se puede repetir. Las partidas de ese escenario que aún no tenían lugar empiezan en el pueblo al abrirlas ([docs/mundo.md §11](mundo.md#11-el-mundo-de-ejemplo)) |

**Comandos estándar útiles:** `migrate`, `makemigrations`, `createsuperuser`, `check` (y `check --deploy` antes de desplegar), `showmigrations`, `collectstatic`, `createcachetable` (con `DJANGO_CACHE=db`), `shell`.

## 11. Base de datos y migraciones

- **Desarrollo:** `db.sqlite3`, fuera de Git. Tiene 1 superusuario y ninguna partida (9-dic-2026).
- **Migraciones de `game`:** `0001` inicial, `0002` héroe según el reglamento, `0003` equipo, `0004` enemigos y turnos, `0005` trazas de IA, `0006` idioma de la partida, `0007` lo quita: el idioma pasa al perfil (cada usuario hereda el de su partida más reciente), `0008` combate por rondas y reloj (iniciativa del héroe y de cada enemigo, bono de iniciativa y tiempo de juego de la partida), `0009` narración en segundo plano (`Turn.narration_started_at` y `narration_attempts`, índice por fecha de los turnos para el límite por jugador) y plazas del modelo (`ModelSlot`), `0010` mundo en la partida (lugar actual, dinero, inventario, compras por tienda y origen de cada turno) `0011` datos: los héroes que ya existían reciben su pack de inicio, con lo que llevaban puesto marcado, y 11 mo si no tenían dinero, `0012` datos: el inventario de cada héroe pasa a decir lo mismo que sus campos de equipo (mandan los campos, que eran lo que usaba el combate; si le falta la pieza, la recibe del catálogo; lo demás se le quita, sin perderlo) y `0013` quita esos campos (`armor`, `shield`, `weapon`): desde entonces el equipo puesto solo está en el inventario (E2). Al deshacer `0013`–`0012`, los campos se rellenan con lo que tenga puesto. `0014` añade a cada plaza del modelo de quién es (`ModelSlot.player`, B7); no cambia datos.
- **Migraciones de `world`:** `0001` inicial (imágenes, lugares, caminos, objetos, tiendas, escenarios) y `0002` catálogo inicial de 31 objetos: armas, armaduras y escudos del manual y lo que traen los packs. `game 0010` depende de ella.
- **Migraciones de `accounts`:** `0001` inicial, `0002` idioma y foto del usuario.
- **Empezar de cero en desarrollo:** borra `db.sqlite3`, ejecuta `migrate` y `createsuperuser`.
- **Comprobar que no faltan migraciones:** `manage.py makemigrations --check --dry-run`.

## 12. Solución de problemas

| Síntoma | Causa y solución |
|---|---|
| `ImproperlyConfigured: Falta DJANGO_SECRET_KEY` | No hay `.env` o falta la clave: ver sección 3 |
| `ImproperlyConfigured: DATABASE_URL debe empezar por postgres://` | `DATABASE_URL` tiene otro formato. Déjala vacía para usar SQLite |
| `ModuleNotFoundError: No module named 'psycopg'` (o `'whitenoise'`) | Faltan dependencias nuevas: `pip install -r requirements.txt`. En Windows no se instala `gunicorn`, que solo funciona en Linux y macOS: en desarrollo se usa `runserver` |
| Una subida responde «Petición demasiado grande» (413) | Pasa de `DJANGO_MAX_REQUEST_BYTES` (6 MB). La foto de perfil admite 5 MB |
| El Maestro de Juego contesta a todo que no pasa nada o que no sabe dónde está | La partida no tiene lugar: el mundo no estaba cargado cuando se creó. Crea el escenario de las partidas nuevas (`villa_del_roble`) en el taller, o carga el de ejemplo (`seed_world_demo`, sección 10), y abre la partida: se coloca sola en el inicio (`ensure_place`). Con lugar, el narrador recibe la escena (sección 6, paso 9) |
| Django no arranca: «Turnstile necesita las dos claves» | Solo está una de `TURNSTILE_SITE_KEY` y `TURNSTILE_SECRET_KEY`. Pon las dos o quita las dos |
| La pantalla de carga se queda en «No se ha podido cargar la comprobación de Cloudflare» | El navegador no llega a `challenges.cloudflare.com`: sin red, un bloqueador de anuncios o una política de seguridad (CSP) que lo bloquee. Con CSP, permite ese dominio en `script-src` y `frame-src` |
| La pantalla de carga dice «No hemos podido comprobar que eres una persona» | Cloudflare no se fía de ese navegador (los automáticos no pasan) o la clave del sitio no admite este dominio (en la consola, error `110200`): añade el dominio al widget en Cloudflare. «Volver a intentarlo» recarga |
| Siempre «No podemos confirmar la comprobación ahora mismo» | El servidor no llega a Cloudflare o la clave secreta está mal: el registro dice cuál (`Turnstile: …`; con `invalid-input-secret`, revisa `TURNSTILE_SECRET_KEY`) |
| «Demasiados intentos seguidos» a mucha gente a la vez | Todos llegan con la IP del proxy: configura la IP real del cliente para allauth (`ALLAUTH_TRUSTED_PROXY_COUNT`; auditoría, P6), o sube `TURNSTILE_VERIFY_PER_MINUTE` |
| Un programa o un monitor recibe «Vuelve a cargar la página para seguir.» (403) | Desde que hay Turnstile, todo salvo `/salud/` pide el paso. Para vigilar el servicio, usa `/salud/` |
| `/salud/` responde 503 | Mira la consola: dice si falla la base de datos o la caché. Con `DJANGO_CACHE=db`, ¿se ejecutó `createcachetable`? |
| `check --deploy` muestra `main.W001`–`W004` o avisos `security.*` | Falta configuración de producción: sección 15. `main.W004` es la Sección 15 de la OGL a medias (`docs/legal/ogl.md`) |
| `check --deploy` muestra `security.W009` | `DJANGO_SECRET_KEY` tiene menos de 50 caracteres o empieza por `django-insecure-`: genera otra con el comando de la sección 3 |
| Las pruebas de `game/test_postgres.py` salen omitidas (`skipped`) | Es lo normal con SQLite. Para pasarlas, `TEST_DATABASE_URL` (sección 9) |
| La web sale sin estilos | `DJANGO_DEBUG=False` y `runserver`: con DEBUG desactivado Django no sirve estáticos. En desarrollo usa `True` |
| `UnicodeEncodeError` en la consola | La consola de Windows no usa UTF-8: antepón `PYTHONIOENCODING=utf8` al comando |
| No llega el email de verificación | No se envía: está impreso en la terminal de `runserver` |
| «El Maestro de Juego no está disponible ahora mismo» | Ollama está apagado, inaccesible o tarda más que `OLLAMA_TIMEOUT` (plazo total de la operación). La acción no ha tenido efecto. Prueba `curl <OLLAMA_BASE_URL>/api/tags` y mira la consola de `runserver` |
| Todas las acciones responden «No he entendido bien la acción…» | El modelo responde, pero algo inutilizable (JSON roto, campos que faltan). Mira `AIInvocation` en el admin y pasa el banco de pruebas (`benchmark_gm`) |
| Un turno dice «el Maestro de Juego no ha podido narrarlo» | El narrador falló (o no tuvo plaza) tras confirmar el resultado, que es válido. Pulsa «Reintentar narración» cuando Ollama vuelva. Tras 5 intentos fallidos, el siguiente da los hechos tal cual, sin llamar al modelo |
| «El Maestro de Juego aún está con tu acción anterior…» | El jugador ya tenía una llamada al modelo en curso (por ejemplo, la narración de su acción anterior, o una acción en otra partida) y no terminó en `OLLAMA_QUEUE_WAIT` s. La acción no tuvo efecto: repítela. El tope es `OLLAMA_MAX_PER_PLAYER` |
| «Has creado N partidas en las últimas 24 horas…» al crear una partida | Tope de partidas nuevas al día (`GAME_CAMPAIGNS_PER_DAY`; 0 lo quita) |
| «Demasiados intentos fallidos. Inténtalo más tarde.» al entrar al admin | Demasiadas claves equivocadas para esa cuenta o desde esa IP. Espera 5 minutos (el contador está en la caché) |
| «El Maestro de Juego está atendiendo otras partidas…» | Las `OLLAMA_MAX_CONCURRENT` plazas estuvieron ocupadas más de `OLLAMA_QUEUE_WAIT` s. La acción no tuvo efecto: repítela. Si pasa a menudo con pocos jugadores, sube la espera o, si el servidor de Ollama lo aguanta, las plazas. La plaza de un proceso caído se libera sola a los `OLLAMA_TIMEOUT + 30` s |
| «Vas demasiado rápido…» o «Has llegado al límite de N acciones en 24 horas…» | Límite por jugador (`GAME_TURNS_PER_MINUTE`, `GAME_TURNS_PER_DAY`; 0 lo quita). Cuenta todas sus partidas, también las acciones rechazadas. Las acciones de botón tienen su propio límite (`GAME_ACTIONS_PER_MINUTE`, `GAME_ACTIONS_PER_DAY`) |
| «El Maestro de Juego está narrando…» no termina | La página consulta cada 2,5 s, 40 veces como mucho (también si fallan la red o el servidor). Si el proceso que narraba murió, la reserva caduca a los `OLLAMA_TIMEOUT + OLLAMA_QUEUE_WAIT + 15` s: recarga la página y se vuelve a pedir. Sin JS hay un botón «Narrar ahora» |
| Una narración sale seca, solo con los hechos | El modelo escribió una cifra que no estaba en los hechos y se descartó (S7). En `AIInvocation` aparece como fallo con «cifras no confirmadas». Si pasa a menudo, pasa el banco de pruebas |
| Admin: «Como mínimo N mc: es lo que paga un comerciante…» al guardar un artículo de una tienda | El precio es menor que lo que paga un comerciante por ese objeto (el 50 % de su valor), y comprar y vender daría dinero sin fin. Sube el precio, o déjalo vacío para cobrar el valor |
| Admin: «Con este valor, un comerciante pagaría al comprarlo más de lo que cuesta en: …» al cambiar un objeto | El valor nuevo deja por debajo del mínimo el precio de esas tiendas. Sube antes sus precios (el mensaje dice el mínimo) o elige un valor menor |
| «La imagen tiene demasiada resolución…» al subir una foto de perfil | PNG, WebP y GIF admiten hasta 16 Mpx, porque se descodifican enteros; JPG, hasta 40 Mpx. Redúcela o guárdala como JPG |
| «De 1 a 99 unidades de una vez.» en la tienda | Tope por compra o venta (`Ruleset.max_quantity`). Para más, repite la compra |
| «¿A cuál atacas? Di su número…» | Hay varios enemigos iguales y la acción no decía a cuál. Escribe «ataco al lobo 2» o usa el botón de ataque de cada enemigo |
| «Usa solo letras, espacios, guiones y apóstrofos…» al crear el héroe | El nombre tiene cifras, comillas u otros signos, o pasa de 40 caracteres. Se limita porque el nombre llega al modelo (S7) |
| `manage.py check` muestra `game.W001` o `game.W002` | Ollama va por HTTP sin cifrar a otra máquina (o la clave viajaría así): ver «Conexión con Ollama» en la sección 4 |
| `manage.py check` muestra `game.E005` | `OLLAMA_TIMEOUT + OLLAMA_QUEUE_WAIT` llega a los 5 minutos: bájalos (sección 4) |
| `no such column: game_turn.narration_started_at` o `no such table: game_modelslot` | Falta aplicar la migración `game 0009`: `manage.py migrate` |
| «Los datos de esta partida no son válidos y no se puede jugar hasta que los corrijan…» | El motor no admite su estado: se cambió algo sin pasar por el admin (por ejemplo, el tipo o la base de un objeto que el héroe lleva puesto, PX que ya dan el nivel siguiente o el daño de un enemigo). El registro (`game.services`, nivel `ERROR`) dice qué partida y qué falla. Corrígelo en el admin, que ya no deja guardarlo mal. La partida se sigue viendo; no se pierde nada |
| Admin: «Se ha jugado en esta partida mientras la editabas…» | Entre abrir la ficha y guardarla hubo un turno (o un `spawn_foe`). No se ha guardado nada: recarga la ficha y repite el cambio |
| Admin: «El motor no admite este héroe: …» | El héroe que se iba a guardar no es jugable; el mensaje dice por qué (por ejemplo, PX que ya dan el nivel siguiente). Corrige ese campo |
| Admin: «Lo llevan puesto N héroe(s)…» o «Está en los packs de inicio del manual…» al cambiar un objeto | Su tipo o su base (o su clave, en los de los packs) no se cambian mientras haya partidas que dependan de ellos. Crea otro objeto con lo nuevo |
| `NOT NULL constraint failed: game_hero.armor` (o `shield`, `weapon`) al crear un héroe | El código es más nuevo que la base de datos: faltan `game 0012`–`0013`. `manage.py migrate` |
| «Ya hay una acción en curso en esta partida» | Otra pestaña o un doble envío está procesando un turno. Espera a que termine. Si se colgó, caduca solo a los 5 minutos |
| «Algo falló al resolver tu acción…» | Error interno al resolver: el turno se deshizo sin efectos. El detalle está en la consola de `runserver` (logger `game.services`) |
| «Esos puntos ya estaban repartidos» | Se envió el reparto de habilidades o de atributos dos veces (o desde dos pestañas). El primero vale; el segundo no cambia nada |
| «No hay ningún combate del que huir» | Se intentó huir sin enemigos en pie. Es un rechazo normal: no gasta tiempo ni cambia nada |
| `no such column: game_hero.initiative` (o `elapsed_seconds`) | Falta aplicar la migración `game 0008`: `manage.py migrate` |
| `no such table: world_place` o `no such column: game_hero.money` | Faltan las migraciones de la Etapa 4a (`world 0001`–`0002`, `game 0010`–`0011`): `manage.py migrate` |
| El panel Mundo enseña el mapa antiguo, sin caminos ni tiendas | La partida no tiene lugar: no existe un escenario con la clave de `Campaign.scenario`. Crea el escenario en el taller (la portada avisa: «Las partidas nuevas no tienen dónde empezar») o ejecuta `seed_world_demo`; la partida pasa al lugar de inicio al abrirla |
| «No puedes hacer eso con enemigos cerca» | Ir, comerciar y cambiarse de equipo no se pueden en combate. Es un rechazo normal: no gasta tiempo ni cambia nada |
| «Comprar» sale desactivado en la tienda | El motivo se lee bajo el objeto: «Te falta …» (no llega el dinero) o «Agotado» (no quedan existencias en esta partida). Sin motivo debajo, es que hay combate. «Vender» sale desactivado en lo único que se lleva puesto de ese objeto: «Quítatelo antes de venderlo» (F3) |
| En el móvil la partida sale con todas las secciones seguidas y sin barra inferior | El JS no arrancó: un módulo no cargó (por ejemplo, una página guardada que pide archivos de una versión anterior) o el navegador no admite módulos. La página vuelve sola, en 10 s como mucho, a la vista sin JS, que funciona entera (F5). Recarga; si sigue, mira la consola del navegador y que se ejecutara `collectstatic` tras el despliegue |
| Las horas del chat salen con «UTC» detrás | Es la hora del servidor, que se ve así sin JS. Con JS se cambia por la hora del jugador (F8). Si sale con JS, mira el problema anterior |
| El chat no enseña las primeras acciones de una partida larga | Es lo previsto: enseña las últimas 20 (`CHAT_TURNS` en `game/views.py`) y lo avisa arriba. Lo importante de antes está en el Diario |
| «Esa tienda no está donde estás» (404) | Se abrió la página de una tienda de otro lugar, por ejemplo con un enlace antiguo. Vuelve a la partida |
| Un lugar no tiene mapa ni recorte | Ni él ni ningún lugar de fuera tiene zona registrada en un mapa. En el admin, la vista previa de su ficha lo dice ([docs/mundo.md §4](mundo.md#4-mapas-registrar-un-lugar-y-recortarlo)) |
| «La zona tiene que caber entera en el mapa…» o «Para marcar la zona, el lugar de fuera tiene que tener mapa propio» en el admin | Las fracciones de la zona van de 0 a 1, y `x + ancho` y `y + alto` no pueden pasar de 1. El lugar de fuera necesita un mapa propio para registrar zonas en él |
| El registro avisa «Faltan objetos del pack de inicio en el catálogo» | Se borró o se le cambió la clave a un objeto de los packs (`STARTER_PACKS`, `COMMON_PACK`) sin pasar por el taller ni el admin, que ya no lo dejan. Los héroes nuevos nacen sin él: vuelve a crearlo con la misma clave |
| No se puede borrar un objeto, un lugar o un escenario (en el taller o en el admin) | Un objeto está protegido mientras lo lleve algún héroe o lo venda alguna tienda, y los de los packs de inicio, siempre. Un lugar, mientras tenga lugares dentro, tiendas o partidas, sea el inicio de un escenario o deje sin salida otro lugar con partidas: la ficha dice qué. Sus caminos sí se van con él. Un escenario, si es el de las partidas nuevas o alguna partida es suya |
| No aparece el enlace «Taller» o `/taller/` da 404 | La cuenta no tiene permisos de la app `world` ni el de ver partidas (`game.view_campaign`). Dale un grupo con ellos (sección 10) |
| Taller → Juego dice «No responde» | Ollama está apagado, la red falla o tarda más de 3 s. Comprueba `OLLAMA_BASE_URL` y que el servicio esté en marcha (`curl …/api/tags`, sección 7). Mientras, las acciones escritas se rechazan sin efectos («Maestro de Juego no disponible») |
| Taller → Juego dice «error HTTP» o «no como Ollama» | Con 401 o 403, revisa `OLLAMA_API_KEY`. «No como Ollama»: la dirección apunta a otro servicio |
| Taller → Juego dice que no tiene el modelo | `OLLAMA_MODEL` no está instalado en ese servidor: `ollama pull <modelo>` o cambia la variable. Sin etiqueta, cuenta como `:latest` |
| Taller → Juego, en ámbar: «no lo tiene cargado» | No es un fallo: Ollama descarga el modelo cuando lleva un rato sin usarse. La primera acción tardará más porque lo carga |
| Taller → Juego no enseña las llamadas ni las narraciones | La cuenta solo puede ver partidas. Dale `game.view_aiinvocation` (llamadas) y `game.view_turn` (narraciones y rechazos) |
| En «Caminos» no sale el formulario para añadir, cambiar o quitar | Faltan los permisos de caminos (`world.add_route`, `change_route`, `delete_route`) en el grupo de la cuenta |
| En «A la venta» no salen «Cambiar», «Quitar» o «Poner a la venta» | Faltan los permisos de artículos de tienda (`world.add_shopitem`, `change_shopitem`, `delete_shopitem`) en el grupo de la cuenta |
| El tipo y la mecánica de un objeto salen bloqueados en el taller | Está en los packs de inicio o algún héroe lo lleva puesto (E1); la ficha dice cuál. Crea otro objeto con lo nuevo |
| «No se puede borrar: …» en la ficha de un objeto | Está en los packs de inicio, lo lleva algún héroe o lo vende alguna tienda. Lo de la tienda se arregla quitándolo de su panel «A la venta» |
| «Como mínimo … mc: es lo que paga un comerciante…» al poner precio a un artículo | Ninguna tienda cobra menos de lo que paga un comerciante por el objeto (E5). Sube el precio o déjalo vacío: vale su valor |
| «Ya hay un lugar llamado…», «Ya hay un objeto llamado…», «Ya hay una tienda llamada…» o «Ya hay una imagen de este tipo llamada…» | El nombre (o el título) ya lo usa otro en el mismo sitio, en la misma tienda, en el catálogo o entre las imágenes de ese tipo. Cuenta igual con mayúsculas, tildes o espacios de más, y también el nombre en inglés. Cambia uno de los dos |
| «No puede pasar a región ni a reino: …» | El lugar tiene tiendas, caminos o partidas, o un escenario empieza en él. Quita antes eso o crea la región aparte y mete el lugar dentro |
| «Así, … se quedaría sin ninguna salida y hay partidas allí…» | El cambio (de tipo o de lugar de fuera) dejaría atascado a un héroe. Añade antes un camino a ese lugar y repite el cambio |
| «… se quedaría sin ninguna salida y hay partidas allí: añade antes otro camino» al borrar un lugar | Ese otro lugar solo sale por el que quieres borrar, y hay héroes en él. Añádele otro camino y vuelve a borrar |
| «… se ha quedado sin salida» al guardar un lugar | Lo has movido o convertido en región o reino y ese sitio ya no tiene manera de salir. No hay partidas allí, por eso se ha dejado; añade un camino o vuelve a meterlo en otro lugar |
| «Alguien acaba de guardar algo que choca con esto…» | Otra persona ha guardado a la vez la misma clave o el mismo artículo. Revisa y vuelve a guardar |
| Se rechaza la clave «nuevo» o «nueva» («no se puede usar como clave») | «nuevo» y «nueva» los usan las direcciones de crear del taller. Elige otra clave (o déjala vacía: sale del nombre) |
| La web va a tirones en un móvil | Mide con el perfil de rendimiento de Chrome (móvil emulado, CPU 4× más lenta). Lo que no para y repinta (sombras, fondos o filtros animados, un SVG animado en un `<img>`) es lo primero que mirar. El nivel de animación está en `static/css/base/motion.css` |
| No puedo poner un camino entre un lugar y el de fuera (o el de dentro) | No hace falta: ya se va con los «minutos para entrar o salir» del de dentro. Cámbialos en su ficha |
| Un camino sale marcado «No cuenta» | Hay otra manera más corta de llegar al mismo sitio (o es un camino antiguo hacia una región o un reino). Quítalo o ajusta los minutos |
| «La zona de antes era del mapa de otro lugar y se ha quitado…» al guardar un lugar | Cambiaste el lugar de fuera (o ese lugar ya no tiene mapa): la zona era una fracción del otro mapa. Márcala en el mapa nuevo |
| «Esta imagen se usa: quítasela antes a quien la tenga.» | Solo se borra una imagen que no usa ningún lugar ni objeto. Su ficha dice dónde se usa |
| «Es el mapa de: …» al cambiar el tipo de una imagen | Una imagen que hace de mapa de algún lugar no puede dejar de ser mapa: quítasela antes a esos lugares |
| Una imagen subida sale más pequeña que el original | Las del mundo se guardan con 4096 px de lado como mucho (`world/images.py`), en WebP. Para más detalle, dale mapa propio al lugar de dentro |
| Las imágenes del mundo no se ven | Como las fotos de perfil: en desarrollo hace falta `DJANGO_DEBUG=True` para que `runserver` sirva `media/` |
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

Estilo fantasía alineado con el POC (`docs/poc/`) y las referencias (`docs/references/`): pergamino con textura, oro, verde bosque y azul noche. Todo funciona sin JS; el JS solo mejora (pestañas, animaciones, envío cómodo). El layout marca `html.js` antes de pintar para que el móvil se vea con pestañas desde el principio, y `main.js` añade `js-ready` al arrancar. Si no arranca (un módulo que no carga, un error al cargarlo o 10 s sin `js-ready`), o el navegador no admite módulos (`<script nomodule>`), se quita `js` y se vuelve a la vista sin JS (F5).

**Plantillas**

| Pantalla | Plantilla | Parciales principales (`partials/`) |
|---|---|---|
| Layout de todo el sitio | `main/base.html` | `_styles`, `_icons` (sprite SVG), `_header`, `_messages` (con `messages=<lista>` pinta solo esa lista y con `inside=True`, dentro de un panel), `_footer`. Bloques: `title`, `css`, `body_class`, `header`, `messages`, `main`/`content`, `footer`, `js` |
| Portada | `main/landing.html` | Cielo nocturno con ascuas, «Así se juega», ejemplo de partida |
| La entrada (Turnstile) | `main/gate.html` | Página aparte, sin el layout ni su CSS: el mandala rúnico (tres `<img>` de `imgs/gate/`), «Cargando», un aviso, el hueco del widget de Cloudflare (solo aparece si pide confirmar) y «Volver a intentarlo». Los textos para el JS van en atributos `data-text-*` |
| Errores | `main/templates/404.html`, `500.html` | La 500 se pinta sin contexto: no usa `user`, avisos ni el selector de idioma, que necesita el token CSRF (F6) |
| Login, registro… | `accounts/templates/allauth/layouts/base.html` | `elements/` adapta los botones y campos de allauth |
| Perfil y ajustes | `accounts/profile.html`, `accounts/profile_settings.html` | `_portrait` (foto o blasón), `game/partials/_campaign_card` |
| Cabecera | `main/partials/_header.html` | `_language_switch` (ES / EN), enlace al perfil con la foto |
| Mis partidas | `game/campaign_list.html` | `_campaign_card` |
| Crear héroe | `game/campaign_form.html` | `_choice_cards` (raza y clase como tarjetas) |
| Partida | `game/campaign_detail.html` | `_chat_panel` (escena del lugar actual con título y turno encima, `_mini_hero`, `_status_banner`, `_turn`, `_turn_events`, `_dice`, `_gm_bubble`, `_composer`), `_hero_panel` (`_attr`), `_foes_panel` (primero en combate), `_world_panel` (lugar, `_place_map`, caminos con «Ir» y tiendas), `_bag_panel` (dinero e inventario con «Equipar»/«Quitar»), `_journal_panel`, `_bottom_nav`. El chat enseña las últimas `CHAT_TURNS` (20) acciones y avisa si hay más. Las horas llevan `data-local-time` para el JS (F8). Un botón desactivado dice por qué en una línea visible (`.panel__why`), enlazada con `aria-describedby`, no en un `title` (F3). Los botones del mundo llevan `_action_meta` (revisión, identificador de petición y adónde volver). La cabecera es más fina en esta página |
| Tienda | `game/shop.html` | A la venta (cantidad y «Comprar») y «Te compraría» («Vender»), con `_item_art` (imagen del objeto o icono según su tipo) y `_action_meta`. Bajo cada objeto que no se puede comprar o vender va el motivo (`.item__why`: «Te falta …», «Agotado», «Quítatelo antes de venderlo») |
| Habilidades | `game/hero_skills.html` | `_skill_table` (filas con botones +/−) |
| Taller | `taller/base.html` (navegación propia), `home.html`, `place_list.html`, `place_form.html` (con el panel «Caminos»: sus avisos salen en él y los demás, arriba), `asset_list.html`, `asset_form.html`, `item_list.html`, `item_form.html`, `shop_list.html`, `shop_form.html` (con el panel «A la venta», que funciona como el de los caminos), `scenario_list.html`, `scenario_form.html`, `game.html` (la parte Juego); la ficha del lugar acaba en «Borrar el lugar» | `partials/_zone_editor.html` (mapa del lugar de fuera con las zonas de los demás); la vista previa reutiliza `game/partials/_place_map.html`. Pensado para escritorio, con la ficha y la vista previa lado a lado, y usable en el móvil |

**CSS** (`static/css/`; `_styles.html` carga lo común y cada página añade lo suyo)

| Capa | Archivos |
|---|---|
| `base/` | `variables.css` (tokens y texturas de ruido SVG), `fonts.css`, `reset.css` (iconos, foco visible, movimiento reducido), `typography.css` (texto dorado `.gilded`), `textures.css` (superficies pergamino y noche; el viñeteado del fondo es una capa fija aparte, no `background-attachment: fixed`, que repintaba todo el fondo al hacer scroll), `motion.css` (el nivel de animación: se carga la última, en `main/base.html`) |
| `layout/` | `container.css`, `header.css` (paisaje y menú), `footer.css`, `game-shell.css` (pestañas en móvil y tres columnas desde 75rem; el ancho de las columnas laterales es `--side`), `bottom-nav.css` |
| `components/` | `ornaments.css` (esquinas doradas `.ornate`, títulos, separadores), `buttons.css`, `panels.css`, `forms.css`, `messages.css`, `badges.css`, `crest.css` (blasón de clase), `meters.css` (barras y atributos), `sky.css` (cielo nocturno), `chat.css`, `rolls.css` (tiradas y dados), `composer.css`, `status.css`, `choice-cards.css`, `steppers.css`, `item.css` (un objeto con su imagen, nombre y detalle: la bolsa, la tienda y el taller), `place-map.css` (mapa de un lugar con sus zonas, en la partida y en el taller: el mapa entero conserva su proporción y el recorte se ve apaisado, 2,4:1, que es la proporción con que lo calcula `world/maps.py`) |
| `pages/` | `landing.css`, `auth.css`, `campaigns.css` (lista, creación y habilidades), `game.css` (paneles de la partida, bolsa, dinero y tienda; los objetos, en `components/item.css`), `profile.css` (perfil, KPI y ajustes), `errors.css`, `gate.css` (la entrada: negro con neón azul y violeta; cada anillo gira por su lado con `transform`, también en el móvil, porque es lo que dice que está cargando; con «reducir movimiento», quieto; estados `is-interactive`, `is-failed` e `is-open`), `taller.css` (navegación, en el móvil en dos filas de tres y «Juego» debajo, a lo ancho; en escritorio, «Juego» a la derecha; inicio, árbol de lugares, fichas, editor de zonas, caminos, imágenes, listas de objetos, tiendas y escenarios, artículos, los avisos de lo que falta o impide algo, `.taller-alert`, y la parte Juego: `.taller-game`, en dos columnas desde 64 rem, `.taller-status` en verde, ámbar o rojo, `.taller-facts`, `.taller-table` y `.taller-log`) |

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
| `components/zone-editor.js` | Editor de zonas del taller: arrastrar sobre el mapa (ratón o dedo, con eventos de puntero) escribe la zona en los cuatro campos de medidas, que son lo que se envía; también la pinta cuando se escriben a mano. Redondea hacia abajo para que la zona nunca se salga del mapa. El servidor valida siempre |
| `components/local-times.js` | Cambia las horas (`time[data-local-time]`) por la hora del jugador, en el idioma de la página. El servidor las pinta en su zona horaria, con la zona detrás (F8). Se aplica al cargar y tras cada `game:updated` |
| `components/game-live.js` | Turnos sin recarga: envía el formulario con `fetch` (con la cabecera `X-Requested-With: fetch`, que hace que el servidor deje la narración para otra petición), recibe la pantalla de partida ya renderizada por el servidor y sustituye el contenido de cada panel y la barra inferior. Descarta una respuesta que llegue después de otra más reciente, y en las actualizaciones de fondo conserva lo que se esté escribiendo en el cuadro de acción (texto, foco y selección). Si la respuesta no es la partida (sesión caducada, error), recurre al envío normal, que es idempotente. Avisa con el evento `game:updated` y `main.js` vuelve a enlazar el cuadro de acción y la escena. La última respuesta se anuncia a los lectores de pantalla (`data-live-announce`) |
| `components/narration.js` | Narración en segundo plano: si el chat tiene un turno en cola (`data-auto-narrate`) pide su narración; si otra petición la está haciendo (`data-narration-running`), vuelve a cargar la pantalla cada 2,5 s, 40 veces como mucho (las consultas que fallan también cuentan). Sin JS, el turno ofrece «Narrar ahora» |
| `components/turn-composer.js` | Cuadro de acción: crece con el texto, Intro envía, ideas rápidas, evita el doble envío, avisa cuando quedan 100 caracteres o menos y muestra al Maestro de Juego escribiendo mientras responde |
| `components/skill-points.js` | Botones +/− y contador de puntos (el servidor valida igualmente) |
| `components/race-choices.js` | Muestra solo los atributos raciales que pide la raza elegida |
| `components/embers.js`, `components/reveal.js` | Ascuas animadas en el cielo y aparición suave de bloques (se desactivan con movimiento reducido). Las ascuas copian un brillo pre-dibujado y, en pantallas táctiles, son menos y van a 30 fotogramas por segundo |
| `components/form-guard.js` | Formularios del taller: un solo envío (el segundo clic no hace nada) y aviso al salir con cambios sin guardar (compara con cómo estaba al cargar; uno que volvió con errores cuenta como cambiado) |
| `gate.js` (aparte de `main.js`) | La entrada: carga Turnstile (`render=explicit`, invisible salvo que Cloudflare pida confirmar: `appearance: interaction-only`), manda el token a `/paso/` y, con el paso, abre la página pedida (`location.replace`, solo de esta web). Un token caducado o repetido se renueva una vez. Avisa si tarda más de 12 s, si Cloudflare no carga, si falla o si el navegador no admite cookies (sin ellas la pantalla saldría sin fin) |
| `components/item-form.js` | Ficha de objeto: la «mecánica del manual» solo ofrece las entradas del tipo elegido (`data-kind`, de `MechanicsSelect`) y se desactiva en los tipos sin mecánica |

**Recursos:** las ilustraciones del POC son de baja resolución, así que se usan solo a su tamaño (escena, mapa, objetos, Maestro de Juego). Lo estructural es vectorial: paisaje SVG, iconos, blasones, esquinas y texturas generadas. Los blasones dependen de la clase (no hay retratos por héroe). Las imágenes del mundo (mapas e ilustraciones de los lugares, imágenes de objetos) se suben en el admin y se sirven desde `media/mundo/`; el mundo de ejemplo usa copias de las del POC. El mapa de un lugar es un SVG con la imagen dentro: el recorte es su `viewBox` y las zonas son rectángulos encima.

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
| Contenido del mundo (lugares, objetos, tiendas, escenarios) | Campos `name`/`name_en` y `description`/`description_en` de cada modelo de `world` | Se escriben en el taller (o en el admin), no en el catálogo. Sin inglés, se ve el español. En pantalla, `display_name`; para el Maestro de Juego, `name_in(idioma)` |
| Dinero y duraciones en las frases de hechos | `narrator/facts.py` (`money_text`, `duration_text`) | mo/mp/mc en español y gp/sp/cp en inglés |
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

## 15. Despliegue y producción

Todo se configura con variables de entorno: el mismo código sirve para desarrollo y producción. Hay un despliegue parcial en el servidor de Eldoria; HTTPS, archivos públicos y correo siguen pendientes (auditoría del 9-dic-2026).

**Variables de producción** (además de las de la sección 4; ejemplos comentados en `.env.example`):

| Variable | Para qué | Por defecto |
|---|---|---|
| `DATABASE_URL` | PostgreSQL: `postgres://usuario:clave@host:5432/nombre` (admite `?sslmode=require`; caracteres especiales escapados, `%40` para `@`) | vacía: SQLite |
| `DJANGO_HTTPS` | Activa cookies `Secure`, redirección a HTTPS y HSTS | `False` |
| `DJANGO_HSTS_SECONDS` | Duración de HSTS. Empieza en 1 hora y súbela a un año (`31536000`) cuando todo funcione por HTTPS | `3600` |
| `DJANGO_HSTS_INCLUDE_SUBDOMAINS`, `DJANGO_HSTS_PRELOAD` | HSTS para los subdominios y lista de precarga de los navegadores. Dependen del dominio entero y la precarga cuesta meses deshacerla: mientras no estén, `check --deploy` avisa (`security.W005`, `W021`) | `False` |
| `DJANGO_SSL_REDIRECT` | Con `DJANGO_HTTPS`, redirigir HTTP a HTTPS (si ya lo hace el proxy, puede ir a `False`) | `True` |
| `DJANGO_BEHIND_PROXY` | El proxy termina el HTTPS y envía `X-Forwarded-Proto`. Solo si **siempre** fija esa cabecera | `False` |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | Orígenes de los formularios, con esquema: `https://eldoria.example.com` | vacía |
| `DJANGO_CACHE` | `db`: caché compartida entre procesos (límites de intentos de allauth). Requiere `createcachetable` | `local` |
| `DJANGO_EMAIL_HOST`, `_PORT`, `_USER`, `_PASSWORD`, `_USE_TLS`, `_USE_SSL` | Servidor SMTP. STARTTLS en el 587 (`USE_TLS`) o TLS directo en el 465 (`USE_SSL`), no los dos | consola; `587`, TLS |
| `DJANGO_DEFAULT_FROM_EMAIL` | Remitente, de tu dominio | `…@localhost` (avisa) |
| `DJANGO_MAX_REQUEST_BYTES` | Tamaño máximo de una petición | 6 MB |
| `DJANGO_SILENCED_CHECKS` | Avisos de `check` aceptados a sabiendas, separados por comas | vacía |
| `TURNSTILE_SITE_KEY`, `TURNSTILE_SECRET_KEY` | Las dos claves del widget de Cloudflare Turnstile: la entrada a la web (abajo). Las dos o ninguna | vacías: sin entrada |
| `TURNSTILE_PASS_HOURS` | Horas que vale el paso antes de volver a comprobar. **Provisional** | `24` |
| `TURNSTILE_VERIFY_PER_MINUTE` | Comprobaciones por minuto desde una misma IP (0 = sin límite). **Provisional** | `30` |

**La entrada: Cloudflare Turnstile.** Protege la web de programas que la recorren o la atacan: quien llega sin haber pasado la comprobación ve una pantalla de carga (negra, con un mandala rúnico de neón y «Cargando») mientras Turnstile comprueba, sin que se vea nada, que hay una persona. Al pasar, la pantalla abre la página que se pidió. Cómo va:

1. `TurnstileGateMiddleware` mira si la petición trae el **paso**: la cookie `eldoria_paso`, firmada por Django (no se puede inventar), `HttpOnly`, `SameSite=Lax`, `Secure` con HTTPS, que vale `TURNSTILE_PASS_HOURS` desde que se dio. No se renueva sola: al caducar, la siguiente página vuelve a pasar por la pantalla de carga.
2. Sin paso, si es el navegador abriendo una página (`Sec-Fetch-Mode: navigate`, o pide HTML y no es un `fetch` nuestro), responde la pantalla de carga con un **403**, sin caché y con `noindex`. A todo lo demás (un `fetch`, un programa sin navegador), un 403 corto: «Vuelve a cargar la página para seguir.».
3. `static/js/gate.js` carga Turnstile desde `challenges.cloudflare.com` y manda el token a `/paso/`. El servidor lo confirma con Cloudflare (`siteverify`, 5 s como mucho; con la IP del visitante solo si es pública) y comprueba la acción (`entrada`). Si vale, da el paso y la pantalla abre la página: la misma, o, si llegó enviando un formulario, la de antes (nunca otra web). El formulario no se envía: hay que repetirlo.
4. Si Cloudflare no se fía, el widget aparece bajo el mandala para que la persona lo confirme. Si algo falla, la pantalla lo dice y ofrece «Volver a intentarlo».

Quedan fuera `/salud/`, `/paso/` y los estáticos. El admin y el taller también pasan por la entrada. Cada token vale una vez y 5 minutos, y cada comprobación ocupa al servidor mientras pregunta a Cloudflare, así que una IP tiene un límite (`TURNSTILE_VERIFY_PER_MINUTE`); quien ya tiene paso no lo nota. **Detrás de un proxy**, la IP sale como en los límites de allauth: mientras no se configure la IP real del cliente (auditoría, P6), todos comparten ese límite.

**Ponerla en marcha:**

1. En el panel de Cloudflare → **Turnstile** → añade un widget. **Hostnames:** tu dominio (y `localhost` si quieres probar en local). **Widget Mode:** «Managed» (recomendado): con la pantalla de carga es invisible para casi todos y solo pide confirmar a quien parece un programa. Con «Invisible», a ese se le muestra el aviso de que no se ha podido comprobar.
2. Copia las dos claves en el `.env` del servidor: `TURNSTILE_SITE_KEY` (la del sitio, que es pública) y `TURNSTILE_SECRET_KEY` (la secreta, nunca en Git).
3. `collectstatic` y reinicia. `check --deploy` avisa sin claves (`main.W005`) o con las de prueba de Cloudflare (`main.W006`).
4. Comprueba en una ventana privada que la primera página sale con «Cargando» y que después se abre sola.

**Para probar** sin tus claves, Cloudflare tiene claves de prueba públicas, válidas en cualquier dominio: sitio `1x00000000000000000000BB` (invisible, siempre pasa), `2x00000000000000000000BB` (invisible, nunca pasa) o `3x00000000000000000000FF` (pide confirmar), con la secreta `1x0000000000000000000000000000000AA` (siempre la confirma). La CI las usa en `check --deploy`.

**Lo que conviene saber:**

- Los buscadores tampoco pasan: mientras esté la entrada, la portada no saldrá en Google.
- Si algún día se añade una política de seguridad de contenidos (CSP), tiene que permitir `https://challenges.cloudflare.com` en `script-src` y `frame-src`.
- Cloudflare trata datos del navegador del visitante para decidir. Con el modo «Invisible», Cloudflare pide además citar su anexo de privacidad de Turnstile en la política de privacidad de la web, que aún no existe (roadmap).

**SQLite privado del servidor actual.** El Python 3.14 de `/home/lemon/public_html/eldoria_role_game/.venv` enlaza normalmente con SQLite 3.34.1 del sistema, insuficiente para Django 6.1. Solo el servicio `gunicorn_rolegame.service` carga SQLite 3.55.0 desde `/home/lemon/eldoria_private/sqlite-3.55.0/lib`. La unidad tiene el archivo adicional `/etc/systemd/system/gunicorn_rolegame.service.d/10-private-sqlite.conf`, que define `LD_LIBRARY_PATH` para ese servicio; no se sustituyó la biblioteca del sistema. El código fuente fue el archivo oficial `sqlite-autoconf-3550000.tar.gz`, verificado con SHA3-256 `21ba795069fe2197759d1622c281c299e1953c6640c327bc5604e2b0a8367a27`, compilado con `--disable-static` y `--prefix=/home/lemon/eldoria_private/sqlite-3.55.0`.

Desde la raíz del proyecto, los comandos de Django en **este servidor** deben cargar la misma biblioteca:

```bash
LD_LIBRARY_PATH=/home/lemon/eldoria_private/sqlite-3.55.0/lib .venv/bin/python manage.py check
LD_LIBRARY_PATH=/home/lemon/eldoria_private/sqlite-3.55.0/lib .venv/bin/python manage.py migrate --plan
```

Antes de cada migración de la base real, crea una copia consistente con la API de backup de SQLite fuera de `public_html` (las actuales están en `/home/lemon/eldoria_backups`, permisos `700` y archivos `600`), comprueba `PRAGMA integrity_check` y prueba las migraciones en una copia. Después ejecuta `migrate` con el mismo `LD_LIBRARY_PATH`, comprueba que no quedan migraciones pendientes y reinicia **solo** `gunicorn_rolegame.service`. Verifica `/salud/` y `journalctl -u gunicorn_rolegame.service`. Si se recrea la biblioteca o el entorno virtual, valida primero `sqlite3.sqlite_version` y una migración completa en una copia. La auditoría del servidor documenta la copia y las comprobaciones de esta intervención.

**Estáticos.** `collectstatic` usa `_core.storage.EldoriaStaticStorage`: el almacén de WhiteNoise, que comprime y pone una huella en el nombre de cada archivo, y que además la pone en los `import` de los módulos JS. Así, tras un despliegue, el navegador nunca mezcla módulos de dos versiones (F5). Hay que ejecutar `collectstatic` en cada despliegue que cambie CSS o JS; sin él se siguen sirviendo el CSS y el JS anteriores, y una página que use un archivo nuevo da error 500 porque no está en el manifiesto. Las pruebas usan `StaticFilesStorage` y no lo necesitan.

**Pasos para desplegar**

1. `pip install -r requirements.txt` con Python 3.14.
2. PostgreSQL: una base de datos y un usuario propios, y `DATABASE_URL`. Las pruebas de concurrencia (sección 9) garantizan que dos turnos simultáneos no se aplican dos veces.
3. `manage.py migrate`, `manage.py createcachetable` (con `DJANGO_CACHE=db`) y `manage.py collectstatic`.
4. `manage.py check --deploy --fail-level WARNING`: no debe quedar ningún aviso que no hayas aceptado a sabiendas.
5. **Servidor de aplicaciones (por decidir):** la aplicación es síncrona y sirve tanto WSGI (`_core.wsgi`) como ASGI (`_core.asgi`). Su plazo por petición tiene que ser mayor que `OLLAMA_QUEUE_WAIT + OLLAMA_TIMEOUT` (sección 4).
6. **Servidor web delante (por decidir: nginx, Caddy…):** HTTPS, `/static/` desde `staticfiles/`, `/media/` desde `media/` (fotos de perfil e imágenes del mundo; Django no los sirve con DEBUG desactivado) y un límite de cuerpo algo mayor que el de Django (por ejemplo, 8 MB). Con `DJANGO_BEHIND_PROXY=True`, que fije siempre `X-Forwarded-Proto`.
7. **Comprobación de salud:** `GET /salud/` → 200 si responden la base de datos y la caché, 503 si no (el detalle va al registro, no a la respuesta). No llama al modelo. Va exenta de la redirección a HTTPS para que el balanceador pueda preguntar por HTTP. Su `Host` debe estar en `DJANGO_ALLOWED_HOSTS`.
8. **Copias de seguridad (por decidir dónde):** la base de datos con `pg_dump -Fc` y la carpeta `media/`, que guarda también los mapas e ilustraciones del mundo: sin ella, el contenido se queda sin imágenes. Una copia solo cuenta si se ha probado a restaurarla (`pg_restore` en una base vacía y `manage.py check`).
9. **La entrada (Turnstile):** las dos claves del widget en `.env` (arriba). Sin ellas, la web queda abierta a cualquier programa y `check --deploy` avisa (`main.W005`).
10. **Licencia OGL:** `check --deploy` avisa (`main.W004`) mientras su Sección 15 esté incompleta: no publiques hasta resolverlo (`docs/legal/ogl.md`).
