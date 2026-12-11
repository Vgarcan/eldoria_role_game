# Instrucciones para la IA que trabaje en este proyecto

Léelo entero antes de tocar nada. Si algo de aquí choca con lo que pida la persona en la conversación, manda la persona.

## 1. Qué es esto

**Crónicas de Eldoria**: un juego de rol narrativo de fantasía para móvil.
- **Partes:**
  - `engine/`, el motor de reglas, en Python puro.
  - Django, que guarda el estado y sirve la web.
  - `narrator/`, un Maestro de Juego con IA (Ollama) que interpreta lo que escribe el jugador y narra el resultado.
- **Versiones:** Django 6.1 y Python 3.14.
- **Reglas del juego:** las del manual «Aventuras Épicas» (OGL 1.0a).

**Dónde estamos:**
- Hechas las etapas 1, 2, 4a, 5 y 6, y la 3 salvo la revisión en un móvil real. La 4a trajo el mundo reutilizable, el movimiento, el inventario, el comercio y el equipo.
- La Etapa 7 (producción) está casi hecha: falta la Sección 15 de la OGL y terminar el despliegue. El estado real del servidor está en la segunda auditoría. Toda la web pasa por una entrada con Cloudflare Turnstile (`main/turnstile.py`, guía operativa §15): sin sus claves no hace nada, y las pruebas nunca llaman a Cloudflare.
- **Lo siguiente es la Etapa 4b:** una aventura completa en Villa del Roble, con NPC, misión, encuentros según el lugar y botín. Sus tareas y el criterio de «terminado» están en [docs/roadmap.md](docs/roadmap.md), sección «Etapa 4b».
- **La 4b empezó por el editor del mundo en la web** (decisión 7 del roadmap, 10-dic): el **Taller del autor** (`/taller/`, app `taller`). Ya cubre todo el mundo: lugares con su zona en el mapa y sus caminos (y borrarlos), imágenes, objetos, tiendas y escenarios; el admin queda para casos raros. Su parte «Juego» (`/taller/juego/`) vigila el servicio: si Ollama responde, partidas en juego y narraciones sin contar; solo lee. Aún no hay historia: el autor quizá deje que los jugadores creen las suyas, así que **todo tiene que ser reutilizable** y no depender de una historia concreta. Quién puede qué se decide solo en `taller/access.py`.

**La visión del autor, que guía el diseño:**
- Eldoria es una península con cuatro reinos.
- Hay un mapa grande donde se registran los lugares: reino → ciudad → edificio (casa, posada, castillo, cueva…) → estancia. Cada lugar se ve en el juego como un recorte del mapa del lugar de fuera.
- Imágenes, objetos, NPC e historias son piezas reutilizables.
- El administrador lo crea y edita todo sin tocar código: en el Taller del autor (`/taller/`) lo que ya tiene y en el admin de Django lo demás.

**El proyecto se ha movido a un servidor y el autor ha hecho cambios después de la Etapa 4a.**
- No des por buena la documentación sin comprobarla. Empieza por `git log`, `git status` y los cambios recientes.
- Pasa las pruebas antes de cambiar nada.
- Si el código y la documentación no coinciden, díselo a la persona y pregúntale cuál vale.

## 2. Cómo leer la documentación

En este orden:

| Orden | Documento | Para qué |
|---|---|---|
| 1 | [README.md](README.md) | Visión general, puesta en marcha y estado. |
| 2 | [docs/roadmap.md](docs/roadmap.md) | Qué está hecho, qué falta y en qué orden; las decisiones pendientes están al final. |
| 3 | [docs/operacion.md](docs/operacion.md) | **La guía de referencia.** Cómo encaja todo (§1), mapa de archivos (§2), cómo va un turno (§6), recetas para cambiar cosas (§8), pruebas (§9), migraciones (§11), problemas (§12), idiomas (§14) y producción (§15). |
| 4 | [docs/mundo.md](docs/mundo.md) | El sistema del mundo: lugares, mapas y recortes, movimiento, objetos, tiendas, escenarios y quién decide qué. Al final, lo que falta. |
| — | [docs/demo.md](docs/demo.md) | La demo (`manage.py seed_demo`): mundo, cuentas y partidas de prueba, para SQLite y PostgreSQL. Contenido de demostración, no del autor. |
| — | [docs/guia_taller.md](docs/guia_taller.md) | Guía del Taller del autor con capturas: cómo se usa, qué protege, qué hay y qué no. Si cambias una pantalla del taller, actualiza su captura (`docs/img/taller/`). |
| 5 | [docs/reglas_aventuras_epicas.md](docs/reglas_aventuras_epicas.md) | Qué reglas del manual están programadas, dónde vive cada una y **cómo se resolvió cada ambigüedad**. No reinterpretes una regla que ya está decidida ahí. |
| — | `docs/reglas/`, `docs/references/` | El manual y el material de origen. |
| 6 | [docs/auditoria_2026-12-09_servidor.md](docs/auditoria_2026-12-09_servidor.md) | **Segunda auditoría**, tras el traspaso al servidor: hallazgos abiertos con código (P, T, E, B, F, D) y un plan («Etapa 0» y tandas). Consúltala antes de tocar algo que salga en ella. Lo ya corregido está en el roadmap, «Correcciones de la segunda auditoría»: a 10-dic quedan los puntos del servidor (P3–P6, D1, D2), que el autor confirme D3, B9 (solo afecta si se sirve con ASGI) y unificar los colores de F9. |
| — | `docs/auditoria_2026-12-09.md` | La primera auditoría. Casi todo lo que encontró ya está resuelto en el roadmap. |
| — | `docs/legal/ogl.md` | Lo que pide la licencia OGL antes de publicar. No es prioritario. |
| — | `docs/poc/`, el `.docx` fundacional | Historia del proyecto. Solo para contexto. |

## 3. Reglas de arquitectura (no las rompas)

1. **El motor es puro.** `engine/` no importa Django ni hace E/S: recibe datos congelados y devuelve un `TurnOutcome`. Los dados y las reglas viven solo ahí.
2. **Quién decide qué:**
   - La IA solo **interpreta** (texto → intención) y **narra** (hechos → prosa).
   - Nunca decide resultados, daños, precios ni recompensas: eso lo hace el motor.
   - El narrador no inventa hechos. Las líneas de hechos salen de `narrator/facts.py`.
3. **El turno se aplica en una sola transacción:**
   - Con la partida y el héroe bloqueados y comprobando la revisión.
   - Es idempotente por `request_id`.
   - Detalle en `docs/operacion.md` §6.
4. **Las acciones del mundo solo llegan desde botones.**
   - `move`, `buy`, `sell`, `equip` y `unequip` se construyen con `submit_action`.
   - El intérprete no puede proponerlas: `validate_intent` las rechaza.
   - Se narran sin el modelo.
   - No se permiten en combate.
5. **Contenido y estado van separados:**
   - **Contenido:** la app `world` (lugares, mapas, objetos, tiendas) se edita en el admin y es igual para todas las partidas.
   - **Estado:** el lugar, el inventario y las compras son de cada partida.
   - Cada dato vive en un solo sitio. Por ejemplo, lo que lleva puesto el héroe solo está en su inventario (`InventoryItem.equipped`); no le añadas otro campo que lo repita.
6. **El dinero se guarda en cobre** (1 mo = 10 mp = 100 mc).
7. **Valores de reglas, en un solo sitio:** van en `Ruleset` o en el catálogo, nunca sueltos por el código.
8. **El motor no inventa contenido de historia.** El trasfondo, los NPC y las misiones los pone el autor. Si te falta, pídelo; no rellenes con contenido inventado como si fuera definitivo.
9. **Todo texto visible va en español y en inglés.**
   - Los textos de la interfaz pasan por i18n (`locale/en`).
   - El contenido tiene campos `_en`.
   - Al jugador se le trata de **tú**.

## 4. Reglas de trabajo

- **Responde siempre en español.**
- **Documentación al día:** al terminar cada etapa o cambio relevante, actualiza `docs/operacion.md`, `docs/roadmap.md` y `README.md`, y también `docs/mundo.md` o las reglas si les afecta. Comprueba en el código lo que escribas; no documentes de memoria.
- **Ramas:**
  - `main` es lo que corre en el servidor.
  - El desarrollo se hace en ramas propias, como `etapa-4b`, y llega a `main` cuando el autor lo decide.
  - Antes de empezar, trae lo nuevo de `main`, porque en el servidor también se hacen cambios.
- **Nada de commits ni push** salvo que te lo pidan: el autor los hace. Al terminar, propón un mensaje de commit.
- **Migraciones:**
  - Créalas y pruébalas.
  - No ejecutes `migrate` contra la base de datos real del autor sin permiso; usa una base de pruebas aparte.
  - Si una migración cambia datos existentes, dilo claramente.
- **Pruebas** (ver `docs/operacion.md` §9):
  - Todo cambio lleva pruebas. Antes de dar algo por terminado deben pasar todas, y `ruff check .` debe salir limpio.
  - En CI solo se usa `ruff check`, no `ruff format`.
  - Las pruebas **nunca** llaman al Ollama real: usan el narrador falso.
  - Las de concurrencia necesitan PostgreSQL.
- **Comprueba las traducciones:** que no quede ninguna cadena sin traducir y que el `.mo` esté compilado.
- **Pantallas:** se diseñan primero para móvil (unos 390 px). Si cambias la interfaz, revísala de verdad en el navegador.
- **Pregunta antes de decidir por el autor** en lo que sea suyo: contenido, precios, reglas ambiguas o prioridades. Si hay un valor provisional, márcalo como tal en la documentación.

## 5. Seguridad y privacidad

- **No leas ni muestres `.env`** ni ningún secreto: claves, contraseñas, URL de bases de datos.
- Cuando muestres salidas de Ollama o de la base de datos, **tapa URL, IP y cadenas de conexión**.
- No pongas datos personales del autor ni de terceros en código, documentos, mensajes de commit ni peticiones a servicios externos.
- En ejemplos, usa dominios de ejemplo (`eldoria.example.com`, `ollama.example`).
- Lo que llega del jugador o del modelo es entrada no fiable: se valida siempre en el motor y en los servicios.
- Lo que se descarga de internet va en su propia carpeta y se trata como no fiable.

## 6. Primeros pasos recomendados

1. Lee la sección 2 en el orden indicado.
2. Revisa `git log` y `git status` para ver lo que cambió el autor en el servidor.
3. Pasa las pruebas y `ruff check .`, y anota lo que falle sin arreglarlo todavía.
4. Resume a la persona en qué estado está el proyecto y qué difiere de la documentación.
5. Pregúntale qué sigue en el taller (o en la 4b) y si ya tiene el trasfondo de Villa del Roble y el mapa de la península.
