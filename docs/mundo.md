# El mundo: lugares, mapas, objetos y tiendas

Cómo está montado el contenido del mundo de Eldoria, cómo se amplía y hacia dónde va. Estado a 9 de diciembre de 2026 (Etapa 4a del [roadmap](roadmap.md)). Para arrancar, probar y resolver problemas, la [guía operativa](operacion.md).

**Índice**

1. [La idea](#1-la-idea)
2. [Contenido y estado de cada partida](#2-contenido-y-estado-de-cada-partida)
3. [Lugares](#3-lugares)
4. [Mapas: registrar un lugar y recortarlo](#4-mapas-registrar-un-lugar-y-recortarlo)
5. [Moverse](#5-moverse)
6. [Objetos, inventario y equipo](#6-objetos-inventario-y-equipo)
7. [Tiendas y dinero](#7-tiendas-y-dinero)
8. [Escenarios](#8-escenarios)
9. [Quién decide qué](#9-quién-decide-qué)
10. [Receta: construir la península](#10-receta-construir-la-península)
11. [El mundo de ejemplo](#11-el-mundo-de-ejemplo)
12. [Lo que falta](#12-lo-que-falta)

---

## 1. La idea

Eldoria es una península con cuatro reinos. El mundo se construye como un sistema reutilizable, no escena a escena:

- Un **mapa grande** de la península. Sobre él se **registran lugares** (los reinos) y el juego enseña el **recorte** de cada uno.
- Dentro de cada reino, sus **ciudades y parajes**, registrados igual sobre el mapa del reino. Dentro de cada ciudad, sus **estructuras** (casas, posadas, castillos, cuevas…), y así hacia dentro.
- **Imágenes reutilizables:** la misma ilustración sirve para varios lugares, y un lugar sin imagen propia usa la del lugar de fuera.
- Después llegarán los **NPC**, las misiones, los encuentros y las historias.
- Todo lo ajusta el administrador **sin tocar código**. Hoy se hace desde el admin de Django; el objetivo es un editor propio en la web (sección 12).

Esta etapa deja hecha la base: lugares con mapas y recortes, caminos, objetos, tiendas y escenarios. Encima funcionan el movimiento, el inventario, el comercio y el cambio de equipo.

## 2. Contenido y estado de cada partida

El mundo se divide en dos partes que no se mezclan:

| | Qué es | Dónde vive | Quién lo cambia |
|---|---|---|---|
| **Contenido** | Lugares, caminos, imágenes, objetos, tiendas y escenarios. Es el mismo para todas las partidas | App `world` (`world/models.py`) | El administrador |
| **Estado de la partida** | Dónde está el héroe, qué lleva, qué tiene puesto, su dinero y lo que ha comprado en cada tienda | App `game`: `Campaign.place`, `Hero.money`, `InventoryItem`, `Purchase` | Solo el motor, a través de las acciones |

Una partida nunca modifica el contenido. Si un héroe se lleva el último mandoble del almacén, el almacén se queda sin mandobles **solo en esa partida**: las demás siguen viéndolo en la tienda.

Lo que lleva puesto se guarda **en un solo sitio**: las filas de su inventario marcadas como puestas. El héroe no tiene campos de armadura, escudo ni arma; su CA, su ataque y su daño salen de esas filas y de la base de cada objeto (`Hero.loadout`). Así no hay dos registros que puedan dejar de coincidir (E2 de la [segunda auditoría](auditoria_2026-12-09_servidor.md)).

## 3. Lugares

Un lugar (`Place`) tiene una clave fija (`slug`), un tipo, un lugar de fuera (`parent`), textos en español e inglés, una ilustración y, si se quiere, un mapa propio.

| Tipo | Ejemplo | ¿Se puede estar en él? |
|---|---|---|
| Región | La península de Eldoria | No: es un contenedor |
| Reino | Cada uno de los cuatro reinos | No: es un contenedor |
| Ciudad o pueblo | Villa del Roble | Sí |
| Paraje | Un bosque, un camino, unas colinas | Sí |
| Edificio | Posada, castillo, cueva, almacén | Sí |
| Estancia | Una habitación, la bodega de la posada | Sí |

**Contenedores.** No se puede estar «en un reino», solo en un lugar concreto de él. Las regiones y los reinos agrupan, tienen mapa y no aparecen como destino.

**Reglas que comprueba el admin** (`Place.clean()` y restricciones de la base de datos):

- Un lugar no puede estar dentro de sí mismo, ni a través de otros (sin ciclos).
- Un contenedor no puede ir dentro de un lugar que no lo es: un reino no puede estar dentro de un pueblo.
- La zona registrada necesita que el lugar de fuera tenga mapa, y tiene que caber en él.

**La clave (`slug`) no se cambia** una vez que hay partidas: es la que guardan sus turnos. El nombre visible sí se puede cambiar.

**Ilustración heredada.** Un lugar sin imagen usa la del primer lugar de fuera que tenga una (`Place.illustration`). La escena del chat enseña el nombre y la ilustración del lugar donde está el héroe. Sin lugares, enseña la imagen fija del escenario.

**Idiomas.** `name`/`name_en` y `description`/`description_en`. Si falta el inglés, se ve el español.

## 4. Mapas: registrar un lugar y recortarlo

Las imágenes (`Asset`, en el admin «Imágenes») son de cuatro clases: mapa, ilustración, retrato y objeto. Se suben una vez y se usan donde haga falta. Cada imagen guarda su ancho, su alto y su autoría (`credit`).

**Registrar un lugar** es marcar su zona en el mapa del lugar de fuera: `area_x`, `area_y` (la esquina de arriba a la izquierda), `area_w` y `area_h`, como fracciones de 0 a 1 del ancho y el alto de ese mapa. Se usan fracciones y no píxeles para que el mapa se pueda cambiar por otro de más resolución sin volver a registrar nada.

**Qué enseña el juego** (`world/maps.py → map_view`):

| El lugar… | Se ve |
|---|---|
| tiene mapa propio | El mapa entero, con las zonas de lo que hay dentro marcadas |
| no tiene mapa, pero sí zona en el de fuera | Un recorte del mapa de fuera alrededor de su zona, que se marca como «aquí» |
| no tiene ni mapa ni zona | El recorte del primer lugar de fuera que tenga zona: una estancia de la posada se ve en el recorte de la posada |
| no tiene nada de lo anterior | Sin mapa |

El recorte deja alrededor de la zona la mitad de su tamaño por cada lado (`MARGIN`), enseña como poco el 30 % del mapa (`MIN_SHARE`) para que se vea dónde está, y nunca se sale del mapa. Se agranda hasta la proporción con que se ve en pantalla, 2,4 de ancho por 1 de alto (`CROP_ASPECT`, igual que en `game.css`), centrado en la zona: así la pantalla no corta nada y la zona «aquí» se ve entera. Si el mapa es demasiado alto para esa proporción, el recorte es el que cabe y la pantalla deja bandas a los lados. Es un `viewBox` de SVG sobre la imagen original: **no se generan imágenes nuevas**, y el mismo mapa sirve para todos los lugares que contiene.

En el admin, la ficha de cada lugar tiene una vista previa, «así se ve en el juego», con las zonas dibujadas.

## 5. Moverse

Desde un lugar se puede ir (`Place.exits()`):

- **Hacia dentro:** a lo que contiene (de la villa a la posada).
- **Hacia fuera:** al lugar de fuera, si no es un contenedor (de la posada a la villa).

  Las dos direcciones tardan lo que diga `entry_minutes` del lugar de dentro.
- **Por caminos** (`Route`): entre dos lugares cualesquiera, en los dos sentidos, con su duración en minutos.

Moverse hace pasar ese tiempo en el reloj de la partida. No se puede con enemigos en pie. Al llegar, el Maestro de Juego cuenta el hecho y la descripción del lugar («Aria va a Almacén de suministros (2 min).»).

## 6. Objetos, inventario y equipo

**El catálogo de objetos** (`world.Item`) es contenido. Cada objeto tiene:

- Una clave fija.
- Su nombre en los dos idiomas.
- Un tipo: arma, armadura, escudo, equipo de aventura, consumible o tesoro.
- Su valor en monedas de cobre y, si se quiere, una imagen.

Las armas, armaduras y escudos llevan además su **base**: la entrada del manual de la que sacan su mecánica (daño, CA, si es a dos manos). Así se pueden crear «Espada del capitán» o «Espada élfica» con nombre e imagen propios y la mecánica de una espada larga. Al guardar, el motor comprueba que el tipo y la base encajan.

**Lo que el admin no deja cambiar** (E1), porque rompería partidas en curso:

- **Objetos de los packs de inicio** (los que nombran `STARTER_PACKS` y `COMMON_PACK`): ni su clave, ni su tipo, ni su base, y tampoco se pueden borrar. Los héroes nuevos los reciben por su clave. El nombre, la imagen, la descripción y el valor sí se cambian.
- **Cualquier objeto que algún héroe lleva puesto:** ni su tipo ni su base. El mensaje dice cuántos héroes lo llevan; se puede cambiar cuando nadie lo lleve puesto.

Si alguien cambia eso sin pasar por el admin (desde la consola o la base de datos), la partida afectada no se rompe con un error: sus turnos se rechazan con «Los datos de esta partida no son válidos…» y el registro dice qué partida es ([operacion.md §12](operacion.md#12-solución-de-problemas)).

La migración `world 0002` carga el catálogo inicial:

- Las armas, armaduras y escudos del manual, con su precio.
- Lo que traen los packs de inicio. Esos objetos no tienen precio en el manual: su valor es **provisional** ([reglas](reglas_aventuras_epicas.md), punto 37).

**Inventario** (`game.InventoryItem`): qué lleva el héroe, cuántas unidades y si lo lleva puesto. Es la única fuente de lo que lleva puesto. Hay como máximo una pieza puesta por hueco (arma, armadura y escudo). Un héroe nuevo recibe:

- El pack de inicio de su clase y el común (`engine/catalog.py → STARTER_PACKS`, `COMMON_PACK`), con lo de `STARTER_KITS` puesto.
- 2d10 mo.

**Equiparse y quitarse algo** se hace desde la Bolsa y tarda 1 minuto de juego. El motor comprueba lo mismo que al crear el héroe:

- Las armaduras y escudos que permite su clase.
- Que no se combinen un arma a dos manos y un escudo.

No se puede hacer con enemigos en pie.

## 7. Tiendas y dinero

**Dinero.** Todo se guarda en monedas de cobre: 1 mo = 10 mp = 100 mc. En pantalla se escribe con el menor número de monedas («1 mo 2 mp»), y en inglés gp, sp y cp.

**Tienda** (`Shop`): está en un lugar, tiene su nombre y su texto, y dice si compra objetos al héroe (`buys`). Sus artículos son `ShopItem`: un objeto del catálogo, con su precio (vacío: el valor del objeto) y sus existencias (vacío: sin límite).

**Precio mínimo.** Una tienda nunca cobra menos de lo que paga un comerciante por el mismo objeto (el 50 % de su valor). Si no, comprar y volver a vender daría dinero sin fin. El admin no deja guardar un precio por debajo, ni subir el valor de un objeto por encima del doble de lo que cuesta en alguna tienda; el mensaje dice el mínimo y qué tiendas cambiar. Si aun así queda un precio más bajo (guardado sin pasar por el admin), se cobra el mínimo: lo aplican el motor al comprar (`buy_price`, `engine/economy.py`) y la página de la tienda al mostrarlo.

**Comprar:** el motor comprueba que la tienda está donde está el héroe, que vende ese objeto, que quedan existencias en esta partida y que le llega el dinero. Se compran hasta 99 unidades de una vez. Comprar tarda 5 minutos de juego.

**Vender:** solo en tiendas que compran. El comerciante paga el 50 % del **valor** del objeto, no de su precio en la tienda (`Ruleset.sell_percent`, provisional). No se puede vender lo último que queda de algo que se lleva puesto: hay que quitárselo antes. Lo vendido no vuelve a las existencias de la tienda. Vender tarda 5 minutos de juego.

La página de la tienda (`/partidas/<id>/tienda/<tienda>/`) solo se abre si la tienda está donde está el héroe. Enseña lo que queda a la venta y lo que el comerciante le compraría. En combate, los botones no funcionan.

## 8. Escenarios

Un escenario (`Scenario`) tiene una clave, que es la de `Campaign.scenario`, y un **lugar de inicio**. Las partidas nuevas empiezan ahí. Una partida sin lugar, porque es anterior a los lugares o porque el escenario aún no existía, pasa al lugar de inicio la primera vez que se abre (`ensure_place`).

## 9. Quién decide qué

La regla de oro del proyecto se mantiene: **el motor decide, la IA solo propone y cuenta.**

- **Botones, no texto:** moverse, comprar, vender, equiparse y quitarse algo llegan de los botones de la página, nunca del intérprete. El esquema del modelo no los ofrece, y el motor rechaza que el modelo los proponga (S7).
- **El motor recibe solo lo que hay aquí** (`Surroundings`): los caminos que salen del lugar, y lo que vende la tienda con las existencias de esta partida. Un objeto que no está a la venta aquí, o un lugar al que no se llega desde aquí, se rechazan con un código (`not_for_sale`, `no_exit`…) y un texto traducido.
- **Sin el modelo:** estas acciones se resuelven y se cuentan sin llamar a Ollama. La narración son las frases de hechos más la descripción escrita del lugar, así que no gastan plazas del modelo ni cuentan para el límite de acciones escritas; tienen su propio límite por minuto y por día, porque cada una deja un turno (B7).
- **Como cualquier turno:** misma transacción, bloqueo de la partida y del héroe, revisión e idempotencia por `request_id`.

## 10. Receta: construir la península

Con lo que hay hoy, desde el admin (`/admin/`, sección «Mundo»):

1. **Imágenes:** sube el mapa de la península como imagen de clase «mapa».
2. **La península:** crea el lugar «Eldoria», de tipo región, con ese mapa.
3. **Los cuatro reinos:** de tipo reino, con Eldoria como lugar de fuera, y su zona marcada en el mapa de la península. Mira la vista previa para comprobarla. Si un reino tiene mapa propio, súbelo y asígnaselo: sus ciudades se registrarán sobre él.
4. **Ciudades y parajes:** dentro de su reino, con su zona en el mapa del reino.

   Un reino sin mapa propio no puede registrar zonas. Sus ciudades existen, pero no tendrán recorte hasta que el reino tenga mapa.
5. **Estructuras:** posadas, castillos y cuevas dentro de su ciudad, con su zona en el mapa de la ciudad y su `entry_minutes`.
6. **Caminos:** entre ciudades y parajes, con su duración. Dentro de una ciudad no hacen falta: se entra y se sale sin caminos.
7. **Tiendas:** en su lugar, con sus artículos, precios y existencias.
8. **Escenario:** dónde empieza la aventura.

Los textos van en los dos idiomas. Si falta el inglés, se verá el español.

## 11. El mundo de ejemplo

`manage.py seed_world_demo` crea o actualiza un mundo de ejemplo para probar el sistema. Se puede ejecutar varias veces y usa las ilustraciones del prototipo:

- **Villa del Roble** (en inglés, «Oak Village»): pueblo con mapa propio.
- **La posada del Roble:** registrada en el mapa del pueblo, con la ilustración de la taberna.
- **Almacén de suministros:** registrado en el mapa del pueblo, con la tienda «Almacén de Berta», que compra y vende equipo. Hay 2 unidades de cada pieza de combate; el resto, sin límite.
- **Bosque cercano:** a 45 minutos por un camino.
- **El escenario** `villa_del_roble`, que empieza en el pueblo.

Sus textos empiezan por «(Ejemplo)»: son de relleno hasta tener el trasfondo de verdad (roadmap, decisión 4).

## 12. Lo que falta

En orden aproximado; cada punto necesita tu visto bueno antes de empezar:

1. **Escribir para moverse y comerciar:** «voy a la posada», «compro una cuerda». Hoy solo hay botones. Hay que añadir `move`, `buy`… al esquema del intérprete, con los lugares y objetos visibles como opciones cerradas, en prompts `v8`. Después, ampliar el banco de pruebas con esos casos.
2. **Editor del mundo en la web** para el administrador:
   - Dibujar la zona de un lugar arrastrando sobre el mapa, en vez de escribir fracciones.
   - Subir y reutilizar imágenes.
   - Crear lugares, caminos, tiendas y, más adelante, NPC e historias.

   El modelo de datos ya está pensado para ello; falta la herramienta.
3. **NPC:** quién es, dónde está, qué sabe y con quién habla, con su retrato (imagen de clase «retrato»).
4. **Misiones, pistas y encuentros por lugar**, para dejar `spawn_foe` solo para desarrollo.
5. **Botín** y las demás piezas de la economía: recompensas, tiendas que reponen y precios definitivos.
6. **Viajes largos** entre reinos, con días de camino, cuando se diseñe la jornada.
