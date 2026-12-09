# Roadmap

Plan de trabajo a partir de la [auditoría del 9 de diciembre de 2026](auditoria_2026-12-09.md). Los códigos entre paréntesis (M1, S2, U4…) remiten a sus hallazgos. Se actualiza al cerrar cada etapa.

## Dónde estamos

| Fase del README | Estado | Qué hay / qué falta |
|---|---|---|
| 0. Recuperación | Hecha | Visión, POC y referencias en `docs/` |
| 1. Base técnica | Hecha | Django, settings por entorno (desarrollo, pruebas y producción), usuario propio, allauth y aislamiento probado. Git en GitHub, PostgreSQL configurable y CI con Ruff; las pruebas de concurrencia pasan con PostgreSQL 16 en la CI (9-dic) |
| 2. Motor mínimo | En parte | Hecho: dados, héroe, combate por rondas contra varios enemigos con iniciativa, huida, pruebas de habilidad, PX y niveles, reparto de atributos, moribundo, descanso y reloj de juego. Falta: inventario, comercio y movimiento |
| 3. Aventura vertical | Sin empezar | No hay lugares, NPC, misiones ni encuentros |
| 4. IA real | Hecha (adelantada) | Adaptador Ollama, `qwen3.5:9b` elegido con banco de pruebas en español e inglés, trazas. Robustez hecha (9-dic): plazo total, tope de llamadas, límite por jugador, narración en segundo plano y defensas S7/S12 |
| 5. MVP web | En parte | Hecho (9-dic): rediseño fantasía del POC, cinco secciones, móvil con barra inferior, escritorio a tres columnas, pantalla de partida despejada y juego en español e inglés según el navegador. Falta: la prueba de extremo a extremo |

## Orden recomendado

```text
Etapa 1  Asegurar lo construido      ← HECHA (9-dic)
Etapa 2  Motor listo para el mundo   ← HECHA (9-dic)
Etapa 3  Bucle jugable en móvil      ← HECHA (9-dic), salvo revisión en móvil real
Etapa 4  Aventura vertical: Villa del Roble   ← necesita tu trasfondo
Etapa 5  Identidad visual del POC    ← HECHA (9-dic)
Etapa 6  IA robusta                  ← HECHA (9-dic), salvo ampliar el banco con casos del mundo (llega con la etapa 4)
Etapa 7  Producción                  ← casi hecha (9-dic): falta la Sección 15 de la OGL y decidir dónde desplegar
```

La etapa 2 iba antes que el mundo porque construirlo sobre los fallos de entonces los habría multiplicado. Por ejemplo, el combate solo admitía un enemigo.

---

## Etapa 1: Asegurar lo construido

**Objetivo:** que nada de lo que ya existe falle, se atasque o mienta. **Hecha el 9-dic.**

- [x] Poner el proyecto en git y hacer un primer commit (H1): hecho el 9-dic.
- [x] Repositorio remoto en GitHub (9-dic). Falta confirmar que es privado.
- [x] **Motor:**
  - [x] Resolver las acciones con una tabla explícita y rechazar las desconocidas (M2).
  - [x] Validar `Intent` al construirla y lanzar solo errores del motor (M3, M9).
  - [x] Recalcular el maná máximo al subir de nivel, nunca por debajo de 0, y llevar la regla "solo lanzadores" al motor (M1, M5).
  - [x] Victoria = el enemigo pasa de en pie a caído en esta ronda; la muerte a 0 de los monstruos pasa al motor (M4).
  - [x] Limitar los PV a −10 dentro del motor para que eventos y BD coincidan (M6).
  - [x] Validar `HeroProgress`, `HeroState` y `Ruleset`; hacer inmutables los diccionarios (M7, M8).
- [x] **Servicio de turnos:**
  - [x] Comprobar revisión y muerte **antes** de llamar al modelo (S1, en parte).
  - [x] Un solo turno en curso por partida (S1, en parte).
  - [x] Separar "el narrador no está disponible" de "no te he entendido" (S5).
  - [x] Marcar como fallidos los turnos atascados y añadir el botón "Reintentar narración" (S2, U5).
  - [x] Guardar el héroe con bloqueo y solo los campos cambiados (S3).
- [x] **Errores 500:**
  - [x] `revision` fuera de rango (S9).
  - [x] Doble envío de habilidades (S10).
  - [x] Alta de usuario en el admin (S11).
  - [x] Numeración de `spawn_foe` (S13).
- [x] **Configuración:**
  - [x] SQLite en modo `IMMEDIATE` con espera, para que dos pestañas no den error (S4).
  - [x] `LOGGING` para que los errores queden registrados con DEBUG desactivado (S6).
- [x] **Pruebas:**
  - [x] Que la prueba de independencia del motor detecte `urllib` y `socket` (M14). Ahora analiza el código (AST) y también detecta `http`, `ssl`, `asyncio`, `subprocess`, `importlib`, `__import__`, `exec` y `eval`.
  - [x] Pruebas de cada fallo anterior: `engine/tests/test_hardening.py` y `game/test_hardening.py`.

**Terminado cuando:** cada hallazgo de la lista tiene una prueba que antes fallaba y ahora pasa, y ningún turno puede quedarse atascado sin salida.

## Etapa 2: Motor listo para el mundo

**Objetivo:** que el motor soporte lo que pedirá la aventura sin reescribirse cada vez. **Hecha el 9-dic.**

- [x] Todos los números del reglamento en `Ruleset` (`engine/ruleset.py`), incluidos los umbrales de muerte, el dado de PV, las dificultades y el tiempo de cada acción. Se validan al crear el reglamento (M10).
- [x] Cálculo de CA, ataque y daño dentro del motor a partir del equipo (`Loadout` y `combat_profile`). Django solo guarda el equipo y los atributos (M11).
- [x] **Estado de encuentro** (`engine/combat.py`): varios enemigos, iniciativa al empezar el combate que dura hasta el final, acciones extra por nivel y todos los enemigos en pie atacan por orden (M12). La iniciativa se guarda en el héroe y en cada enemigo (migración `game 0008`).
- [x] Acción **huir**: Atletismo contra 15 antes de que nadie actúe. Si sale bien, escapa sin daño y los enemigos se quedan atrás sin dar PX. Si falla, pierde la ronda y le atacan todos. Botón «Huir» en combate.
- [x] Repartir puntos de atributo: pantalla «Atributos», enlazada desde la ficha cuando hay puntos. El maná máximo se recalcula; los PV máximos no.
- [x] La dificultad la decide el motor: 15 por defecto, y el modelo solo puede subirla a 20 (S7). El esquema del modelo ya no ofrece 10. Prompts `v6`.
- [x] Coste de tiempo en cada resultado (`elapsed_seconds`) y reloj de la partida (`Campaign.elapsed_seconds`), que la escena muestra como «Día 1, 08:10». Duraciones provisionales hasta diseñar la jornada.
- [x] Interpretaciones de M13 decididas y documentadas (`docs/reglas_aventuras_epicas.md`, puntos 7 y 26 a 28): mejor de FUE y DES con arma ligera, ×2 solo de FUE positiva a dos manos, daño mínimo 1, y el +2 del pícaro solo cuerpo a cuerpo, como en el manual.

**Terminado cuando:** un combate contra dos lobos con iniciativa y una huida funciona con pruebas deterministas. Cumplido: `engine/tests/test_combat.py` (`TwoWolvesScenarioTests`) juega tres rondas con dados fijos (iniciativa, ataque, huida fallida y huida con éxito), y `game/test_combat.py` prueba lo mismo guardado en la base de datos.

## Etapa 3: Bucle jugable en móvil

**Objetivo:** que jugar una partida en el móvil sea cómodo. Se hizo el 9 de diciembre junto con la etapa 5, ya con la identidad visual del POC.

- [x] Tras actuar, volver al formulario; mini-ficha arriba y compositor fijo abajo (U1).
- [x] Indicador "El Maestro de Juego está narrando…" y botón bloqueado mientras se procesa (U4).
- [x] Pantalla de habilidades en filas apiladas, con etiquetas y contador de puntos (U2).
- [x] Nombres de habilidad en los resultados, textos largos sin romper la página y saltos de línea respetados (U8, U7).
- [x] Errores junto al formulario sin perder el texto escrito, y rechazos mostrados una sola vez (U9).
- [x] Componente "tirada" legible con color de éxito o fallo (U10).
- [x] Estados moribundo y muerto visibles, con botón de nueva partida (U12).
- [x] Portada con registro, entrar y continuar partida (U15); formulario de partida en español con campos raciales según la raza (U16).
- [x] Foco visible y menú móvil que funcione sin JS (U6, U13).
- [ ] Revisión en un móvil real a 360 px (las capturas se hicieron con emulación a 390 px).

**Terminado cuando:** a 360 px se puede crear un héroe, repartir habilidades, combatir y descansar sin hacer scroll para encontrar el formulario.

## Etapa 4: Aventura vertical, Villa del Roble

**Objetivo:** la "definición de terminado del MVP" del README: crear un héroe, investigar los cazadores desaparecidos, hablar con Borin, comprar suministros, explorar, resolver la misión y retomar la partida.

**Necesita de ti:** el trasfondo de Villa del Roble, como mínimo lugares, NPC con su papel y la estructura de la misión con sus pistas y su final. El motor no inventará contenido.

- [ ] **Modelos del mundo:**
  - [ ] Lugares y conexiones.
  - [ ] NPC.
  - [ ] Definición y progreso de misiones.
  - [ ] Estado del mundo por partida.
- [ ] **Acciones nuevas:** moverse, hablar con un NPC e investigar pistas.
- [ ] **Encuentros** que aparecen según el lugar (adiós a `spawn_foe` como única fuente).
- [ ] **Inventario y comercio** (la "Bolsa"): objetos, dinero, comprar y vender, y cambiar de equipo.
- [ ] **Botín y economía,** según tu decisión.
- [ ] **Escena de apertura y acciones sugeridas** (U11). Ya hay ideas rápidas genéricas en el cuadro de acción; falta la escena de apertura con contenido propio.
- [ ] **Misión cerrable,** con recompensa decidida por el motor.

**Terminado cuando:** una partida completa de la misión se puede jugar de principio a fin con el narrador falso y también con Ollama.

## Etapa 5: Identidad visual del POC

- [x] Extraer las ilustraciones y la textura del POC a `static/imgs/`; portar sus colores (U3).
- [x] Componentes del POC:
  - [x] Panel ornamentado.
  - [x] Burbujas de chat (narrador y jugador).
  - [x] Barra de PX.
  - [x] Barras de atributos.
  - [x] Navegación inferior en móvil.
- [x] Las cinco secciones del README (Chat, Mundo, Héroe, Bolsa, Diario). Bolsa y parte de Mundo muestran estados vacíos hasta la etapa 4.
- [x] Turnos sin recargar la página (9-dic): envío por `fetch` y sustitución de los paneles con la pantalla que devuelve el servidor, con envío normal como respaldo.
- [x] Consulta periódica de la narración pendiente (README §9), hecha en la Etapa 6 (9-dic): la página pide la narración sola y, si otra petición la está haciendo, consulta hasta que llega (`static/js/components/narration.js`).
- [x] Limpieza de modularidad CSS y páginas 404/500 propias (U14).
- [x] Trato de «tú» en los textos de allauth y en los de Django que ve el jugador (9-dic, U17): catálogo `locale/es` de sobrescrituras. Guía operativa, sección 14.
- [x] Diseño de escritorio con varios paneles: tres columnas desde 1200 px. Aprobado (9-dic).
- [x] Pantalla de partida despejada (9-dic): la escena lleva encima el lugar y el turno y se puede plegar, cuadro de acción compacto, enemigos primero y numerados en combate, tarjeta del héroe en horizontal, paneles más densos y cabecera más fina.
- [x] Juego en español e inglés según el navegador (9-dic): textos de la web, Maestro de Juego (falso y Ollama), nombres del reglamento y JS. Cada partida guarda su idioma. Guía operativa, sección 14.
- [x] Selector de idioma ES / EN en la cabecera y idioma guardado en el perfil (9-dic): manda en la web y en el Maestro de Juego, que entiende los dos idiomas y responde en el elegido. Se fija al registrarse.
- [x] Perfil del jugador (9-dic): foto (recodificada, sin metadatos), KPI y aventuras recientes; ajustes de foto e idioma.
- [x] Traducciones al inglés aprobadas (9-dic), incluida «Villa del Roble» → «Oak Village».

## Etapa 6: IA robusta

**Objetivo:** que el Maestro de Juego aguante a varios jugadores y no pueda conceder ni contar nada que el motor no haya decidido. **Hecha el 9-dic**, salvo el banco con casos del mundo, que depende de la etapa 4.

- [x] Límite de turnos por usuario: 12 por minuto y 500 al día por defecto (`GAME_TURNS_PER_MINUTE`, `GAME_TURNS_PER_DAY`), sumando todas sus partidas y también los rechazos (`game/limits.py`).
- [x] Tope de llamadas simultáneas a Ollama (`OLLAMA_MAX_CONCURRENT`, 2 por defecto): plazas en la base de datos (`ModelSlot`), válidas entre procesos, con espera máxima (`OLLAMA_QUEUE_WAIT`) y caducidad si el proceso muere.
- [x] Plazo total por llamada inferior al del servidor web (S1): `OLLAMA_TIMEOUT` es el plazo de toda la operación, reintento y lectura incluidos. Cada petición de la página hace como mucho una llamada al modelo. `manage.py check` comprueba los valores (guía operativa, sección 4).
- [x] Narración en segundo plano que la página consulta: el envío devuelve el resultado mecánico y la página pide la narración aparte, con una reserva por turno para que solo una petición llame al modelo (migración `game 0009`).
- [x] Texto del jugador enviado como dato escapado y comprobación de que la narración no contradice los hechos (S7): texto y nombre del héroe como cadenas JSON, nombre del héroe solo con letras, una narración con cifras ajenas a los hechos se sustituye por los hechos, y con varios enemigos iguales el objetivo lo dice el jugador (si no, se pregunta). Prompts `v7`.
- [x] Validar el esquema completo antes de normalizar (S12): campos desconocidos, tipos, valores y longitudes. Respuestas de más de 1 MB se cortan.
- [ ] Ampliar el banco de pruebas con casos del mundo (NPC, lugares, compras) y repetirlo al cambiar prompts o modelo. Llega con la etapa 4.
- [x] Banco de pruebas también en inglés: 11 acciones y 2 narraciones, incluidos dos lobos con «I attack the wolf» y «I attack wolf 2». Resultado con `v7`: 99/99 intenciones y 7/7 narraciones fieles (guía operativa, sección 7). El intérprete ve ahora los enemigos con el número que ve el jugador («lobo_2 (Lobo 2)»).
- [x] Revisar la conexión con Ollama: recomendaciones en la guía operativa (sección 4: cortafuegos, o proxy con HTTPS y token), clave opcional `OLLAMA_API_KEY` enviada como `Bearer` y avisos `game.W001`/`W002` de `manage.py check`.

**Terminado cuando:** con Ollama lento o caído, varios jugadores a la vez no bloquean el servidor ni pierden resultados, y el modelo no puede colar cifras, reglas ni objetivos. Cumplido con pruebas deterministas: `game/test_robust_ai.py` y la parte de Etapa 6 de `narrator/tests.py`.

## Etapa 7: Producción

**Objetivo:** que el mismo código se pueda desplegar con seguridad y que cada cambio se compruebe solo. **Casi hecha el 9-dic:** lo que falta depende del manual de *Aventuras Épicas* y de dónde se despliegue.

- [x] PostgreSQL y pruebas de concurrencia reales (H4): `DATABASE_URL` (psycopg 3) y `game/test_postgres.py`, que lanza peticiones simultáneas en hilos: dos turnos de la misma partida, el mismo turno dos veces, peticiones duplicadas, reparto de puntos desde dos pestañas, plazas del modelo, narración y aparición de enemigos. Corren en la CI con PostgreSQL 16 y en local con `TEST_DATABASE_URL`. Pasaron las siete en la primera ejecución de la CI (9-dic, PostgreSQL 16.16).
- [x] Settings de producción por entorno (S8): SMTP, cookies seguras, HTTPS/HSTS, proxy, `CSRF_TRUSTED_ORIGINS` y caché compartida (`DJANGO_CACHE=db`). Con una configuración completa, `check --deploy` sale sin avisos. Comprobaciones propias para SQLite, caché local, remitente @localhost y licencia (`main/checks.py`). Los estáticos y `media/` los sirve el servidor web (guía operativa, sección 15).
- [x] Settings de pruebas propios en vez de `'test' in sys.argv` (S14): `_core/settings_test.py`, que elige `manage.py test`.
- [x] CI (H5): `.github/workflows/ci.yml` con Ruff, migraciones, traducciones, motor sin Django, batería con SQLite y con PostgreSQL, y `check --deploy --fail-level WARNING`. Ruff configurado en `ruff.toml`; el código ya pasa. La primera ejecución destapó dos fallos de la propia CI, ya corregidos: una prueba que daba por hecho SQLite y una clave demasiado corta para `check --deploy`.
- [ ] Cumplimiento OGL (H8). Hecho: `LICENSE-OGL.txt` con el texto literal, página `/licencia/` enlazada desde el pie y aviso `main.W004` mientras falte algo. Falta: copiar la Sección 15 del manual (y las de Microlite20 y Microlite74), la línea propia y aprobar qué es contenido abierto y qué Identidad de Producto (`docs/legal/ogl.md`).
- [ ] Despliegue. Hecho: comprobación de salud `/salud/` y pasos en la guía operativa (sección 15). Falta, según dónde se despliegue: servidor de aplicaciones, servidor web con HTTPS y copias de seguridad probadas.
- [ ] `media/` (fotos de perfil). Hecho: límite de 6 MB por petición (413 antes de leerla). Falta, con el despliegue: servirla desde el servidor web y sus copias de seguridad.

---

## Decisiones que necesito de ti

| # | Decisión | Mi recomendación |
|---|---|---|
| 1 | Dónde desplegar: servidor, dominio y proveedor de correo SMTP | Un VPS pequeño con PostgreSQL y Caddy (HTTPS automático) basta para empezar; Ollama en su máquina, accesible solo desde ese servidor |
| 2 | Versión de Django y Python (H3) | Seguir con Django 6.1 y Python 3.14 en desarrollo y pasar a la próxima LTS (6.2, prevista para abril de 2027) antes de producción |
| 3 | Pydantic, httpx, pytest y Bootstrap, que el README proponía y no se usan (H3) | No añadirlos: la validación propia, `urllib`, `unittest` y el CSS propio cubren lo necesario sin dependencias |
| 4 | Contenido de Villa del Roble para la etapa 4 | Que me pases una lista: lugares, NPC (nombre, papel, qué sabe), misión (pistas y final) |
| 5 | Reglas abiertas | Ver lista siguiente |
| 6 | OGL: la Sección 15 del manual, el titular de nuestra línea y qué declarar como Identidad de Producto (`docs/legal/ogl.md`) | Pon los PDF del manual en `docs/reglas/` y aprueba el borrador de `docs/legal/ogl.md` |

**Reglas abiertas** (detalle en `docs/reglas_aventuras_epicas.md`):

- Contenido real de los "packs" de equipo del manual (hoy hay kits provisionales).
- Tope de nivel por habilidad.
- PX por monstruo (hoy el lobo da 3) y bono de iniciativa de cada monstruo (hoy +0).
- Jornada y acciones diarias: cuántas, qué cuesta descansar y cuándo se regeneran. El reloj ya existe; las duraciones de cada acción son provisionales.
- Botín y economía: dinero inicial, precios y recompensas.
- Reparto de atributos: ¿manual o automático por clase como ahora?
