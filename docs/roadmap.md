# Roadmap

Plan de trabajo a partir de la [auditoría del 9 de diciembre de 2026](auditoria_2026-12-09.md). Los códigos entre paréntesis (M1, S2, U4…) remiten a sus hallazgos. Se actualiza al cerrar cada etapa.

## Dónde estamos

| Fase del README | Estado | Qué hay / qué falta |
|---|---|---|
| 0. Recuperación | Hecha | Visión, POC y referencias en `docs/` |
| 1. Base técnica | Hecha | Django, settings por entorno (desarrollo, pruebas y producción), usuario propio, allauth y aislamiento probado. Git en GitHub, PostgreSQL configurable y CI con Ruff; las pruebas de concurrencia pasan con PostgreSQL 16 en la CI (9-dic) |
| 2. Motor mínimo | Hecha | Dados, héroe, combate por rondas contra varios enemigos con iniciativa, huida, pruebas de habilidad, PX y niveles, reparto de atributos, moribundo, descanso y reloj de juego. Desde la Etapa 4a (9-dic), también movimiento, inventario, comercio y cambio de equipo |
| 3. Aventura vertical | En parte | Hecho (Etapa 4a, 9-dic): sistema de mundo reutilizable con lugares, mapas con recortes, caminos, objetos, tiendas y escenarios, más un mundo de ejemplo ([docs/mundo.md](mundo.md)). Falta: NPC, misiones, encuentros y el contenido de verdad |
| 4. IA real | Hecha (adelantada) | Adaptador Ollama, `qwen3.5:9b` elegido con banco de pruebas en español e inglés, trazas. Robustez hecha (9-dic): plazo total, tope de llamadas, límite por jugador, narración en segundo plano y defensas S7/S12. Narrador con escena (10-dic, prompts `v8`: 126/126 intenciones y 14/14 narraciones fieles con el modelo real) |
| 5. MVP web | En parte | Hecho (9-dic): rediseño fantasía del POC, cinco secciones, móvil con barra inferior, escritorio a tres columnas, pantalla de partida despejada y juego en español e inglés según el navegador. Falta: la prueba de extremo a extremo |

## Orden recomendado

```text
Etapa 1  Asegurar lo construido      ← HECHA (9-dic)
Etapa 2  Motor listo para el mundo   ← HECHA (9-dic)
Etapa 3  Bucle jugable en móvil      ← HECHA (9-dic), salvo revisión en móvil real
Etapa 4a Mundo reutilizable, movimiento, inventario y comercio   ← HECHA (9-dic)
Etapa 4b Aventura vertical: Villa del Roble   ← necesita tu trasfondo
Etapa 5  Identidad visual del POC    ← HECHA (9-dic)
Etapa 6  IA robusta                  ← HECHA (9-dic), salvo ampliar el banco con casos del mundo (llega con la etapa 4)
Etapa 7  Producción                  ← casi hecha (9-dic): falta la Sección 15 de la OGL y decidir dónde desplegar
Auditoría 2 (tras el traspaso)       ← fallos rápidos, equipo puesto, motor y backend HECHOS (10-dic); falta la interfaz y lo del servidor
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

Se divide en dos partes. La 4a construye el sistema y no necesita contenido. La 4b lo llena con el trasfondo.

### Etapa 4a: Mundo reutilizable, movimiento, inventario y comercio

**Hecha el 9-dic.** Diseño y receta para construir la península: [docs/mundo.md](mundo.md).

- [x] **App `world`** con el contenido, igual para todas las partidas y editable en el admin:
  - [x] Lugares jerárquicos: región, reino, ciudad, paraje, edificio y estancia.
  - [x] Imágenes reutilizables (mapas, ilustraciones, retratos y objetos), con su ancho, alto y autoría.
  - [x] Caminos entre lugares.
  - [x] Catálogo de objetos con nombre en los dos idiomas, imagen, valor y base mecánica del manual.
  - [x] Tiendas con precio y existencias.
  - [x] Escenarios con su lugar de inicio.
- [x] **Mapas:** cada lugar se registra en el mapa del lugar de fuera, y el juego enseña el mapa entero o el recorte de su zona (`viewBox` de SVG, sin generar imágenes). Vista previa en el admin.
- [x] **Estado por partida:** lugar actual, dinero, inventario con lo puesto y compras por tienda. El contenido no cambia al jugar.
- [x] **Acciones nuevas en el motor:** `move`, `buy`, `sell`, `equip` y `unequip`.
  - [x] Validadas como las demás, con códigos de error propios.
  - [x] Rechazadas con enemigos en pie.
  - [x] Cada una con su tiempo de juego.
  - [x] Llegan de botones y el intérprete no puede proponerlas (S7). Se resuelven sin llamar al modelo y no cuentan para el límite de acciones.
- [x] **Bolsa:** dinero e inventario, con botones para equiparse y quitarse cada pieza.
- [x] **Mundo:** lugar actual con su mapa o recorte, caminos con su duración y botón «Ir», y tiendas con su página propia para comprar y vender.
- [x] **Escena del chat:** nombre e ilustración del lugar donde está el héroe, heredada del lugar de fuera si no tiene una propia.
- [x] **Packs de inicio del manual y 2d10 mo** para los héroes nuevos. Los existentes recibieron su pack y 11 mo (migración `game 0011`).
- [x] **Mundo de ejemplo** (`manage.py seed_world_demo`): Villa del Roble con posada, almacén con tienda y bosque. Textos marcados «(Ejemplo)».
- [x] **Demo grande** (`manage.py seed_demo`, 11-dic): 4 reinos, 30 lugares, mapas e ilustraciones dibujados con Pillow, 25 objetos, 9 tiendas, 4 escenarios, cuentas de jugador (es, en) y de autor, y 7 partidas en situaciones distintas para probar el Maestro de Juego. Contenido y valores de demostración. Guía: [docs/demo.md](demo.md).
- [x] **Pruebas:**
  - [x] `engine/tests/test_world_actions.py`.
  - [x] `world/tests.py`.
  - [x] `game/test_world.py`, que cubre la idempotencia, la revisión, el aislamiento entre jugadores y que el intérprete no pueda proponer acciones del mundo.

**Terminado cuando:** un héroe nuevo empieza en el lugar del escenario con su pack, va a otro lugar, compra, vende y cambia de equipo, y todo queda guardado con el tiempo de juego correcto, con pruebas deterministas. Cumplido.

### Etapa 4b: Aventura vertical con contenido

**Necesita de ti:** el trasfondo de Villa del Roble, como mínimo lugares, NPC con su papel y la estructura de la misión con sus pistas y su final. El motor no inventará contenido. Y, si lo tienes, el mapa de la península: los reinos se pueden registrar ya.

- [ ] **Modelos del mundo:**
  - [x] Lugares y conexiones (4a).
  - [ ] NPC.
  - [ ] Definición y progreso de misiones.
  - [x] Estado del mundo por partida: lugar, inventario y compras (4a). Falta el de NPC y misiones.
- [ ] **Acciones nuevas:**
  - [x] Moverse, con botones (4a).
  - [ ] Moverse y comerciar escribiendo («voy a la posada»): esquema del intérprete y prompts `v9`. Con `v8` el héroe sigue donde está y el narrador recuerda los caminos.
  - [ ] Hablar con un NPC.
  - [ ] Investigar pistas.
- [ ] **Encuentros** que aparecen según el lugar (adiós a `spawn_foe` como única fuente).
- [x] **Inventario y comercio** (la "Bolsa"): objetos, dinero, comprar y vender, y cambiar de equipo (4a).
- [ ] **Botín y economía,** según tu decisión. Las monedas, el dinero inicial y la venta al 50 % ya están (4a); falta el botín y las recompensas.
- [ ] **Editor del mundo en la web** (el Taller del autor, `/taller/`):
  - [x] Primera parte (10-dic, rama `etapa-4b`): inicio con lo pendiente de revisar, árbol de lugares, ficha con la zona dibujable sobre el mapa (ratón o dedo) y vista previa, y biblioteca de imágenes con dónde se usa cada una. Las imágenes se recodifican a WebP sin metadatos, también desde el admin. Acceso por permisos de Django, sin exigir `is_staff`, decidido solo en `taller/access.py`: preparado por si algún día los jugadores crean sus historias.
  - [x] Caminos (10-dic): en la ficha de cada lugar, adónde se puede ir desde él (lo mismo que verá el jugador), añadir un camino, cambiar sus minutos y quitarlo, con aviso si un lugar se queda sin salida. Reglas nuevas en el modelo, también para el admin: un camino no se repite al revés ni une un lugar con el de fuera.
  - [x] Objetos y tiendas (10-dic): catálogo por tipo con su mecánica y su valor, ficha con la «mecánica del manual» y el dinero en tres casillas (mo, mp, mc), tipo y mecánica bloqueados con su motivo en los objetos de los packs y en los que alguien lleva puestos (E1), y borrar solo lo que nadie usa. Tiendas creadas desde la ficha de su lugar, con su panel «A la venta» para poner, cambiar y quitar artículos, lo que paga el comerciante por cada uno y el precio mínimo (E5). Avisos nuevos en el inicio: tiendas vacías y tiendas y objetos sin inglés.
  - [x] Auditoría del taller y mejoras (10-dic): una auditoría independiente encontró siete problemas, todos corregidos y con pruebas:
    - Un formulario de lugar con la zona a medias daba error 500.
    - Cambiar un lugar a región o moverlo podía dejar atascadas partidas en curso; ahora se impide (con partidas) o se avisa (sin ellas).
    - Las claves «nuevo» y «nueva» chocaban con las direcciones de crear.
    - Cambiar el mapa propio no avisaba de las zonas de dentro.
    - Dos personas guardando a la vez daban error 500.
    - Nombres y claves repetidos (también con mayúsculas o tildes).
    - Permisos de los paneles y de lo pendiente.

    Además: aviso de cambios sin guardar, un solo envío por clic, la mecánica de un objeto filtrada por su tipo, y la [guía del taller con capturas](guia_taller.md).
  - [x] Web más fluida en el móvil (10-dic): paisaje de la cabecera quieto (sus animaciones repintaban la página entera unas 30 veces por segundo), brillos y pulsos que paran, fondo sin `background-attachment: fixed`, ascuas más baratas y `static/css/base/motion.css` para el nivel de animación en pantallas táctiles.
  - [x] Escenarios y borrar lugares (10-dic): con esto el taller cubre todo el mundo y el admin queda para casos raros.
    - **Escenarios:** lista con el de las partidas nuevas marcado y aviso (también en la portada) si no existe, con un botón que lo crea con su clave; ficha con el lugar de inicio (solo lugares concretos), cómo empieza la partida y cuántas son suyas. No se borra el de las partidas nuevas ni uno con partidas, y en el admin su clave no cambia mientras alguna lo busque.
    - **Borrar lugares:** al final de la ficha. Se van con él sus caminos; no se deja con lugares dentro, tiendas, partidas o un escenario que empiece en él, ni si otro lugar con partidas se quedaría sin salida. Las mismas reglas en el admin.
    - **De paso:** la navegación del taller cabe en dos filas en el móvil, los números de la portada solo enlazan a lo que se puede abrir, y un objeto sin valor ya no da también un error falso en su mecánica.
  - [x] Parte «Juego» (10-dic): `/taller/juego/`, una página que solo lee, para saber sin entrar al servidor si el juego funciona.
    - **Maestro de Juego:** si Ollama responde, tiene el modelo y lo tiene cargado (verde, ámbar o rojo, con qué revisar), con una petición corta de solo lectura (`OllamaGameMaster.check()`, 3 s como mucho). Sus plazas, y las acciones rechazadas por el servicio en las últimas 24 horas.
    - **Llamadas al modelo (24 h):** por tipo, fallos, media y máximo, versión de prompts y modelo, y los últimos errores.
    - **Partidas en juego (24 h)**, con aviso si el motor no acepta sus datos o no tienen lugar, y **narraciones sin contar** (fallidas, narrándose, en cola).
    - **Privacidad:** nunca enseña la dirección del servidor (los errores se tapan) ni datos de los jugadores, solo título, héroe y lugar. Entra quien puede ver partidas (`game.view_campaign`); las llamadas y las narraciones piden además sus permisos. Guía del taller, sección 8.
  - [ ] Cuando el mundo crezca: buscar en las listas, migas de pan, aviso si otra persona editó la misma ficha, duplicar, abrir un lugar «como jugador», exportar e importar el mundo.
  - [ ] Pantallas de NPC y aventuras, cuando existan sus piezas.
- [x] **Narrador con escena** (10-dic, prompts `v8`). Al leer las partidas de prueba del 9 y 10-dic, el chat respondía casi siempre que «no ocurre nada»:
  - **Causas:** la base de datos local no tenía mundo (las partidas no tenían lugar), el narrador no recibía nada del sitio y, en una charla, su único hecho era «No ocurre nada que cambie la situación», que repetía.
  - **Además:** recitaba tiradas («con una tirada de 18»), hablaba del sistema y de sus normas, contaba como hechos movimientos escritos («voy al norte»), tomaba hacerse daño por una prueba de advertir/notar y no entendía «prueba otra vez».
  - **Arreglo:** el narrador recibe la escena (lugar, el de fuera, la descripción del autor, caminos, comerciantes, enemigos a la vista y los 3 últimos turnos) y sin hechos responde desde ella. Las cifras de la escena cuentan como confirmadas. El narrador falso también cuenta dónde está el héroe. El intérprete ve sus 3 últimas acciones escritas. Prompts nuevos en los dos idiomas: sin tiradas, sin hablar del sistema, moverse o comerciar escribiendo es charla, la gente del lugar habla pero no da ni cobra nada y hacerse daño no llega a ocurrir (provisional, decisiones 10 y 11).
  - **Banco de pruebas:** 9 acciones y 7 narraciones nuevas (escena, «otra vez», respuesta a una aclaración, moverse, comprar y pagar escribiendo, hacerse daño) y comprobación automática de tiradas recitadas y de que no hable del sistema. Con el modelo real: 126/126 intenciones y 14/14 narraciones fieles, 12/14 sin avisos (guía operativa, sección 7).
  - **Comprobado contra el último chat de prueba:** con las mismas frases en la posada, `v8` ya cuenta el lugar, no se mueve escribiendo y no reparte cerveza ni se guarda el oro; repite menos, aunque a veces vuelve a una imagen del turno anterior. Lo que no hace es conversar de verdad: eso pide NPC secundarios (decisión 11).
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
- [ ] Ampliar el banco de pruebas con casos del mundo (NPC, lugares, compras) y repetirlo al cambiar prompts o modelo. En parte (10-dic, `v8`): charlas con escena, moverse y comprar escribiendo (hoy son charla), «otra vez» y hacerse daño. Faltan los NPC y las compras de verdad, cuando el intérprete entienda «voy a la posada» o «compro una cuerda».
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
- [ ] Despliegue. Hecho en el servidor (9-dic-2026): Gunicorn, SQLite 3.55.0 privado para Eldoria, base migrada con copia de seguridad íntegra y `/salud/` en 200; la batería de Django vuelve a pasar con el almacenamiento de estáticos de pruebas. Falta resolver HTTPS, exposición de archivos, estáticos, correo y el resto de la Etapa 0 del [informe de auditoría](auditoria_2026-12-09_servidor.md).
- [x] La entrada con Cloudflare Turnstile (10-dic, petición del autor): quien llega sin haber pasado la comprobación ve una pantalla de carga negra con un mandala rúnico de neón y «Cargando» mientras Turnstile comprueba, sin que se vea nada, que hay una persona; al pasar, se abre la página pedida.
  - **Servidor:** `main/turnstile.py`, `TurnstileGateMiddleware` y `/paso/`, que confirma el token con Cloudflare y da un paso firmado de 24 h (provisional). Límite de comprobaciones por IP. `/salud/` queda fuera. Sin claves no hace nada; `check --deploy` avisa sin ellas (`main.W005`) o con las de prueba (`main.W006`).
  - **Pantalla:** `main/gate.html`, `css/pages/gate.css`, `js/gate.js` y los anillos de `imgs/gate/` (`tools/gen_mandala.py`). Si Cloudflare pide confirmar, su casilla sale bajo el mandala; si algo falla, lo dice y ofrece volver a intentarlo.
  - **Probado** en el navegador con las claves de prueba de Cloudflare (pasa, bloquea y pide confirmar) y con las del autor en local: su widget carga y pide confirmar a un navegador automático, como debe. Guía operativa, sección 15.
  - **Falta:** las claves en el `.env` del servidor con sus nombres (`TURNSTILE_SITE_KEY`, `TURNSTILE_SECRET_KEY`) y el dominio en el widget de Cloudflare. Una política de privacidad que cite a Cloudflare (obligatorio con el modo «Invisible»). Mientras esté la entrada, los buscadores no indexan la portada.
- [ ] `media/` (fotos de perfil y, desde la Etapa 4a, mapas e ilustraciones del mundo). Hecho: límite de 6 MB por petición (413 antes de leerla). Falta, con el despliegue: servirla desde el servidor web y sus copias de seguridad.

## Correcciones de la segunda auditoría

Plan de la [auditoría tras el traspaso al servidor](auditoria_2026-12-09_servidor.md), sección 8. Lo del servidor (P1–P6, D1) se hace en el servidor; el código, en la rama de desarrollo.

- [x] **T1** (en el servidor, 9-dic): las pruebas usan `StaticFilesStorage` y no necesitan `collectstatic`.
- [x] **Tanda de fallos rápidos** (10-dic, rama `etapa-4b`). Cada uno con su prueba, que falla con el código anterior:
  - **B2:** la ficha de un lugar con mapa o con zona ya no da error 500 en el admin.
  - **E4:** al ponerse un escudo con un arma a dos manos empuñada, el consejo es quitarse el arma (antes decía «quítate el escudo»).
  - **E5:** una tienda nunca cobra menos de lo que paga un comerciante por el mismo objeto. El motor aplica ese mínimo al comprar (`buy_price`), y el admin no deja guardar un precio por debajo ni subir el valor de un objeto por encima del doble de lo que cuesta en una tienda.
  - **F1:** la consulta de la narración deja de insistir tras 40 intentos también cuando falla la red o el servidor (antes, sin fin).
  - **F4:** los campos de unidades de la tienda usan el tope del reglamento, y pasarse avisa con «De 1 a 99 unidades de una vez».
  - **B6:** una acción con un carácter nulo se rechaza en vez de dar error 500 en PostgreSQL.
  - **B5:** una respuesta de Ollama que llega a gotas se corta en el plazo (antes, 6 s con un plazo de 1 s).
  - **B3:** las fotos JPG se descodifican ya reducidas y PNG, WebP y GIF tienen un tope de 16 Mpx. Pico de memoria medido con un JPG de 40 Mpx: de 619 MB a 8 MB.
  - **P7:** `gunicorn` en `requirements.txt` (fuera de Windows) y registro de WhiteNoise y Gunicorn en las decisiones del README.
- [x] **Equipo puesto y admin** (10-dic, rama `etapa-4b`): una sola fuente de verdad y validaciones en el admin. Pruebas en `game/test_consistency.py` y `world/tests.py`.
  - **E2:** lo que lleva puesto el héroe solo está en su inventario. `Hero` pierde sus campos de armadura, escudo y arma (migraciones `game 0012`, que iguala el inventario con esos campos, y `0013`, que los quita), y el motor deduce el equipo de los objetos puestos (`loadout_of`).
  - **E1:** el admin no deja cambiar el tipo ni la base de un objeto que alguien lleva puesto, ni la clave, el tipo o la base de los objetos de los packs de inicio, ni borrar estos.
  - **E3:** el motor comprueba que el estado es jugable (`check_state`: nivel, PX y enemigos sin repetir). Si una partida tiene datos que no admite, cambiados sin el admin, sus turnos se rechazan con un aviso claro antes de llamar al modelo, y la página se sigue viendo.
  - **B11:** el admin de partidas exige héroe, valida héroe y enemigos con el motor, sube la revisión al guardar y no pisa un turno jugado mientras se editaba. Las partidas sin héroe ya no rompen «Mis partidas» ni el perfil.
- [x] **Motor y backend** (10-dic, rama `etapa-4b`):
  - **E6:** la prueba de independencia del motor usa una lista cerrada de módulos permitidos, de cálculo puro, y prohíbe `open()`: `os`, `pathlib`, `sqlite3`, `pickle` o cualquier biblioteca nueva fallan.
  - **E7:** la tirada de atributos, los PV mínimos al subir de nivel y los PV de la estabilización pasan a `Ruleset`. `Intent` solo comprueba la forma; la dificultad normal y el tope de unidades salen del reglamento con que se resuelve. El catálogo del motor ya no tiene precios: solo están en `world.Item`.
  - **B8:** una aclaración del intérprete con cifras que no salen del texto del jugador ni de lo que ve se cambia por la aclaración genérica, y la traza queda como fallo.
  - **B10:** el login del admin tiene el límite de intentos fallidos de allauth, sin exigir el email verificado.
  - **B7:** como mucho una llamada al modelo a la vez por jugador (`OLLAMA_MAX_PER_PLAYER`, migración `game 0014`), 5 intentos de narrar un turno antes de dar los hechos tal cual, límite propio para las acciones de botón y tope de partidas nuevas al día. Los valores son **provisionales**.
- [x] **Interfaz** (10-dic, rama `etapa-4b`). Revisada en el navegador a 390 px:
  - **F2:** el recorte del mapa se calcula con la proporción con que se ve (2,4:1) y se pinta sin cortar: la zona «aquí» se ve entera.
  - **F3:** un botón desactivado dice por qué en una línea a la vista, que el lector de pantalla anuncia con el botón: «Te falta 1 mo», «Agotado», «Quítatelo antes de venderlo», «No puedes irte con enemigos cerca». Antes estaba en un `title`, que en el móvil no se ve.
  - **F5:** si el JS no arranca (un módulo que no carga, 10 s sin arrancar o un navegador sin módulos), la página vuelve a la vista sin JS en vez de quedarse sin navegación. Los `import` de los módulos llevan la huella del despliegue (`_core/storage.py`), así que el navegador no mezcla versiones.
  - **F6:** la página 500 ya no ofrece el selector de idioma, que daba 403 sin token CSRF.
  - **F7:** «PX» en todas partes; el chip de ataque escribe «Ataco a lobo 2» y la lista de enemigos ya no enseña el código interno (`lobo_2`); el chat avisa de que solo enseña las últimas 20 acciones y de que lo anterior está en el Diario.
  - **F8:** las horas del chat y del Diario salen en la zona horaria del jugador. Sin JS, en la del servidor y con su nombre detrás.
  - **F9:** el foco de los campos tiene ahora un contraste de 4,1:1 a 6:1 con los fondos (antes 2,55:1; WCAG pide 3:1). Tres colores escritos a mano pasan a sus variables.
  - **Pendiente de F9:** quedan unos 160 colores hexadecimales y 180 `rgb()` escritos a mano. Casi ninguno coincide con una variable de `variables.css`, así que unificarlos es una decisión de diseño (qué paleta queda), no una sustitución mecánica.
- [ ] **Servidor:** P3, P4, P5, P6 y documentar el despliegue real (D1, D2).

---

## Decisiones que necesito de ti

| # | Decisión | Mi recomendación |
|---|---|---|
| 1 | Dónde desplegar: servidor, dominio y proveedor de correo SMTP | Un VPS pequeño con PostgreSQL y Caddy (HTTPS automático) basta para empezar; Ollama en su máquina, accesible solo desde ese servidor |
| 2 | Versión de Django y Python (H3) | Seguir con Django 6.1 y Python 3.14 en desarrollo y pasar a la próxima LTS (6.2, prevista para abril de 2027) antes de producción |
| 3 | Pydantic, httpx, pytest y Bootstrap, que el README proponía y no se usan (H3) | No añadirlos: la validación propia, `urllib`, `unittest` y el CSS propio cubren lo necesario sin dependencias |
| 4 | Contenido de Villa del Roble para la etapa 4b | Que me pases una lista: lugares, NPC (nombre, papel, qué sabe), misión (pistas y final). Y el mapa de la península con los cuatro reinos, si ya lo tienes |
| 5 | Reglas abiertas | Ver lista siguiente |
| 6 | OGL: la Sección 15 del manual, el titular de nuestra línea y qué declarar como Identidad de Producto (`docs/legal/ogl.md`) | Pon los PDF del manual en `docs/reglas/` y aprueba el borrador de `docs/legal/ogl.md` |
| 7 | Qué va primero en la 4b: escribir para moverse y comerciar (ahora prompts `v9`), el editor del mundo en la web o los NPC | **Decidido el 10-dic:** primero el editor del mundo en la web (el Taller del autor), sin contenido de historia todavía. Quizá algún día los jugadores creen sus propias historias, así que todo lo que se haga tiene que ser reutilizable: permisos en un solo sitio (`taller/access.py`) y piezas que no dependan de una historia concreta. Los NPC y la misión llegan cuando haya trasfondo |
| 8 | Taller: qué hacer con los objetos de 1 mc (el comerciante paga la mitad redondeando hacia abajo: 0 mc) y si los nombres repetidos se bloquean o solo se avisan | Que lo que se pagaría a 0 mc no se pueda vender (el botón diría por qué), y dejar el bloqueo de nombres como está. Hoy: se compra por 0 mc, y los nombres repetidos se bloquean en el mismo sitio, en la misma tienda, en el catálogo y entre imágenes del mismo tipo (10-dic). Las dos cosas se cambian en un solo sitio: `Ruleset.sell_percent` y el redondeo en `engine/economy.py`, y `repeated_names` en `world/models.py` |
| 9 | Escenarios: ¿el jugador elige escenario al crear la partida? | Esperar a que haya una segunda aventura. Hasta entonces, todas las partidas nuevas son del escenario `villa_del_roble` (`Campaign.scenario`), que ya se edita en el taller (10-dic) |
| 10 | Narrador: qué pasa si el jugador escribe que su héroe se hace daño | **Provisional en `v8` (10-dic):** no llega a ocurrir: el héroe duda y aparta el arma, sin describir heridas ni hablar de normas. Confírmalo o dime otra cosa, por ejemplo que se resuelva con una tirada y daño real. Se cambia en los prompts (`narrator/ollama.py`) |
| 11 | NPC secundarios temporales («figurantes») y darle herramientas a la IA para crearlos, retirarlos y vender (idea del autor, 10-dic) | **Sí, con herramientas cerradas que el servicio valida**, como hoy las intenciones: la IA propone, el motor decide. Tu último chat lo confirma: el modelo se inventa un camarero aunque no se le deje, y sin estado ni motor o es un muro o reparte cerveza y se guarda el oro sin que cambie nada. Propuesta: (1) el narrador puede proponer un figurante por turno (papel y nombre corto), que se guarda en la partida, en ese lugar, y aparece en la escena siguiente para que sea el mismo; (2) el intérprete puede hablarle, y comprar o vender solo con las tiendas del lugar y precios del catálogo, nunca inventados (enlaza con «escribir para comerciar», `v9`); (3) se retiran solos al irse el héroe o tras un tiempo; (4) el autor puede convertir uno en NPC de verdad desde el taller. Necesita de ti: si se puede atacar o robar a un figurante (y con qué estadísticas del manual), cuántos por lugar y si duran entre visitas. Hasta entonces, `v8` deja que la gente hable sin dar ni cobrar nada. Con un modelo de 9B hay que medir en el banco que use bien las herramientas. **Más allá (un Maestro de Juego «agéntico»):** en algunas aventuras, que la IA también proponga situaciones y objetos a partir de ideas del autor. Propuesta: cada escenario dice cuánta libertad tiene la IA (ninguna, figurantes, o figurantes, situaciones y objetos); lo que cree sale siempre de piezas que el motor sabe resolver (un objeto con la mecánica y el valor del catálogo, un encuentro del bestiario), queda guardado en la partida y el autor lo ve en el taller para conservarlo o descartarlo |

**Reglas abiertas** (detalle en `docs/reglas_aventuras_epicas.md`):

- Tope de nivel por habilidad.
- PX por monstruo (hoy el lobo da 3) y bono de iniciativa de cada monstruo (hoy +0).
- Jornada y acciones diarias: cuántas, qué cuesta descansar y cuándo se regeneran. El reloj ya existe; las duraciones de cada acción son provisionales.
- Botín y recompensas. Ya decidido en la 4a:
  - Monedas: 1 mo = 10 mp = 100 mc.
  - Dinero inicial: 2d10 mo.
  - Packs de inicio del manual.

  Provisional: la venta al 50 % del valor y el precio de los objetos de aventura (puntos 34 y 37). Confirma o cambia los valores; se ajustan en el admin.
- Reparto de atributos: ¿manual o automático por clase como ahora?
