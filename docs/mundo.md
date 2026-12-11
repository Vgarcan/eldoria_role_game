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
- Todo lo ajusta el autor **sin tocar código**, en el **Taller del autor** (`/taller/`): lugares con sus zonas y caminos, imágenes, objetos, tiendas y escenarios. El admin de Django queda para casos raros. Quién puede editar se decide en un solo sitio, por si algún día los jugadores crean sus propias historias.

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

**Reglas que comprueban el taller y el admin** (`Place.clean()` y restricciones de la base de datos):

- Un lugar no puede estar dentro de sí mismo, ni a través de otros (sin ciclos).
- Un contenedor no puede ir dentro de un lugar que no lo es: un reino no puede estar dentro de un pueblo.
- La zona registrada necesita que el lugar de fuera tenga mapa, y tiene que caber en él.
- **Sin nombres repetidos en el mismo sitio:** dos lugares dentro del mismo lugar de fuera no pueden llamarse igual, ni en español ni en inglés. Se compara como lo lee una persona, sin mayúsculas, tildes ni espacios de más (`name_key`). En sitios distintos sí: dos pueblos pueden tener su «Posada».
- **Lugares en uso** (`_clean_in_use`), porque romperían partidas en curso:
  - Un lugar no pasa a región o reino si tiene tiendas, caminos o partidas, o si un escenario empieza en él.
  - Una región o un reino no deja de serlo si dentro tiene otra región o reino.
  - Ningún cambio de tipo o de lugar de fuera puede dejar sin ninguna salida un lugar donde hay partidas (`left_without_exit`: el propio lugar, los de dentro si pasa a contenedor y el lugar de fuera de antes). Si no hay partidas allí se permite, y el taller avisa de qué se ha quedado sin salida.

**La clave (`slug`) no se cambia** una vez que hay partidas: es la que guardan sus turnos. El nombre visible sí se puede cambiar.

**Borrar un lugar** (en el taller, al final de su ficha; también en el admin, con las mismas reglas). Se van con él sus caminos; sus imágenes se quedan en la biblioteca. No se deja (`Place.delete_blockers`) si:

- tiene lugares dentro (bórralos o llévalos a otro sitio antes);
- tiene tiendas;
- un escenario empieza en él;
- hay partidas en él;
- otro lugar **con partidas** se quedaría sin ninguna salida (`Place.stranded_by_delete`: el lugar de fuera, que ya no puede entrar en él, y los del otro lado de sus caminos).

Si ese otro lugar no tiene partidas, se deja: la ficha lo dice antes y el taller avisa después de lo que se ha quedado sin salida.

**Ilustración heredada.** Un lugar sin imagen usa la del primer lugar de fuera que tenga una (`Place.illustration`). La escena del chat enseña el nombre y la ilustración del lugar donde está el héroe. Sin lugares, enseña la imagen fija del escenario.

**Idiomas.** `name`/`name_en` y `description`/`description_en`. Si falta el inglés, se ve el español.

## 4. Mapas: registrar un lugar y recortarlo

Las imágenes (`Asset`, en el taller y en el admin «Imágenes») son de cuatro clases: mapa, ilustración, retrato y objeto. Se suben una vez y se usan donde haga falta. Cada imagen guarda su ancho, su alto y su autoría (`credit`). Al subirla se guarda en WebP, sin metadatos y con 4096 px de lado como mucho (`world/images.py`); no se admite SVG. Una imagen que hace de mapa de algún lugar no deja de ser mapa, y una imagen en uso no se borra desde el taller. Dos imágenes del mismo tipo no pueden tener el mismo título: en los desplegables no se distinguirían. Si se cambia o se quita el mapa propio de un lugar, las zonas de los de dentro eran fracciones del mapa anterior: el taller avisa, y las que se quedan sin mapa salen en lo pendiente.

**Registrar un lugar** es marcar su zona en el mapa del lugar de fuera: `area_x`, `area_y` (la esquina de arriba a la izquierda), `area_w` y `area_h`, como fracciones de 0 a 1 del ancho y el alto de ese mapa. Se usan fracciones y no píxeles para que el mapa se pueda cambiar por otro de más resolución sin volver a registrar nada.

**Qué enseña el juego** (`world/maps.py → map_view`):

| El lugar… | Se ve |
|---|---|
| tiene mapa propio | El mapa entero, con las zonas de lo que hay dentro marcadas |
| no tiene mapa, pero sí zona en el de fuera | Un recorte del mapa de fuera alrededor de su zona, que se marca como «aquí» |
| no tiene ni mapa ni zona | El recorte del primer lugar de fuera que tenga zona: una estancia de la posada se ve en el recorte de la posada |
| no tiene nada de lo anterior | Sin mapa |

El recorte deja alrededor de la zona la mitad de su tamaño por cada lado (`MARGIN`), enseña como poco el 30 % del mapa (`MIN_SHARE`) para que se vea dónde está, y nunca se sale del mapa. Se agranda hasta la proporción con que se ve en pantalla, 2,4 de ancho por 1 de alto (`CROP_ASPECT`, igual que en `place-map.css`), centrado en la zona: así la pantalla no corta nada y la zona «aquí» se ve entera. Si el mapa es demasiado alto para esa proporción, el recorte es el que cabe y la pantalla deja bandas a los lados. Es un `viewBox` de SVG sobre la imagen original: **no se generan imágenes nuevas**, y el mismo mapa sirve para todos los lugares que contiene.

**En el taller**, la zona se dibuja arrastrando sobre el mapa del lugar de fuera, con ratón o con el dedo, viendo las zonas de los demás lugares; o se escriben las cuatro fracciones en «Medidas exactas». La ficha enseña al lado «Así se ve en la partida». Si se cambia el lugar de fuera, la zona de antes se quita, porque era una fracción del otro mapa. El admin tiene la misma vista previa, pero la zona se escribe a mano.

## 5. Moverse

Desde un lugar se puede ir (`Place.exits()`):

- **Hacia dentro:** a lo que contiene (de la villa a la posada).
- **Hacia fuera:** al lugar de fuera, si no es un contenedor (de la posada a la villa).

  Las dos direcciones tardan lo que diga `entry_minutes` del lugar de dentro.
- **Por caminos** (`Route`): entre dos lugares concretos, en los dos sentidos, con su duración en minutos. Un camino se guarda una vez (origen y destino), pero se recorre y se ve desde los dos extremos.

  Reglas de un camino (`Route.clean`, las mismas en el taller y en el admin):
  - Une dos lugares distintos y concretos: no regiones ni reinos.
  - No repite otro: si ya hay uno de A a B, no se puede crear otro de B a A.
  - No va de un lugar a su lugar de fuera ni a uno de dentro: para eso están los «minutos para entrar o salir». Los caminos antiguos que lo hacían siguen funcionando, pero el taller los marca para quitarlos.

  Si hay dos maneras de llegar al mismo sitio, cuenta la más corta. `Place.connections()` da todas, con la que cuenta marcada, y `exits()` se queda con las que cuentan: es lo que ve el jugador en «Caminos» y lo único que el motor acepta para moverse.

Moverse hace pasar ese tiempo en el reloj de la partida. No se puede con enemigos en pie. Al llegar, el Maestro de Juego cuenta el hecho y la descripción del lugar («Aria va a Almacén de suministros (2 min).»).

## 6. Objetos, inventario y equipo

**El catálogo de objetos** (`world.Item`) es contenido. Cada objeto tiene:

- Una clave fija.
- Su nombre en los dos idiomas.
- Un tipo: arma, armadura, escudo, equipo de aventura, consumible o tesoro.
- Su valor en monedas de cobre y, si se quiere, una imagen.

Las armas, armaduras y escudos llevan además su **base**: la entrada del manual de la que sacan su mecánica (daño, CA, si es a dos manos). Así se pueden crear «Espada del capitán» o «Espada élfica» con nombre e imagen propios y la mecánica de una espada larga. Al guardar, el motor comprueba que el tipo y la base encajan.

**Lo que no se deja cambiar** (E1), ni en el taller ni en el admin, porque rompería partidas en curso:

- **Objetos de los packs de inicio** (los que nombran `STARTER_PACKS` y `COMMON_PACK`): ni su clave, ni su tipo, ni su base, y tampoco se pueden borrar. Los héroes nuevos los reciben por su clave. El nombre, la imagen, la descripción y el valor sí se cambian.
- **Cualquier objeto que algún héroe lleva puesto:** ni su tipo ni su base. El mensaje dice cuántos héroes lo llevan; se puede cambiar cuando nadie lo lleve puesto.
- **Nombres repetidos:** dos objetos del catálogo no pueden llamarse igual, ni en español ni en inglés (sin distinguir mayúsculas, tildes ni espacios). En las tiendas y en la bolsa no se distinguirían.

**En el taller** (Taller → Objetos):

- **La lista**, filtrable por tipo, enseña de cada objeto su mecánica («1d8 · a dos manos», «CA +3»), su valor en monedas y si está en los packs de inicio o en cuántas tiendas se vende.
- **La ficha** pide el nombre, el tipo, la «mecánica del manual» (las entradas salen agrupadas en armas, armaduras y escudos, cada una con su daño o su CA), el valor en tres casillas (mo, mp y mc; se guarda en cobre), los textos y una imagen de clase «objeto». La clave sale del nombre al crearlo y no cambia después.
- **Bloqueos:** en un objeto de los packs, o que alguien lleva puesto, el tipo y la mecánica salen bloqueados y la ficha dice por qué. Para algo distinto, se crea otro objeto.
- **Al lado:** cómo se ve en la partida, en qué tiendas se vende y a qué precio, y cuántos héroes lo llevan (y cuántos puesto).
- **Borrar:** solo un objeto que no está en los packs, que nadie lleva y que ninguna tienda vende. Si no se puede, la ficha dice por qué.

Si alguien cambia eso sin pasar por el taller ni el admin (desde la consola o la base de datos), la partida afectada no se rompe con un error: sus turnos se rechazan con «Los datos de esta partida no son válidos…» y el registro dice qué partida es ([operacion.md §12](operacion.md#12-solución-de-problemas)).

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

**Tienda** (`Shop`): está en un lugar, tiene su nombre y su texto, y dice si compra objetos al héroe (`buys`). Dos tiendas del mismo lugar no pueden llamarse igual. Sus artículos son `ShopItem`: un objeto del catálogo, con su precio (vacío: el valor del objeto) y sus existencias (vacío: sin límite).

**Precio mínimo.** Una tienda nunca cobra menos de lo que paga un comerciante por el mismo objeto (el 50 % de su valor). Si no, comprar y volver a vender daría dinero sin fin. El taller y el admin no dejan guardar un precio por debajo, ni subir el valor de un objeto por encima del doble de lo que cuesta en alguna tienda; el mensaje dice el mínimo y qué tiendas cambiar. Si aun así queda un precio más bajo (guardado sin pasar por ellos), se cobra el mínimo: lo aplican el motor al comprar (`buy_price`, `engine/economy.py`) y la página de la tienda al mostrarlo.

**Comprar:** el motor comprueba que la tienda está donde está el héroe, que vende ese objeto, que quedan existencias en esta partida y que le llega el dinero. Se compran hasta 99 unidades de una vez. Comprar tarda 5 minutos de juego.

**Vender:** solo en tiendas que compran. El comerciante paga el 50 % del **valor** del objeto, no de su precio en la tienda (`Ruleset.sell_percent`, provisional). No se puede vender lo último que queda de algo que se lleva puesto: hay que quitárselo antes. Lo vendido no vuelve a las existencias de la tienda. Vender tarda 5 minutos de juego.

La página de la tienda (`/partidas/<id>/tienda/<tienda>/`) solo se abre si la tienda está donde está el héroe. Enseña lo que queda a la venta y lo que el comerciante le compraría. En combate, los botones no funcionan.

**En el taller** (Taller → Tiendas, o «Tienda aquí» desde la ficha de un lugar):

- **La lista** enseña dónde está cada tienda, cuántos artículos tiene y si compra. Las que no venden nada salen también en lo pendiente de revisar.
- **La ficha** pide el nombre, dónde está (cualquier lugar salvo una región o un reino, agrupados por su lugar de fuera), si compra objetos al jugador y los textos.
- **El panel «A la venta»** lista cada artículo con su precio (o «su valor», si va vacío), sus existencias por partida («sin límite» si va vacío) y, si la tienda compra, lo que paga el comerciante por él. «Cambiar» abre su precio y sus existencias; «Quitar» lo deja de vender; «Poner a la venta» elige entre los objetos que aún no vende, agrupados por tipo. Los avisos salen en el mismo panel.
- **Quitar un artículo** olvida lo comprado en cada partida: si se vuelve a poner a la venta, sus existencias empiezan de nuevo. **Cerrar la tienda** borra con ella sus artículos y esas compras; lo que los héroes ya compraron se lo quedan.
- Los precios se escriben en tres casillas (mo, mp y mc). Un precio por debajo del mínimo se rechaza con el mínimo en el mensaje.

## 8. Escenarios

Un escenario (`Scenario`) tiene una clave, que es la de `Campaign.scenario`, y un **lugar de inicio**. Las partidas nuevas empiezan ahí. Una partida sin lugar, porque es anterior a los lugares o porque el escenario aún no existía, pasa al lugar de inicio la primera vez que se abre (`ensure_place`).

- **De momento el jugador no elige escenario:** todas las partidas nuevas son del de clave `villa_del_roble`, el valor por defecto de `Campaign.scenario` (`new_campaign_scenario()`). Si no existe, empiezan sin lugar, con las imágenes fijas de `game/scenes.py`, y la portada del taller lo avisa («Las partidas nuevas no tienen dónde empezar»).
- **En el taller** (Taller → Escenarios): el nombre, el lugar de inicio (solo lugares concretos, nunca una región ni un reino) y los textos. La ficha enseña cómo empieza la partida (el recorte del mapa, la ilustración y adónde se puede ir desde allí) y cuántas partidas son suyas. La descripción aún no se ve en la partida.
- **Cambiar el lugar de inicio** vale para las partidas nuevas y las que aún no tenían lugar; las que están en marcha no se mueven.
- **Lo que no se deja** (`Scenario.clean` y `delete_blockers`, también en el admin): dos escenarios con el mismo nombre; cambiar la clave de uno que buscan partidas (o el de las partidas nuevas), porque ya no lo encontrarían; y borrar el de las partidas nuevas o uno del que hay partidas.

## 9. Quién decide qué

La regla de oro del proyecto se mantiene: **el motor decide, la IA solo propone y cuenta.**

- **Botones, no texto:** moverse, comprar, vender, equiparse y quitarse algo llegan de los botones de la página, nunca del intérprete. El esquema del modelo no los ofrece, y el motor rechaza que el modelo los proponga (S7).
- **El motor recibe solo lo que hay aquí** (`Surroundings`): los caminos que salen del lugar, y lo que vende la tienda con las existencias de esta partida. Un objeto que no está a la venta aquí, o un lugar al que no se llega desde aquí, se rechazan con un código (`not_for_sale`, `no_exit`…) y un texto traducido.
- **Sin el modelo:** estas acciones se resuelven y se cuentan sin llamar a Ollama. La narración son las frases de hechos más la descripción escrita del lugar, así que no gastan plazas del modelo ni cuentan para el límite de acciones escritas; tienen su propio límite por minuto y por día, porque cada una deja un turno (B7).
- **Como cualquier turno:** misma transacción, bloqueo de la partida y del héroe, revisión e idempotencia por `request_id`.
- **Lo que el narrador sabe del sitio** (prompts `v8`): en los turnos escritos recibe la escena (`SceneContext`), que es el lugar y el de fuera, la **descripción que escribió el autor**, los caminos que salen, los comerciantes y los enemigos a la vista, además de los últimos turnos. Nada más: lo que no está escrito, el héroe no lo ve ni lo sabe. Por eso la descripción de cada lugar importa. Escríbela como lo que el héroe ve y oye al llegar, sin secretos: todo lo que pongas lo puede contar. Si el jugador escribe «voy a la posada», el héroe sigue donde está y el narrador le recuerda los caminos (punto 1 de la sección 12).

## 10. Receta: construir la península

Todos los pasos se hacen en el **taller** (`/taller/`):

1. **Imágenes:** sube el mapa de la península como imagen de clase «mapa» (Taller → Imágenes).
2. **La península:** crea el lugar «Eldoria», de tipo región, con ese mapa como «mapa propio».
3. **Los cuatro reinos:** desde la ficha de Eldoria, «Lugar dentro»: de tipo reino, con su zona dibujada sobre el mapa de la península. Mira «Así se ve en la partida» para comprobarla. Si un reino tiene mapa propio, súbelo y asígnaselo: sus ciudades se registrarán sobre él.
4. **Ciudades y parajes:** dentro de su reino, con su zona en el mapa del reino.

   Un reino sin mapa propio no puede registrar zonas. Sus ciudades existen, pero no tendrán recorte hasta que el reino tenga mapa.
5. **Estructuras:** posadas, castillos y cuevas dentro de su ciudad, con su zona en el mapa de la ciudad y su `entry_minutes`.
6. **Caminos:** entre ciudades y parajes, con su duración, desde el panel «Caminos» de la ficha de uno de los dos lugares. Dentro de una ciudad no hacen falta: se entra y se sale sin caminos. El panel enseña lo mismo que verá el jugador desde ese lugar.
7. **Objetos y tiendas:** los objetos nuevos que haga falta (Taller → Objetos; las armas, armaduras y escudos del manual ya están en el catálogo). Después, cada tienda desde la ficha de su lugar («Tienda aquí»), y en su panel «A la venta», sus artículos con su precio y sus existencias.
8. **Escenario:** dónde empieza la aventura (Taller → Escenarios). Para que las partidas nuevas empiecen ahí, su clave tiene que ser `villa_del_roble`.

Los textos van en los dos idiomas. Si falta el inglés, se verá el español. El inicio del taller avisa de lo que falta: el escenario de las partidas nuevas, lugares sin ilustración, sin zona o sin salida, tiendas sin nada a la venta, y lugares, tiendas y objetos sin inglés.

## 11. El mundo de ejemplo

Para una demo más grande (cuatro reinos, planos de ciudad, cuentas y partidas ya empezadas), ver [docs/demo.md](demo.md) (`manage.py seed_demo`).

`manage.py seed_world_demo` crea o actualiza un mundo de ejemplo para probar el sistema. Se puede ejecutar varias veces y usa las ilustraciones del prototipo:

- **Villa del Roble** (en inglés, «Oak Village»): pueblo con mapa propio.
- **La posada del Roble:** registrada en el mapa del pueblo, con la ilustración de la taberna.
- **Almacén de suministros:** registrado en el mapa del pueblo, con la tienda «Almacén de Berta», que compra y vende equipo. Hay 2 unidades de cada pieza de combate; el resto, sin límite.
- **Bosque cercano:** a 45 minutos por un camino.
- **El escenario** `villa_del_roble`, que empieza en el pueblo.

Sus textos empiezan por «(Ejemplo)»: son de relleno hasta tener el trasfondo de verdad (roadmap, decisión 4). Esas descripciones también le llegan al narrador, con la marca incluida.

## 12. Lo que falta

En orden aproximado; cada punto necesita tu visto bueno antes de empezar:

1. **Escribir para moverse y comerciar:** «voy a la posada», «compro una cuerda». Hoy solo hay botones: con `v8`, el intérprete lo toma como charla y el narrador cuenta que el héroe sigue donde está y qué caminos hay. Hay que añadir `move`, `buy`… al esquema del intérprete, con los lugares y objetos visibles como opciones cerradas, en prompts `v9`. Después, ampliar el banco de pruebas con esos casos.
2. **Completar el taller** (`/taller/`). Ya cubre todo el mundo: el inicio con lo pendiente, los lugares con la zona dibujable, sus caminos y el borrado, la biblioteca de imágenes, los objetos, las tiendas y los escenarios, y la parte «Juego» (10-dic), que vigila el servicio: si Ollama responde y tiene el modelo, las partidas en juego y las narraciones sin contar. Faltan:
   - Que el jugador elija escenario al crear la partida, cuando haya más de una aventura (decisión del autor), y que la descripción del escenario se vea en la partida.
   - Cuando el mundo crezca: buscar en las listas, migas de pan en la ficha, aviso si otra persona editó la misma ficha a la vez (hoy gana la última en guardar), duplicar un objeto o un lugar, abrir un lugar «como jugador» y exportar o importar el mundo.
   - Más adelante, las pantallas de NPC y aventuras, cuando existan sus piezas.
   - Si algún día los jugadores crean historias: que cada uno edite solo lo suyo (`taller/access.py`) y revisar lo que llega al modelo.
3. **NPC:** quién es, dónde está, qué sabe y con quién habla, con su retrato (imagen de clase «retrato»). Y, si lo decides, figurantes temporales que propone la IA y valida el servicio: un camarero, un guardia (roadmap, decisión 11).
4. **Misiones, pistas y encuentros por lugar**, para dejar `spawn_foe` solo para desarrollo.
5. **Botín** y las demás piezas de la economía: recompensas, tiendas que reponen y precios definitivos.
6. **Viajes largos** entre reinos, con días de camino, cuando se diseñe la jornada.
