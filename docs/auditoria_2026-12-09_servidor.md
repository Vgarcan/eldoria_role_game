# Segunda auditoría: tras el traspaso al servidor (9 de diciembre de 2026)

Estado del proyecto después de las etapas 4a, 6 y 7 y del traspaso al servidor, antes de empezar la Etapa 4b. Continúa la [primera auditoría](auditoria_2026-12-09.md). Los códigos nuevos son **P** (producción), **T** (pruebas y CI), **E** (motor y mundo), **B** (backend y seguridad), **F** (frontend) y **D** (documentación e higiene). Los antiguos (M, S, U, H) conservan su significado.

## Resumen

**El código sigue sano; el servidor no.** Las promesas centrales se mantienen:

- **El motor manda.** Ninguna respuesta del modelo puede conceder efectos ni acciones del mundo.
- **Cada jugador solo ve lo suyo.** Todas las vistas, incluidas las nuevas de mundo, tienda y bolsa, filtran por dueño.
- **No se duplican dinero ni objetos** por concurrencia.

M1–M14 y S1–S14 siguen resueltos, con tres restos menores (B5, B8 y E6). Las traducciones están completas.

**Lo grave está en el despliegue.** Hoy la web pública:

1. **Está caída a ratos.** Sirve código mezclado de antes y de después de la 4a.
2. **No puede usar la base de datos.** `/salud/` responde 503.
3. **Funciona con `DEBUG=True`.** Los errores muestran a cualquiera la traza, las rutas y la configuración.
4. **Entrega archivos del proyecto directamente desde el disco.** Entre ellos, el documento fundacional, el manual en PDF y las plantillas.

**Además:**

- **La batería de pruebas y la CI están rotas** desde que se añadió WhiteNoise.
- **Hay un puñado de fallos baratos:** un error 500 en el admin, un consejo de error al revés, dinero infinito si se pone mal un precio, un sondeo sin fin…
- **Hay un problema de diseño:** el equipo puesto se guarda en dos sitios que el admin puede desincronizar.

**Recomendación:** antes de la 4b, una **Etapa 0 «Servidor en pie»** (al final de este documento). Lo urgente de ella, hoy mismo.

## Cómo se hizo

- **Tres revisiones independientes en paralelo:**
  - Motor y mundo.
  - Backend, narrador y seguridad.
  - Frontend, traducciones y documentación.
- **Revisión propia del servidor:**
  - Unidad systemd.
  - Configuración efectiva cargada sin mostrar secretos.
  - Registro de Gunicorn.
  - Configuración de nginx y Apache del panel.
  - Peticiones de solo cabecera contra el sitio público, para ver los códigos de estado sin descargar contenido.
- **Pruebas:**
  - Las 202 del motor pasan.
  - `ruff check .` sale limpio.
  - **La batería de Django no se pudo ejecutar** en este servidor (ver P2). Se descartó compilar un SQLite propio para las pruebas. Por eso, lo de Django se comprobó leyendo el código y reproduciendo piezas sueltas sin base de datos (scripts de comprobación aparte del proyecto). Lo que no se pudo reproducir va marcado «sin reproducir».
- **Sin cambios:** la auditoría no modificó código, configuración ni servicios.

---

## 1. Servidor y despliegue

| Código | Gravedad | Hallazgo | Comprobación |
|---|---|---|---|
| P1 | Crítica | **Código desplegado sin reiniciar Gunicorn.** El servicio arrancó a las 21:43 y el código de la 4a llegó a las 22:08. Cada worker importa los módulos según los va necesitando: unos son anteriores y otros posteriores, y no casan. | Registro del servicio: 78 `ImportError: cannot import name 'Carried'` y varios `ITEM_KINDS`. La traza que vio el autor muestra `INSTALLED_APPS` sin `world` |
| P2 | Crítica | **La base de datos no se puede abrir.** Sin `DATABASE_URL`, la aplicación usa SQLite, y el del sistema es la 3.34.1. Django 6.1 exige la 3.37. Además, a `db.sqlite3` le faltan cuatro migraciones (`game` 0010 y 0011, y `world` 0001 y 0002), y la base es de antes de la 4a | `/salud/` → 503. `check --deploy` y `manage.py test` terminan con `NotSupportedError`. Migraciones vistas en modo solo lectura |
| P3 | Alta | **Configuración de producción sin activar.** Valores efectivos: `DEBUG=True`; `DJANGO_HTTPS` y `DJANGO_BEHIND_PROXY` desactivados, así que no hay cookies `Secure` y Django cree que todo llega por `http`; caché local de cada uno de los 3 workers; correo por consola, con lo que no salen confirmaciones ni recuperaciones de contraseña | Configuración cargada sin mostrar secretos. La página de error pegada por el autor es la de `DEBUG` |
| P4 | Alta | **El servidor web entrega archivos del proyecto.** El proyecto vive dentro de la carpeta pública del dominio. La regla de estáticos del panel sirve desde el disco, sin pasar por Django, todo archivo terminado en `.txt`, `.html`, `.pdf`, `.docx`, `.js`, `.css`, `.png`… | Responden 200: `docs/Cronicas_…_v0.1.docx`, `docs/reglas/AE_Manual.pdf`, `docs/poc/…html`, las plantillas y `requirements.txt`. No salen `.env`, `db.sqlite3` ni `.git` (404/403), ni los `.py` |
| P5 | Media | **No hay procedimiento de actualización.** `staticfiles/` es de antes de la 4a (20:21) y difiere de `static/`. Faltaron `migrate`, `collectstatic` y el reinicio | Fechas y comparación de `staticfiles/css/pages/game.css` |
| P6 | Media | **Los límites de allauth ven a todos como un solo cliente.** Sin `ALLAUTH_TRUSTED_PROXY_COUNT` ni cabecera de IP de confianza, la IP del cliente es la del proxy local. Además, la caché de cada worker multiplica los límites por 3 | Sin reproducir. `app_settings.py` de allauth 65.23 (por defecto 0 proxies). Un atacante podría agotar el límite de intentos por IP de todo el sitio |
| P7 | Media | **`gunicorn` no está en `requirements.txt`.** La unidad systemd lo usa y está instalado en el `.venv`, pero una instalación nueva no arrancaría. WhiteNoise entró sin el registro de decisión que pide el README §13 | `pip freeze` |

**Arreglo de P4:** sacar el proyecto de la carpeta pública (por ejemplo, a `~/apps/`) y que el dominio solo haga de proxy hacia Gunicorn, con WhiteNoise o un `alias` a `staticfiles/`. Si se queda donde está, la alternativa es una regla del vhost que niegue todo lo que no sea `/static/` y `/media/`. Es más frágil, porque el panel puede regenerar el vhost.

## 2. Pruebas y CI

| Código | Gravedad | Hallazgo | Escenario |
|---|---|---|---|
| T1 | Alta | **WhiteNoise rompe la batería y la CI.** `settings_test.py` hereda `CompressedManifestStaticFilesStorage`, y la CI no ejecuta `collectstatic` | Sin manifiesto, todo `{% static %}` lanza `ValueError: Missing staticfiles manifest entry`, así que caen casi todas las pruebas de vistas en SQLite y en PostgreSQL. Con el manifiesto del servidor, fallan `main/tests.py:17` y `accounts/tests.py:40` porque las URL llevan huella. Arreglo: `StaticFilesStorage` en `settings_test` |
| T2 | Media | **Huecos de pruebas** de los hallazgos de abajo: | No se prueban: <br>• que el equipo de la bolsa y el del héroe coincidan (E1, E2); <br>• que `resolve_intent` solo lance `EngineError` con héroes incoherentes (E3); <br>• la dirección escudo → arma a dos manos (E4); <br>• el precio mínimo de tienda (E5); <br>• el admin de un lugar con mapa (B2); <br>• una respuesta del modelo que llega a gotas (B5); <br>• la E/S en la prueba de independencia del motor (E6). |

## 3. Motor y mundo

| Código | Gravedad | Hallazgo | Ejemplo comprobado |
|---|---|---|---|
| E1 | Media | **Cambiar en el admin el tipo de un objeto que alguien lleva puesto bloquea sus partidas.** `Item.clean` lo acepta. Después, `to_carried`/`to_state` lanzan `ValueError`, que no es un `EngineError`, y todos los turnos, incluido «quitarse», acaban en «Algo falló». Los de texto gastan antes una llamada al modelo | De espada a tesoro: `ValueError: espada_larga no se puede llevar puesto`. El recorrido completo del turno, sin reproducir |
| E2 | Media | **El equipo puesto se guarda en dos sitios que pueden no coincidir:** `Hero.armor/shield/weapon`, que es lo que usa el combate, e `InventoryItem.equipped` + `Item.base`, que es lo que enseña la bolsa. Se desincronizan editando el héroe en el admin, cambiando la `base` de un objeto puesto o cambiando la clave de un objeto de los packs | Con un escudo «fantasma», el héroe suma +2 de CA, no puede empuñar un arma a dos manos y no puede quitárselo nunca |
| E3 | Baja | **`HeroState` acepta estados que revientan a mitad de turno:** PX iguales o mayores que el umbral del nivel, clase desconocida, nivel por encima de 20 o un `Foe.damage` mal escrito. Se llega a ellos editando en el admin | Héroe de nivel 1 con 10 PX: cada golpe final da «Algo falló» |
| E4 | Baja | **Consejo al revés.** Al ponerse un escudo con un arma a dos manos empuñada, el texto dice «quítate antes el escudo» | `engine/actions.py:426` y `game/services.py:92`. Comprobado |
| E5 | Media (latente) | **Dinero infinito con un precio de tienda por debajo de lo que paga la venta (50 % del valor).** `ShopItem` no tiene `clean()`. Lo encontraron por separado dos revisores | Valor de 100 mc, precio de 40 mc y existencias ilimitadas: +990 mc por cada compra y venta de 99. El mundo de ejemplo no está afectado |
| E6 | Baja | **La prueba de independencia del motor no detecta E/S local:** `open()`, `os`, `pathlib`, `sqlite3`, `shutil` ni `pickle` | `forbidden_uses` sobre esos fragmentos devuelve `[]` |
| E7 | Diseño | **Quedan números de reglas fuera de `Ruleset`:** el 4d6 de los atributos, el mínimo de +1 PV al subir de nivel y el 1 / −1 PV de la estabilización. Además, `Intent` valida con `AE_RULESET` y no con el reglamento que recibe. El `cost` de `engine/catalog.py` no se usa y está duplicado en `world/migrations/0002` | Hoy no afecta porque solo existe `AE_RULESET` |

## 4. Backend, narrador y seguridad

| Código | Gravedad | Hallazgo | Escenario |
|---|---|---|---|
| B2 | Media | **500 en el admin al abrir un lugar con mapa o con zona.** `format_html('')` sin argumentos lanza `TypeError` en Django 6 (`world/admin.py:77`) | Abrir «Villa del Roble» del mundo de ejemplo. Comprobado. Arreglo: `format_html_join` |
| B3 | Media | **Una foto de perfil pequeña puede gastar mucha memoria.** Se aceptan hasta 40 Mpx y se descodifican enteros antes de reducirlos (`accounts/avatars.py`) | Un PNG de 128 KB y 6300×6300 px: unos 470 MB de pico y 2,5 s. Tres o cuatro subidas a la vez tumban un servidor pequeño |
| B5 | Baja | **El plazo total de Ollama no se cumple si la respuesta llega a gotas.** `read(65536)` espera a llenar el trozo y `_remaining()` solo se mira entre trozos (`narrator/ollama.py:269`) | Plazo de 2 s y 1 byte cada 0,5 s: 10 s. Caducan la plaza y la reserva, y se puede pasar el tope de llamadas simultáneas |
| B6 | Baja | **500 con un carácter NUL en la acción, en PostgreSQL.** El texto no pasa por un formulario y `_claim` solo captura `IntegrityError` | Sin reproducir: `text=hola%00` |
| B7 | Baja | **Huecos en los límites de uso:** un jugador puede ocupar todas las plazas del modelo con dos partidas; los reintentos de narración no cuentan; las acciones de botón y la creación de partidas no tienen tope | Filas de `Turn` y `Campaign` sin límite |
| B8 | Baja | **Las aclaraciones del intérprete no pasan la comprobación de cifras (S7).** Se muestran tal cual como voz del Maestro de Juego | «Encuentras 50 mo, ¿qué haces?». Solo afecta al propio jugador |
| B9 | Baja | **El límite de 6 MB no protege con ASGI:** Django lee el cuerpo antes del middleware. Con WSGI, que es lo que se usa hoy, sí protege | — |
| B10 | Baja | **El login del admin no tiene límite de intentos.** Los límites de allauth solo cubren `/accounts/` | — |
| B11 | Baja | **El admin de partidas permite dejarlas incoherentes.** `HeroInline` edita equipo, dinero y PV sin el motor, sin subir la revisión y sin bloqueo. Una partida creada sin héroe da 500 en `/partidas/` y en el perfil | Causa de E2 y E3 |

## 5. Frontend y experiencia

| Código | Gravedad | Hallazgo | Escenario |
|---|---|---|---|
| F1 | Media | **El sondeo de la narración no se detiene si hay errores.** `.catch(pollLater)` no cuenta intentos (`static/js/components/narration.js:16,41`) | Sin red, con la sesión caducada o con un 5xx, la pestaña pide la partida entera cada 2,5 s para siempre. La guía dice «40 veces como mucho». Comprobado |
| F2 | Media | **El recorte del mapa esconde parte de la zona «aquí».** `aspect-ratio: 2.4` junto con `preserveAspectRatio="… slice"` recorta la caja de `world/maps.py` | Con el mundo de ejemplo se ve el 68 % de la posada y el 75 % del almacén (cálculo con las cifras del ejemplo) |
| F3 | Baja | **Los botones desactivados no explican por qué.** `pointer-events: none` oculta su `title`, y «Comprar» sin dinero no dice nada | — |
| F4 | Baja | **La tienda escribe el tope de 99 a mano** en vez de usar `Ruleset.max_quantity` (regla 7) | Con más de 99 unidades, el error que se ve es el genérico «Petición no válida» |
| F5 | Baja | **Si falla el JS, el móvil se queda casi sin navegación.** `html.js` se marca antes de cargar los módulos. Con el manifiesto, los submódulos no llevan huella y el navegador puede mezclar versiones tras un despliegue | — |
| F6 | Baja | **El selector de idioma de la página 500 da 403:** la plantilla se pinta sin contexto y sin token CSRF | Reproducido renderizando la plantilla |
| F7 | Baja | **Restos de U17:** se mezclan «EXP» y «PX»; las referencias internas en español (`lobo_2`) se ven también en inglés; el historial se corta en 20 turnos sin avisar | — |
| F8 | Baja | **Las horas del chat salen en UTC**, sin la zona horaria del jugador | — |
| F9 | Baja | **Restos de U6 y U14:** el foco de los campos de texto tiene un contraste de 2,55:1 (WCAG pide 3:1), y hay unos 370 colores escritos a mano fuera de `variables.css` | — |

**Traducciones: sin problemas.**

- `tools/i18n.py check` → «Todo traducido».
- Los `.mo` recompilados son idénticos a los del proyecto.
- No hay entradas difusas ni «usted».
- El contenido del mundo tiene sus campos `_en`. Solo falta `Scenario.description_en`, que el jugador no ve.

## 6. Documentación e higiene

| Código | Gravedad | Hallazgo |
|---|---|---|
| D1 | Media | **El despliegue real no está documentado.** Las órdenes de la guía son de Windows (`.venv/Scripts/python.exe`), y los documentos siguen describiendo un despliegue pendiente: <br>• README: «Despliegue… pendiente». <br>• `operacion.md` §15: «por decidir», y los estáticos los sirve el servidor web. <br>• Roadmap: decisión 1, «Dónde desplegar». |
| D2 | Baja | **Afirmaciones desfasadas sueltas:** <br>• `operacion.md:173` (modelo y plazo del `.env`). <br>• Roadmap: «cada partida guarda su idioma». <br>• README: raíz `role_game/`, `tools/` sin `i18n.py` y árbol sin `locale/`. <br>• `operacion.md` §13 sin `legal.css`, `hero_attributes.html` ni `license.html`. <br>• `AGENTS.md`: lista de etapas hechas que no cuadra con el roadmap. |
| D3 | A confirmar | **Los PDF del manual (`docs/reglas/`) están en el repositorio de GitHub,** cuya privacidad falta confirmar. Ahora además se sirven en público (P4). La OGL cubre el contenido abierto, no la maquetación ni el arte del PDF. |

## 7. Bien hecho

- **Motor:** 20 000 rondas de combate aleatorias sin ninguna excepción ajena al motor ni ningún invariante roto. Se verificaron por script:
  - Los PV nunca bajan de −10.
  - Los PX ganados son la suma de los enemigos derrotados.
  - Ningún enemigo se derrota dos veces.
  - Las acciones del mundo, en todos sus casos límite.
- **Turno:**
  - Petición reclamada con unicidad.
  - Comprobaciones antes de gastar el modelo.
  - Partida, turno y héroe bloqueados al resolver.
  - Reserva de narración con un solo `UPDATE`.
  - Plazas del modelo entre procesos.
- **Seguridad web:**
  - CSRF en todos los POST.
  - Redirecciones solo hacia el propio sitio.
  - Sin `|safe` ni `mark_safe`.
  - Avatar recodificado a WebP con nombre aleatorio.
  - `.env` y `db.sqlite3` con permisos `600`.
- **Documentación:** el mapa de archivos, las rutas, las migraciones, las variables de entorno y el número de pruebas coinciden con el código.

---

## 8. Plan propuesto: Etapa 0 «Servidor en pie» (antes de la 4b)

**Urgente, hoy:**

1. **Cortar la exposición (P3, P4).**
   - `DJANGO_DEBUG=False`.
   - Sacar el proyecto de la carpeta pública, o, como mínimo, negar en el vhost todo lo que no sea `/static/` y `/media/`.
   - Mientras tanto, se puede dejar el sitio en mantenimiento.
2. **Base de datos (P2).** PostgreSQL, como recomienda el roadmap (decisión 1), o un SQLite 3.37 o posterior para el Python del servidor.
3. **Poner al día la base.** Copia de `db.sqlite3` → `migrate` (aplica `game` 0010–0011 y `world` 0001–0002; la 0011 da pack y 11 mo a los héroes existentes) → `collectstatic` → reinicio del servicio (P1, P5).
4. **Producción (P3).** `DJANGO_HTTPS=True` y `DJANGO_BEHIND_PROXY=True`, caché compartida, SMTP y `check --deploy` sin avisos.

**Después, en una tanda:**

5. **T1** (`STORAGES` en las pruebas) y **P7** (`gunicorn` en los requisitos). Que la CI vuelva a estar en verde.
6. **P6:** IP real del cliente para allauth. Ojo: delante hay un CDN además de nginx.
7. **Fallos baratos:** B2, E4, E5, F1, B6, B5 y B3.
8. **Documentar el despliegue real** y escribir un procedimiento de actualización: `git pull` → instalar requisitos → `migrate` → `collectstatic` → reinicio → `/salud/` (D1, D2).

**Antes o durante la 4b** (los NPC y las misiones van a cargar más el admin):

9. **Una sola fuente de verdad para el equipo puesto, y validaciones en el admin** (E1, E2, E3, B11).
10. **Resto:** B7, B8, B10, F2–F9, E6 y E7.

**Decisiones que necesito de ti:**

| # | Decisión | Recomendación |
|---|---|---|
| A | Base de datos del servidor | PostgreSQL. Ya está soportado y probado en la CI |
| B | Dónde vive el proyecto | Fuera de la carpeta pública del dominio; el vhost solo hace de proxy |
| C | ¿Cerrar el sitio público mientras se arregla? | Sí: una página de mantenimiento hasta terminar el punto 4 |
| D | PDF del manual en el repositorio (D3) | Confirmar que el repositorio es privado o sacarlos de git |

## 9. Intento de reparación de P2 (9 de diciembre de 2026, 22:39 GMT)

**Estado: detenido; P2 sigue abierto.** Se siguió la instrucción de detenerse ante una comprobación fallida. No se reinició Gunicorn ni se modificó la biblioteca SQLite del sistema o las otras webs.

- La unidad `gunicorn_rolegame.service` ejecuta `.venv/bin/gunicorn` desde este proyecto, con Python 3.14.3 (`/usr/local/bin/python3.14`). El proceso no tiene `DATABASE_URL` en su entorno y la configuración efectiva de Django usa `django.db.backends.sqlite3` con `db.sqlite3`. Su `sqlite3` original es **3.34.1**. El servicio seguía activo con el mismo PID 8108 y arranque de las 21:43:28 GMT al terminar la comprobación.
- Antes del intento: 202 pruebas del motor correctas, `ruff check .` limpio; las 552 pruebas de Django no podían crear la base de pruebas por `NotSupportedError: SQLite 3.37 or later is required (found 3.34.1)`. `migrate --plan` marcó `world` 0001–0002 y `game` 0010–0011; `makemigrations --check --dry-run` no detectó cambios.
- Se probó **solo dentro del `.venv` de Eldoria** `pysqlite3-binary==0.5.4.post2`. Incluye SQLite 3.51.1. Tanto `manage.py` como la entrada WSGI conectaron a la base con esa versión; la comprobación de integridad dio `ok`. La sustitución de `sqlite3` se hizo temporalmente en las entradas de Python del proyecto.
- Antes de migrar se creó una copia consistente con la API de backup de SQLite en `/home/lemon/eldoria_backups/db-20261209-223947.sqlite3`, **fuera de `public_html`**, propiedad de `lemon`, permisos `600` (directorio `700`). Tiene 241664 bytes, 19 tablas y 38 migraciones; `PRAGMA integrity_check` dio `ok`. SHA-256 del archivo de copia: `e0bc128229fae99f5c61c8555d8cbf5b11aa297fd208e98a82200a1d687386c3`.
- La primera migración (`world.0001_initial`) **falló**. La reproducción sobre otra copia aisló la causa: `AttributeError: 'pysqlite3.dbapi2.Connection' object has no attribute 'getlimit'`. Django 6.1 usa ese método durante la ejecución SQL de una migración. El error posterior `TransactionManagementError` es consecuencia del primero. Esta rueda de `pysqlite3` no es compatible con este camino de Django.
- La migración real quedó revertida: no hay tablas `world_*`, siguen pendientes las mismas cuatro migraciones y constan 38 migraciones aplicadas. `PRAGMA integrity_check` de la base real da `ok`. Aunque el archivo cambió a nivel binario al abrir y revertir la transacción, el volcado lógico de todas sus tablas y datos tiene el mismo SHA-256 en la base real y en la copia: `4734d0d7707a1ccfe9fa6aff1e675776d91ee5e2a032c1233473af946c9c89ee`.
- Se retiraron la integración temporal y `pysqlite3-binary` del entorno virtual; el código y `requirements.txt` quedaron como antes del intento. **No se aplicaron migraciones ni se reinició el servicio.** La comprobación HTTP actual de `/salud/` devuelve **503**. No procedía una comprobación de registros posterior a un reinicio, porque no hubo reinicio.

Para continuar hará falta un SQLite privado que exponga la API completa de `sqlite3` de Python 3.14 (por ejemplo, una biblioteca SQLite reciente enlazada únicamente al proceso de Eldoria), validado primero con una migración completa sobre una copia. Después habrá que repetir la copia de seguridad, migrar y comprobar el servicio.

## 10. Reparación de P2 y reinicio de Eldoria (9 de diciembre de 2026, 22:48 GMT)

**P2 resuelto; P1 resuelto por el reinicio.** Esta intervención continúa la sección 9. P3, P4 y la parte de estáticos de P5 siguen pendientes.

- Se descargó [SQLite 3.55.0 oficial](https://www.sqlite.org/download.html), archivo `sqlite-autoconf-3550000.tar.gz`, en una carpeta propia de `/tmp`. Su SHA3-256 coincidió con el publicado: `21ba795069fe2197759d1622c281c299e1953c6640c327bc5604e2b0a8367a27`. Se compiló como `lemon` con `--disable-static` y prefijo `/home/lemon/eldoria_private/sqlite-3.55.0`. La biblioteca compartida está en `lib/libsqlite3.so.0`, fuera de `public_html`. No se instalaron paquetes ni bibliotecas del sistema.
- Con `LD_LIBRARY_PATH` apuntando **solo en el proceso** a ese directorio, el `sqlite3` estándar del Python 3.14 de Eldoria declara **3.55.0** y su conexión ofrece `getlimit`. `ldd` confirma que `_sqlite3` enlaza con la biblioteca privada. El Python del sistema sin esta variable sigue declarando **3.34.1**. La unidad de Eldoria recibió únicamente `/etc/systemd/system/gunicorn_rolegame.service.d/10-private-sqlite.conf`; `systemd-analyze verify` aceptó la unidad y `systemctl show` confirmó la variable para ella. No se modificaron otras unidades.
- En una copia aislada de la base, `world.0001`, `world.0002`, `game.0010` y `game.0011` terminaron correctamente. La copia migrada pasó `PRAGMA integrity_check` (`ok`), tenía **42** migraciones registradas y las tablas del mundo. Antes de tocar la base real pasaron **552 pruebas de Django** (7 omitidas por requerir PostgreSQL), **202 pruebas del motor**, `ruff check .` y `tools/i18n.py check`. Para que la batería funcione sin `collectstatic`, `_core/settings_test.py` usa `StaticFilesStorage`, resolviendo T1.
- Se creó una copia nueva y consistente de la base real en `/home/lemon/eldoria_backups/db-20261209-224721-before-sqlite355.sqlite3`, fuera de `public_html`, con permisos `600` dentro de un directorio `700`. Tiene 241664 bytes, 19 tablas y 38 migraciones anteriores; `PRAGMA integrity_check` dio `ok`. SHA-256 del archivo: `e0bc128229fae99f5c61c8555d8cbf5b11aa297fd208e98a82200a1d687386c3`.
- Las cuatro migraciones terminaron **OK** en `db.sqlite3` real. La comprobación posterior dio SQLite 3.55.0, Django conectado, `PRAGMA integrity_check: ok`, **42** migraciones registradas, `migrate --plan` sin operaciones y `manage.py check` sin avisos. Los recuentos de usuarios, partidas, héroes y turnos existentes se conservaron (todos eran 0 antes y después en esta base). La migración `game.0011` no tuvo héroes existentes a los que asignar equipo o dinero.
- Se ejecutó `systemctl restart gunicorn_rolegame.service` y ningún otro reinicio. El nuevo proceso principal es 18107 (22:48:02 GMT); los tres workers cargaron `libsqlite3.so.3.55.0` desde la ruta privada, comprobado en `/proc/<pid>/maps`. `/salud/` por el puerto interno respondió **200**, cuerpo `{"status": "ok"}`. El registro reciente del servicio mostró el arranque de Gunicorn y los tres workers sin errores ni avisos; `journalctl -p warning..alert` no devolvió entradas nuevas.

El archivo adicional de systemd y la biblioteca compilada viven fuera de Git; la sección 15 de `docs/operacion.md` registra sus rutas y la variable necesaria para futuros comandos de Django. Falta resolver por separado los riesgos de producción P3 y P4 y actualizar los archivos estáticos (P5).
