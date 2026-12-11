# Crónicas de Eldoria

> RPG narrativo de fantasía con un Maestro de Juego impulsado por IA local.

**Estado (9 de diciembre de 2026):** aplicación Django operativa en desarrollo local. Ya se puede registrar una cuenta, crear un héroe con las reglas de *Aventuras Épicas*, repartir habilidades y atributos y jugar turnos en lenguaje natural. En esos turnos hay pruebas de habilidad (la dificultad la decide el motor), combate por rondas contra varios enemigos con iniciativa, huida, descanso y estado moribundo, y cada acción hace avanzar el reloj de la partida. Interpreta y narra un Maestro de Juego con Ollama (`qwen3.5:9b`) o uno falso para pruebas. Se juega en español o en inglés: cada jugador elige el idioma (al registrarse, con el selector ES / EN o en su perfil) y el Maestro de Juego le responde en él aunque escriba en el otro ([docs/operacion.md §14](docs/operacion.md#14-idiomas-español-e-inglés)). Cada jugador tiene un perfil con su foto y sus KPI. Los fallos del Maestro de Juego ya no atascan la partida: si no está disponible, la acción se rechaza sin efectos; si no puede narrar, el resultado queda y se puede reintentar la narración.

Ya hay un **sistema de mundo reutilizable**, editable en el Taller del autor y en el admin ([docs/mundo.md](docs/mundo.md), [guía del taller](docs/guia_taller.md)):

- Lugares dentro de lugares: península, reinos, ciudades, edificios y estancias.
- Cada lugar registrado en el mapa del de fuera, y el juego enseña su recorte.
- Caminos, objetos, tiendas y escenarios.

Con él, el héroe se mueve, compra, vende y cambia de equipo con botones. Empieza con el pack de inicio del manual y 2d10 mo. El narrador sabe dónde está: recibe el lugar con la descripción del autor, sus caminos y tiendas y los últimos turnos (prompts `v8`, 10-dic). El mundo que hay es de ejemplo. Todavía faltan los NPC, las misiones, los encuentros y escribir «voy a la posada» para moverse.

**Para moverse por el proyecto:**

| Documento | Para qué |
|---|---|
| [AGENTS.md](AGENTS.md) | **Para la IA que trabaje en el proyecto:** contexto, orden de lectura de la documentación, reglas de arquitectura, de trabajo y de seguridad, y primeros pasos |
| [docs/operacion.md](docs/operacion.md) | **Guía operativa:** arrancar, configurar, dónde está cada cosa, recetas y solución de problemas |
| [docs/roadmap.md](docs/roadmap.md) | Qué está hecho, qué sigue y en qué orden, y qué decisiones están pendientes |
| [docs/mundo.md](docs/mundo.md) | Diseño del mundo: lugares, mapas y recortes, objetos, tiendas, y cómo construir la península desde el taller |
| [docs/demo.md](docs/demo.md) | La demo de `manage.py seed_demo`: qué crea (mundo con mapas, objetos, tiendas, cuentas y partidas), sus opciones y cómo ampliarla |
| [docs/guia_taller.md](docs/guia_taller.md) | Guía del Taller del autor con capturas: cómo se usa cada pantalla, qué no deja hacer y por qué, qué hay y qué no, y hacia dónde va |
| [docs/auditoria_2026-12-09.md](docs/auditoria_2026-12-09.md) | Auditoría del estado actual (motor, backend, frontend e higiene) |
| [docs/reglas_aventuras_epicas.md](docs/reglas_aventuras_epicas.md) | Reglas implementadas, interpretaciones de puntos ambiguos y reglas propias |

Arranque rápido (detalle en la guía operativa): `pip install -r requirements.txt` → copiar `.env.example` a `.env` y poner `DJANGO_SECRET_KEY` → `manage.py migrate` → `manage.py seed_world_demo` (opcional, mundo de ejemplo) o `manage.py seed_demo` (opcional, demo grande con cuentas y partidas: [docs/demo.md](docs/demo.md)) → `manage.py runserver`.

## Índice

1. [Visión y alcance](#1-visión-y-alcance)
2. [Material existente](#2-material-existente)
3. [Stack tecnológico](#3-stack-tecnológico)
4. [Arquitectura](#4-arquitectura)
5. [Estructura del proyecto](#5-estructura-del-proyecto)
6. [Modelo de datos](#6-modelo-de-datos)
7. [Motor de juego y turnos](#7-motor-de-juego-y-turnos)
8. [Integración con Ollama](#8-integración-con-ollama)
9. [Interfaz y cuentas](#9-interfaz-y-cuentas)
10. [Configuración y despliegue](#10-configuración-y-despliegue)
11. [Roadmap](#11-roadmap)
12. [Pruebas y seguridad](#12-pruebas-y-seguridad)
13. [Decisiones y reglas de desarrollo](#13-decisiones-y-reglas-de-desarrollo)

## 1. Visión y alcance

Trasladar la libertad de un juego de rol de mesa a una aplicación web, con aventuras individuales persistentes. El jugador crea un héroe, explora el mundo, conversa con NPC, descubre misiones, compra objetos, combate y progresa escribiendo acciones en lenguaje natural.

**Libertad narrativa con reglas reales.** El Maestro de Juego interpreta y narra; el motor de reglas decide qué es posible y determina los resultados. No construir un chatbot que improvise el inventario, la experiencia o las consecuencias sin control.

El primer escenario será Villa del Roble, la Taberna del Roble Dorado, el mercado y el Bosque del Norte, con una misión centrada en los cazadores desaparecidos. Thalion y Borin son referencias del POC, no personajes obligatorios para todas las partidas.

El MVP se centrará en un jugador por partida. Facciones, raids, mundo compartido y cooperación quedan fuera del alcance inicial. El presupuesto diario de acciones, progresión y economía forman parte de la visión, pero sus reglas exactas necesitan validación.

## 2. Material existente

| Recurso | Ubicación | Estado |
|---|---|---|
| Documento fundacional | [docs/Cronicas_de_Eldoria_Documento_Fundacional_v0.1.docx](docs/Cronicas_de_Eldoria_Documento_Fundacional_v0.1.docx) | Visión recuperada; borrador para validar |
| POC móvil | [docs/poc/cronicas_eldoria_prototipo_movil.html](docs/poc/cronicas_eldoria_prototipo_movil.html) | HTML, CSS y JS autocontenidos |
| Referencias visuales | [docs/references/](docs/references/) | Concepto y tres capturas del POC |
| Reglamento | *Aventuras Épicas* (Trukulo, OGL 1.0a), resumido en [docs/reglas_aventuras_epicas.md](docs/reglas_aventuras_epicas.md) | Solo mecánicas; el trasfondo es propio |

Abrir el HTML directamente en un navegador. No requiere servidor ni modelo. El guardado depende de `localStorage` y puede quedar limitado por el navegador. No usar los datos del POC como fuente de verdad de una partida real.

La demo ofrece Chat, Mundo, Héroe, Bolsa y Diario, respuestas por patrones, tiradas, compras y combate simplificado. No dispone de autenticación, backend, IA real, cierre formal de misión ni regeneración diaria. El combate no permite bajar de 1 PV, las expediciones pueden reiniciar recompensas y algunas referencias visuales no cambian correctamente. No reproducir estos defectos como reglas definitivas.

![Concepto visual móvil](docs/references/eldoria_concept.png)

No se dispone de los POC nativos de escritorio ni del reglamento previo. Conservarlos cuando se recuperen; no reconstruirlos como si fueran originales.

## 3. Stack tecnológico

| Componente | Propuesta inicial | En uso hoy |
|---|---|---|
| Backend | Python + Django | **Django 6.1.4** sobre **Python 3.14** (la propuesta era 5.2 LTS y 3.12/3.13; pendiente de confirmar, ver roadmap) |
| IA | Ollama | Ollama en la red local, modelo `qwen3.5:9b`, elegido con `manage.py benchmark_gm` |
| Autenticación | django-allauth | django-allauth 65.23.1: login por email y verificación obligatoria |
| Base de datos | PostgreSQL + psycopg | **SQLite** en desarrollo; PostgreSQL con `DATABASE_URL` en producción y en la CI, donde pasan las pruebas de concurrencia |
| Frontend | Django Templates, Bootstrap, HTML, CSS y JS | Plantillas de Django, **CSS propio** modular (sin Bootstrap) y JS en módulos pequeños |
| Validación IA | Pydantic | **Esquema propio** en `engine/actions.py` y esquema JSON enviado a Ollama (sin Pydantic) |
| Configuración | python-dotenv y variables de entorno | python-dotenv con `.env` |
| HTTP | Cliente Python de Ollama o httpx | **`urllib` de la biblioteca estándar** (sin dependencias) |
| Pruebas | pytest + pytest-django; Playwright para flujos UI | **`unittest` y el runner de Django** (801 pruebas; 8 solo con PostgreSQL); sin E2E todavía |
| Calidad y CI | Ruff, GitHub Actions | Ruff y CI en GitHub Actions (etapa 7 del roadmap) |
| Despliegue | Docker Compose, servidor ASGI y Nginx/HTTPS | Pendiente (etapa 7 del roadmap) |

Baseline propuesta: Django 5.2 LTS (último parche compatible) y Python 3.12 o 3.13. Confirmar compatibilidad del conjunto, fijar versiones y generar lockfile al iniciar la implementación. No imponer un modelo concreto de Ollama: comparar latencia, calidad narrativa en español, JSON válido y memoria requerida.

Redis/Celery, pgvector, RAG, WebSockets y servicios multiagente **no son dependencias obligatorias del MVP**. Añadirlos solo si una necesidad medida lo justifica. El proyecto debe funcionar sin AI Hub; una futura integración será una decisión separada.

## 4. Arquitectura

Monolito modular Django, con motor Python puro y adaptador IA sustituible. Un solo backend para móvil y escritorio.

```mermaid
flowchart TD
    U[Jugador / navegador] --> W[Django: vistas y endpoints]
    W --> S[Servicio de partida y turnos]
    S --> A[Adaptador Maestro de Juego]
    A --> O[Ollama en red privada]
    S --> E[Motor de reglas Python]
    S --> D[(PostgreSQL)]
    E --> S
    S --> W
```

| Capa | Responsabilidad | No debe hacer |
|---|---|---|
| Presentación | Mostrar escena, formularios, ficha, mensajes y estado confirmado | Calcular recompensas definitivas |
| Servicios de aplicación | Autorizar, coordinar turnos, persistir resultados, gestionar reintentos | Delegar autoridad al modelo |
| Dominio | Validar y resolver acciones, dados, costes, combate y progresión | Importar Django, consultar Ollama o gestionar HTTP |
| Persistencia | Modelos, restricciones, repositorios y transacciones | Inventar narrativa |
| IA | Interpretar intenciones y narrar resultados; usar contexto delimitado | Escribir directamente en BD o ejecutar herramientas arbitrarias |

No usar microservicios por anticipado. El servicio de partida carga un estado tipado, el dominio produce un resultado explícito, y el servicio aplica los cambios autorizados. El historial de eventos complementa las tablas de estado actuales; no se requiere event sourcing completo.

## 5. Estructura del proyecto

Estructura real (detalle archivo por archivo en [docs/operacion.md](docs/operacion.md#2-mapa-del-proyecto)):

```text
role_game/
├── README.md
├── manage.py
├── requirements.txt
├── .env.example               # plantilla de configuración (.env real fuera de Git)
├── _core/                     # proyecto Django: settings, urls, wsgi/asgi
├── main/                      # portada y layout base (templates/main/base.html + partials/)
├── accounts/                  # usuario propio y plantillas que sustituyen las de allauth
├── world/                     # contenido del mundo: lugares, mapas, caminos, objetos, tiendas, escenarios
├── game/                      # partidas: modelos, vistas, formularios, servicio de turnos, admin, comandos
├── taller/                    # Taller del autor: editar el mundo desde la web (lugares con su zona y sus caminos, imágenes, objetos, tiendas y escenarios) y vigilar el juego
├── engine/                    # motor de reglas en Python puro (sin Django), con sus pruebas
├── narrator/                  # Maestro de Juego: contrato, versión falsa, adaptador Ollama, banco de pruebas
├── static/                    # css/{base,layout,components,pages}, js/{core,components}, imgs/, fonts/
├── tools/                     # gen_landscape.py: genera los paisajes SVG de la interfaz
└── docs/                      # guía operativa, roadmap, auditoría, reglas, POC y referencias
```

Diferencias con la propuesta original: el proyecto se llama `_core` (no `config`); las apps están en la raíz (no en `apps/`); el adaptador de IA es el paquete `narrator/`, no una app con modelos; las trazas de IA (`AIInvocation`) viven en `game`.

Mantener pocas apps Django. Inventario, combate y progresión viven en `game` y `engine`. `world` es aparte porque guarda contenido igual para todas las partidas, que edita el administrador; `game` guarda el estado de cada partida. `taller` no tiene modelos: son las pantallas para editar el contenido de `world` desde la web, con los permisos de Django, y la parte «Juego», que solo lee el estado del servicio. Crear el modelo de usuario personalizado basado en `AbstractUser` y configurar `AUTH_USER_MODEL` antes de la primera migración.

## 6. Modelo de datos

Implementadas hoy:

- **Cuentas y partidas:** User, Campaign (con su lugar actual), Hero (con su dinero), Foe (enemigos en escena), Turn y AIInvocation.
- **Contenido del mundo** (app `world`, que hace de Location e ItemDefinition): Asset (imágenes), Place, Route, Item, Shop, ShopItem y Scenario.
- **Estado del mundo en cada partida:** InventoryItem (InventoryEntry y EquipmentSlot en uno: cantidad y si está puesto) y Purchase (lo comprado en cada tienda). El inventario es la única fuente de lo que lleva puesto el héroe: `Hero` no tiene campos de equipo (desde `game 0013`).

Todavía no existen NPC, QuestDefinition ni QuestProgress, ni GameEvent y NarrativeMessage como tablas propias (los eventos y la narración se guardan en `Turn`). Detalle del mundo en [docs/mundo.md](docs/mundo.md).

| Entidad | Responsabilidad / relación |
|---|---|
| User | Identidad y cuenta Django/allauth |
| Campaign | Partida individual; pertenece a User; escenario y revisión del estado |
| Hero | Héroe de la partida; atributos, nivel, recursos y dinero. Su equipo puesto se deduce del inventario |
| Location / NPC / ItemDefinition | Catálogo reutilizable del mundo; definiciones versionables |
| CampaignWorldState | Estado de lugares, NPC y encuentros específico de la partida |
| InventoryEntry / EquipmentSlot | Cantidad poseída y equipamiento del héroe |
| QuestDefinition / QuestProgress | Definición y avance individual de misión |
| Turn | Petición, revisión, identificador idempotente, resultado y estado de narración |
| GameEvent | Hecho confirmado: movimiento, combate, compra, pista o recompensa |
| NarrativeMessage | Texto del jugador o narrador vinculado a la partida y, si procede, al turno |
| AIInvocation | Trazabilidad técnica del modelo, versión de prompt, duración y resultado; sin secretos |

Las definiciones compartidas son de solo lectura para jugadores. El estado mutable está aislado por partida. Usar claves foráneas, restricciones de cantidades no negativas y unicidad donde proceda. JSONField para resultados estructurados, metadatos y extensiones; no para reemplazar todas las relaciones.

Usar UTC para persistencia temporal. El significado de «día» y su zona horaria para regenerar acciones quedan pendientes. Evitar procesos de reinicio duplicados mediante una clave única por período; valorar regeneración al acceder antes de introducir cron o workers.

## 7. Motor de juego y turnos

### Flujo de una acción

1. El cliente envía texto libre con un identificador de petición único y la revisión del estado mostrada.
2. El backend comprueba autenticación, propiedad de la partida, límites y estado del turno; carga contexto autorizado.
3. Ollama propone una intención estructurada o solicita aclaración. Esta operación no mantiene bloqueos de BD.
4. Se abre una transacción corta, se bloquea la partida en PostgreSQL y se comprueba que la revisión sigue vigente. Si cambió, rechazar la propuesta obsoleta y pedir reintento; no aplicar silenciosamente.
5. El motor valida las precondiciones, resuelve dados y reglas, aplica efectos, registra eventos, incrementa la revisión y confirma el resultado una sola vez.
6. Tras el commit, se genera la narrativa basada en el resultado confirmado. Una respuesta fallida del modelo no revierte ni repite los efectos.
7. La UI recibe el estado autorizado actualizado y la narración; si esta está pendiente, muestra el resultado mecánico y permite recuperarla.

`Turn` debe distinguir recepción, resolución, rechazo y narración pendiente/completada. Una clave única por `(campaign_id, request_id)` evita duplicados; si se reutiliza una clave con distinto contenido, rechazar. Serializar resoluciones de una partida y mantener un mecanismo explícito para recuperar turnos interrumpidos. No permitir que una carrera genere dos recompensas.

### Reglas

El dominio debe tener funciones comprobables para tiradas, movimiento, acciones disponibles, comercio, inventario, combate, progreso y recompensas. Inyectar la fuente aleatoria para probar resultados reproducibles y registrar dados y modificadores reales. Las reglas provienen de *Aventuras Épicas* (Trukulo, OGL 1.0a); ver [docs/reglas_aventuras_epicas.md](docs/reglas_aventuras_epicas.md) para el resumen, las interpretaciones de puntos ambiguos y las obligaciones de licencia. Solo se adoptan reglas y datos mecánicos: el trasfondo, la historia de las razas y los textos narrativos del manual no se usan; los escribe el equipo. Las cifras del POC (2d10 + 3, CA 14) siguen siendo solo datos de ejemplo.

Una acción libre que no encaje en el catálogo puede convertirse en conversación narrativa sin efectos mecánicos o pedir aclaración. Ampliar el catálogo de acciones de forma controlada; no permitir cambios de estado inventados por el modelo.

## 8. Integración con Ollama

Empezar con un único Maestro de Juego lógico y dos operaciones independientes: `interpret_action(context, text)` y `narrate_result(context, result)`. Implementar un adaptador falso para pruebas y un adaptador Ollama para uso real. El motor no depende de ninguno.

Contrato ilustrativo de intención (no API definitiva):

```json
{
  "action": "investigate",
  "target_id": "north_forest_tracks",
  "parameters": {},
  "clarification": null
}
```

Validar mediante esquema con acciones enumeradas, tamaños máximos, campos adicionales prohibidos y tipos estrictos. Resolver los identificadores contra las entidades visibles de la partida. El modelo no devuelve SQL, comandos de sistema, HP definitivo, recompensas definitivas ni instrucciones ejecutables.

El contexto de interpretación incluirá reglas aplicables, estado autorizado del héroe, escena, objetivos, entidades visibles, memoria reciente y acción del jugador. La narración recibe además los eventos y resultados confirmados. El conocimiento oculto del mundo no se envía innecesariamente a un modelo que deba generar texto visible al jugador.

La BD conserva el estado y los eventos. Para memoria narrativa larga, combinar últimos turnos, resumen persistido y selección de hechos relevantes. El resumen generado por IA no sustituye datos autorizados. Evaluar RAG solo cuando el mundo crezca y la recuperación por relaciones y filtros deje de ser suficiente.

Usar límites de contexto, salida, timeout y concurrencia; ante JSON inválido, intentar una reparación acotada o solicitar aclaración, sin efectos. Si Ollama está caído, la partida no se corrompe. Registrar latencia, errores, modelo y versión del prompt. Probar modelos locales con un conjunto fijo de acciones ambiguas, válidas e inválidas antes de elegir uno.

## 9. Interfaz y cuentas

Preservar la dirección visual del POC: pergamino, verde bosque, azul nocturno, dorado, ilustraciones y tipografía serif legible. No convertirlo en un dashboard empresarial genérico. Reutilizar tokens de diseño y extraer los estilos a archivos independientes. Conservar las imágenes originales de referencia.

- Chat: escena, mensajes, resultados mecánicos y compositor de acciones libres.
- Mundo: ubicación, lugares conocidos, NPC, mapa, rumores y bestiario.
- Héroe: ficha, recursos, experiencia, equipo y progresión.
- Bolsa: inventario, consumibles y comercio.
- Diario: misión activa, pistas y eventos históricos confirmados.

En móvil, navegación inferior y área de chat accesible con teclado virtual. En desktop, una distribución de varios paneles que mantiene la narrativa central: tres columnas desde 1200 px (aprobada el 9-dic-2026). Ambas vistas usarán los mismos servicios y estado, no dos motores diferentes.

**Estado (9-dic-2026):** la interfaz ya sigue esta dirección visual. Móvil con barra inferior de cinco secciones, escritorio a tres columnas (Héroe y Bolsa · Chat · Mundo y Diario), tiradas con los dados reales y estados moribundo y muerto. La pantalla de partida deja el máximo espacio al chat: la escena lleva encima el lugar y el turno y se puede plegar, y en combate los enemigos salen primero y numerados. Tipografías Cinzel y Alegreya autoalojadas, y paisaje, iconos y blasones vectoriales. Cómo está montada (plantillas, CSS, JS y recursos): [docs/operacion.md §13](docs/operacion.md#13-interfaz-plantillas-css-js-y-recursos). Los turnos se envían sin recargar la página. Desde la Etapa 4a:

- **Mundo:** el lugar con su mapa o recorte, los caminos con «Ir» y las tiendas.
- **Bolsa:** el dinero y el inventario, con «Equipar» y «Quitar».
- **Tienda:** página propia para comprar y vender.
- **Escena del chat:** el lugar donde está el héroe.

Tras la segunda auditoría (10-dic), un botón desactivado dice por qué a la vista, las horas salen en la zona horaria del jugador y, si el JS no arranca, la página vuelve a la vista sin JS.

**Taller del autor (10-dic):** en `/taller/`, quien tenga permisos sobre el mundo crea y edita lugares, sus caminos, imágenes, objetos, tiendas y escenarios sin entrar al admin, y borra lo que sobra. La zona de un lugar en el mapa de fuera se dibuja arrastrando, con ratón o con el dedo, y se ve al lado cómo queda en la partida. En la misma ficha están sus caminos: adónde se puede ir desde él, como lo verá el jugador, y se añaden, se cambian o se quitan ahí. Los objetos tienen su «mecánica del manual» y su valor en mo, mp y mc, y la ficha dice por qué no se puede cambiar el tipo de uno que está en los packs o que alguien lleva puesto. Cada tienda se crea desde la ficha de su lugar y tiene su panel «A la venta», con el precio, las existencias y lo que paga el comerciante por cada artículo. Cada escenario dice dónde empieza la aventura; la ficha enseña cómo empieza la partida y la lista marca el de las partidas nuevas. La portada del taller lista lo que falta por revisar: que las partidas nuevas no tengan dónde empezar, lugares sin salida, sin zona o sin imagen, nombres repetidos, tiendas vacías, contenido sin inglés e imágenes sin usar. Protege las partidas en curso: no deja nombres repetidos en el mismo sitio, ni convertir en región un lugar con tiendas, caminos o partidas, ni dejar sin salida un lugar donde hay partidas. Un lugar se borra con sus caminos, pero no si tiene lugares dentro, tiendas, partidas o un escenario que empiece en él. Avisa al salir con cambios sin guardar y evita el doble envío. La parte **«Juego»** dice, sin entrar al servidor, si el Maestro de Juego (Ollama) responde y tiene el modelo cargado, cuántas llamadas y rechazos hubo en las últimas 24 horas, qué partidas se están jugando y qué narraciones se han quedado sin contar; solo lee, y nunca enseña la dirección del servidor ni datos de los jugadores. El admin queda para casos raros. Cómo se usa, con capturas, en [docs/guia_taller.md](docs/guia_taller.md). Detalle en [docs/operacion.md §10](docs/operacion.md#10-admin-de-django-y-comandos) y [docs/mundo.md](docs/mundo.md).

**Más fluida en el móvil (10-dic):** el paisaje de la cabecera tenía animaciones dentro del SVG que obligaban a repintar la página entera unas 30 veces por segundo, en todas las páginas. Ahora es una imagen quieta; los brillos y pulsos que no paraban se repiten unas pocas veces; el fondo ya no se repinta al hacer scroll; y en pantallas táctiles se apaga el movimiento decorativo que no para (`static/css/base/motion.css`). Con la página quieta, el trabajo del navegador ha pasado de unos 600 ms cada 5 s a casi cero (móvil emulado con la CPU 4× más lenta).

Django renderiza las pantallas iniciales y JS/fetch actualiza mensajes y paneles sin recargar toda la página. Un endpoint POST autenticado para turnos, un GET para consultar estado y otro para recuperar narración pendiente son suficientes para empezar. El servidor calcula todas las mutaciones. Mantener protección CSRF con sesiones Django.

Allauth: registro, inicio/cierre de sesión, confirmación de email y recuperación de contraseña. Perfil propio en `/perfil/`: foto, KPI del jugador, aventuras recientes y ajustes de foto e idioma. El login social es opcional, no un requisito de la primera entrega. No confundir autenticación con autorización: todas las consultas de partida deben estar limitadas al usuario propietario.

## 10. Configuración y despliegue

El proceso de instalación, todas las variables de `.env` y la configuración de `settings.py` están en [docs/operacion.md](docs/operacion.md#3-puesta-en-marcha-desde-cero). Variables actuales:

```dotenv
DJANGO_DEBUG=False
DJANGO_SECRET_KEY=
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1
GAME_MASTER=narrator.fake.FakeGameMaster      # o narrator.ollama.OllamaGameMaster
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=qwen3.5:9b
OLLAMA_TIMEOUT=30                             # plazo total de cada operación del modelo
OLLAMA_MAX_CONCURRENT=2                       # llamadas simultáneas al modelo
OLLAMA_QUEUE_WAIT=5                           # espera máxima por una plaza
OLLAMA_MAX_PER_PLAYER=1                       # llamadas a la vez de un jugador (provisional)
OLLAMA_API_KEY=                               # solo con Ollama detrás de un proxy con token
GAME_TURNS_PER_MINUTE=12                      # acciones por jugador (0 = sin límite)
GAME_TURNS_PER_DAY=500
GAME_ACTIONS_PER_MINUTE=30                    # acciones de botón (provisional)
GAME_ACTIONS_PER_DAY=1000
GAME_CAMPAIGNS_PER_DAY=10                     # partidas nuevas al día (provisional)
```

Producción (Etapa 7): `DATABASE_URL` (PostgreSQL), `DJANGO_HTTPS`, `DJANGO_CACHE=db`, correo SMTP (`DJANGO_EMAIL_HOST`…), las claves de Cloudflare Turnstile (`TURNSTILE_SITE_KEY`, `TURNSTILE_SECRET_KEY`: la entrada a la web, una pantalla de carga con un mandala rúnico mientras se comprueba que hay una persona) y el resto de variables de la [guía operativa, sección 15](docs/operacion.md#15-despliegue-y-producción), con ejemplos comentados en `.env.example`. `DATABASE_URL` se lee sin dependencias extra (`_core/env.py`). Las pruebas usan sus propios settings (`_core/settings_test.py`). Mantener `.env` fuera de Git. No usar valores de producción como ejemplos.

Ollama y PostgreSQL deben permanecer en loopback o red privada autorizada, sin exposición directa a Internet. Si Django y Ollama se ejecutan en contenedores distintos, configurar la dirección interna del servicio (127.0.0.1 no apunta a otro contenedor). Validar endpoints mediante configuración de administrador, no mediante entrada de jugadores.

Servidor actual (9-dic-2026): Eldoria usa Gunicorn con SQLite 3.55.0 privado, cargado solo por `gunicorn_rolegame.service`; la base existente está migrada y `/salud/` responde 200. La biblioteca y la copia de seguridad están fuera de `public_html`. Para comandos de Django en este servidor hay que usar `LD_LIBRARY_PATH` como indica la [guía operativa](docs/operacion.md#15-despliegue-y-producción). Quedan pendientes los otros problemas de producción del [informe de auditoría](docs/auditoria_2026-12-09_servidor.md): configuración HTTPS, exposición de archivos, estáticos y correo.

## 11. Roadmap

El plan detallado y actualizado, por etapas y con casillas, está en **[docs/roadmap.md](docs/roadmap.md)**. Estado de las fases originales:

| Fase | Entregable | Criterio de salida | Estado (9-dic-2026) |
|---|---|---|---|
| 0. Recuperación | Archivo de visión, POC y referencias | Originales preservados y alcance conocido; buscar desktop y reglas previas | Hecha |
| 1. Base técnica | Django, settings, usuario, allauth, PostgreSQL, CI y dominio inicial | Migraciones limpias, pruebas de acceso y aislamiento | Hecha: git en GitHub, PostgreSQL configurable y CI (Etapa 7 del roadmap); las pruebas de concurrencia pasan con PostgreSQL 16 en la CI |
| 2. Motor mínimo | Dados, héroe, inventario, comercio, movimiento, combate y acciones | Pruebas deterministas; sin IA necesaria | Hecha: combate por rondas con varios enemigos, iniciativa y huida (Etapa 2 del roadmap); movimiento, inventario, comercio y equipo (Etapa 4a) |
| 3. Aventura vertical | Villa, taberna, mercado, bosque, pistas y misión cerrable | Flujo completo con narrador falso y persistencia real | En parte: sistema de mundo con lugares, mapas, caminos, tiendas y un mundo de ejemplo (Etapa 4a). Faltan NPC, pistas y misión: necesitan el trasfondo (Etapa 4b) |
| 4. IA real | Adaptador Ollama, interpretación y narración, recuperación | JSON validado, resultado coherente y sin duplicados bajo fallos | Hecha (adelantada), con robustez (Etapa 6 del roadmap): plazo total, tope de llamadas, límite por jugador, narración en segundo plano y comprobación de hechos |
| 5. MVP web | UI móvil/desktop, cuentas y experiencia completa | E2E de aventura, reanudación y control de permisos | En parte: interfaz móvil y de escritorio hecha, en español e inglés, con turnos sin recarga; falta E2E |
| 6. Expansión | Más escenarios, reglas y posibles modos cooperativos | Requiere aprobación y evaluación independiente | — |

El orden técnico es una propuesta: se adelanta la identidad y persistencia para evitar migraciones difíciles del usuario y datos sin propietario; no modifica el objetivo fundacional de empezar con un motor mínimo.

Primer backlog: definir reglamento mínimo y ADR de límites del motor; inicializar repo y entornos; crear usuario y partidas; diseñar modelos; implementar resolución de un turno con dados inyectables; construir prueba vertical con narrador falso. **No empezar por conectar Ollama al chat sin tener el contrato y la autoridad del motor definidos.**

## 12. Pruebas y seguridad

| Área | Pruebas mínimas |
|---|---|
| Dominio | Dados reproducibles, recursos y cantidades, compras inválidas, combate, progresión, requisitos de misión |
| Persistencia | Reanudar partida, rollback, restricciones, revisión obsoleta y concurrencia en PostgreSQL |
| Idempotencia | Dos peticiones iguales, mismo ID con distinto texto, caída tras commit, reintento de narración |
| IA | JSON malformado, acción inventada, target inexistente, prompt injection, timeout, narrativa incompatible con resultado |
| Autenticación | Registro, confirmación y recuperación; acceso anónimo rechazado |
| Autorización | Usuario A no lee ni modifica partidas, turnos, mensajes o inventario de B |
| Entrada (Turnstile) | Sin paso, pantalla de carga o 403; paso firmado que caduca; token confirmado, rechazado o sin Cloudflare (simulado); límite por IP; nunca a otra web |
| UI | Cinco secciones, teclado móvil, envío doble, estado de carga, errores, desktop y accesibilidad básica |

La CI (`.github/workflows/ci.yml`) ejecuta Ruff, la batería con SQLite y con PostgreSQL 16 (incluidas las pruebas de concurrencia), la comprobación de migraciones y traducciones y `check --deploy` con configuración de producción. PostgreSQL es imprescindible para verificar semántica real de bloqueos; SQLite sirve para pruebas rápidas, pero no valida concurrencia equivalente. La CI usa el Maestro de Juego falso; el banco contra Ollama real es aparte (`benchmark_gm`).

Tratar texto de jugador, documentos y salidas del LLM como datos no confiables. Nunca pasar instrucciones a shell, SQL o herramientas sin autorización. Escapar texto en plantillas y evitar HTML crudo generado por el modelo. Aplicar CSRF, controles de propiedad, rate limits, longitud máxima de entrada, sesiones seguras y secretos fuera del repositorio. Registrar hechos del juego de manera trazable, no cadenas de pensamiento ni credenciales.

## 13. Decisiones y reglas de desarrollo

| Estado | Decisión |
|---|---|
| Confirmado por el usuario | Django, Ollama y django-allauth |
| Recuperado de la visión original | Individual primero, narrativa libre y motor con autoridad, acciones diarias, misiones y mejoras |
| Propuesta | PostgreSQL, monolito modular, infraestructura y CI |
| Pendiente de confirmar | Django 6.1 / Python 3.14 en vez de 5.2 LTS / 3.12; no usar Bootstrap, Pydantic, httpx ni pytest (ver decisiones del [roadmap](docs/roadmap.md#decisiones-que-necesito-de-ti)) |
| Decidido | Reglamento base: *Aventuras Épicas* (OGL 1.0a); solo mecánicas, trasfondo propio |
| Implementado | Motor puro (`engine/`), servicio de turnos con idempotencia y revisión (`game/services.py`), Maestro de Juego falso y adaptador Ollama con trazas `AIInvocation` (`narrator/`) |
| Decidido | Modelo del Maestro de Juego: `qwen3.5:9b` en Ollama (banco `manage.py benchmark_gm` con prompts `v7`: 99/99 intenciones correctas en español e inglés, ~0,7 s por interpretación, 7/7 narraciones fieles a los hechos). Con los prompts `v8` (10-dic: el narrador recibe la escena del lugar y los últimos turnos): 126/126 intenciones y 14/14 narraciones fieles. Se configura en `.env` (guía operativa, sección 4) |
| Decidido | Límites de uso del Maestro de Juego: 12 acciones por minuto y 500 al día por jugador, 2 llamadas simultáneas al modelo y 30 s de plazo total por operación, todo configurable en `.env`. La narración llega en una segunda petición |
| Decidido | Idiomas: español e inglés. Manda el idioma del perfil del jugador (web y Maestro de Juego); se fija al registrarse con el que se veía la web (selector o navegador, español si lo acepta; si no, inglés) y se cambia en el perfil. La IA entiende los dos y responde en el elegido; lo ya narrado no se traduce |
| Decidido | Perfil del jugador con foto, KPI y ajustes. La foto se recodifica a WebP de 256 px sin metadatos (dependencia nueva: Pillow) |
| Decidido | Héroe moribundo: estabilizarse con Sanación/Hierbas contra 10 (éxito: 1 PV; fallo: −1 PV; −10 muerte). Descanso sin enemigos: recuperación completa (provisional) |
| Decidido | Producción configurada por entorno (PostgreSQL, HTTPS, SMTP, caché compartida), CI en GitHub Actions con Ruff y PostgreSQL, y texto de la OGL en `LICENSE-OGL.txt` y `/licencia/`. Dependencias nuevas: psycopg (aplicación) y Ruff (desarrollo) |
| Decidido | Mundo reutilizable (Etapa 4a). Eldoria es una península con cuatro reinos, construida con lugares dentro de lugares: cada uno se registra en el mapa del de fuera y el juego enseña su recorte. El contenido es igual para todas las partidas y lo edita el administrador (hoy en el admin de Django; más adelante, un editor propio). El estado de cada partida va aparte ([docs/mundo.md](docs/mundo.md)) |
| Decidido | Moverse, comerciar y cambiarse de equipo con botones, sin pasar por el modelo. Monedas 1 mo = 10 mp = 100 mc, dinero inicial 2d10 mo y packs de inicio del manual. Provisional: venta al 50 % del valor y precio de los objetos de aventura. Una tienda nunca cobra menos de lo que paga un comerciante por el mismo objeto (si no, comprar y vender daría dinero sin fin) |
| Decidido (servidor, 9-dic) | Gunicorn como servidor de aplicaciones y WhiteNoise para los estáticos: Django sirve `staticfiles/` versionados y comprimidos sin depender de una regla del servidor web (la alternativa era un `alias` de nginx a `staticfiles/`). Dependencias nuevas: whitenoise y gunicorn (este, fuera de Windows, donde no funciona) |
| Pendiente | Botín y recompensas, coste del descanso y acciones diarias, NPC y misiones (necesitan el trasfondo), Sección 15 de la OGL (necesita el manual), dónde desplegar y publicación |

Mantener el POC original intacto. No trasladar defectos ni asumir que las reglas de demostración son definitivas. Documentar decisiones mediante ADR y cambios mediante commits pequeños. Antes de introducir dependencias, explicar necesidad y alternativa. No implementar fases futuras sin aprobación; separar funcionalidades, refactorizaciones y correcciones.

**Definición de terminado del MVP:** un usuario puede crear su héroe, investigar los cazadores desaparecidos, hablar con Borin, comprar suministros, explorar, resolver la misión y retomar la partida tras cerrar sesión. Inventario, recursos, eventos y narrativa deben concordar. Ninguna respuesta del modelo puede conceder efectos no autorizados por el motor.

### Referencias técnicas

- Django: https://www.djangoproject.com/download/ (serie LTS y soporte).
- django-allauth: https://docs.allauth.org/en/latest/installation/quickstart.html (integración).
- Ollama: https://docs.ollama.com/ (consultar API y capacidades del modelo al implementar).

Fuentes del producto: documento fundacional v0.1, POC HTML y cuatro imágenes aportadas. Las secciones 1, 7, 8 y 9 describen el diseño objetivo; lo que ya existe se indica en el estado inicial, en las secciones 3, 5, 6, 10 y 11 y en [docs/operacion.md](docs/operacion.md). Revisar licencias de reglas, ilustraciones y dependencias antes de publicar el repositorio.
