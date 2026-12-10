# Guía del Taller del autor

El taller (`/taller/`) es donde se construye el mundo de Eldoria sin tocar código ni entrar al admin: lugares, caminos, imágenes, objetos, tiendas y escenarios.

Esta guía enseña cómo se usa hoy, qué protege, qué falta y hacia dónde va. Está escrita a 10 de diciembre de 2026, en la rama `etapa-4b`, y el taller **aún no está terminado**: la sección 11 dice qué hay y qué no.

Las capturas son del mundo de ejemplo (`manage.py seed_world_demo`): Villa del Roble, su posada, su almacén y el bosque. Sus textos empiezan por «(Ejemplo)» porque son de relleno. La mayoría son del móvil, a 390 px, que es para lo que se diseña la web; dos son de escritorio.

**Índice**

1. [Quién entra](#1-quién-entra)
2. [Inicio: tu mundo y lo pendiente](#2-inicio-tu-mundo-y-lo-pendiente)
3. [Lugares](#3-lugares)
4. [Imágenes](#4-imágenes)
5. [Objetos](#5-objetos)
6. [Tiendas](#6-tiendas)
7. [Escenarios](#7-escenarios)
8. [Juego: el servicio y las partidas](#8-juego-el-servicio-y-las-partidas)
9. [Lo que el taller no te deja hacer, y por qué](#9-lo-que-el-taller-no-te-deja-hacer-y-por-qué)
10. [Pequeñas ayudas](#10-pequeñas-ayudas)
11. [Qué hay y qué no](#11-qué-hay-y-qué-no)
12. [Hacia dónde va](#12-hacia-dónde-va)
13. [Receta: un pueblo con su posada y su tienda](#13-receta-un-pueblo-con-su-posada-y-su-tienda)

---

## 1. Quién entra

- **El superusuario** entra y puede hacerlo todo.
- **Otra cuenta** entra si tiene permisos sobre el mundo, sin necesidad de ser del equipo. Se le dan en el admin: **Grupos**, un grupo con permisos de la app `world`, y la cuenta en ese grupo. También entra quien solo puede ver partidas (`game.view_campaign`), pero entonces solo ve el inicio y la parte «Juego» (sección 8).
- **Cada acción pide su permiso.** Por ejemplo, borrar una imagen pide «puede borrar imagen» y poner algo a la venta pide «puede añadir artículo a la venta». Quien solo puede ver, solo ve.
- **El enlace «Taller»** sale en la cabecera para quien puede entrar. A los demás, `/taller/` les responde «no existe».
- **Todo se decide en un solo archivo, `taller/access.py`.** Si algún día los jugadores crean sus propias historias, ahí se cambiará para que cada uno edite solo lo suyo.

## 2. Inicio: tu mundo y lo pendiente

<img src="img/taller/01-inicio.webp" width="300" alt="Inicio del taller en el móvil: cuántos lugares, caminos, imágenes, objetos, tiendas y escenarios hay, botones para crear y la lista de lo pendiente de revisar">

- **Arriba:** cuánto hay de cada cosa. Cada número lleva a su lista, si puedes abrirla. Los caminos no tienen lista propia: están en la ficha de cada lugar.
- **Debajo:** atajos para crear.
- **«Pendiente de revisar»:** los huecos del mundo. No son errores, porque el juego funciona igual, pero cada uno dice qué pasa en la partida si se queda así. Cada nombre lleva a su ficha para arreglarlo.

| Aviso | Qué pasa en la partida | Cómo se arregla |
|---|---|---|
| Las partidas nuevas no tienen dónde empezar | No existe su escenario (`villa_del_roble`): empiezan sin lugar, solo con la imagen fija, y no pueden moverse ni comerciar | Crea ese escenario (sección 7) |
| Lugares sin salida | No se puede ir a ellos ni salir de ellos | Añade un camino o mételo dentro de otro lugar |
| Lugares sin zona en el mapa | El lugar de fuera tiene mapa, pero no se ve dónde está | Dibuja su zona en su ficha |
| Zonas en un mapa que ya no está | Al lugar de fuera se le quitó el mapa | Dale otro mapa al de fuera, o guarda la ficha del de dentro (la zona se quita) |
| Nombres repetidos | Dos lugares en el mismo sitio, dos tiendas en el mismo lugar o dos objetos del catálogo con el mismo nombre, que no se distinguen | Cambia el nombre de uno |
| Lugares sin ilustración | El chat usa la imagen del escenario | Elige una ilustración, o una para el lugar de fuera |
| Tiendas sin nada a la venta | Se entra, pero no hay nada que comprar | Pon artículos a la venta |
| Sin traducir al inglés | Quien juegue en inglés lo verá en español | Rellena el nombre y el texto en inglés |
| Imágenes sin usar | Nada; quizá sobran | Úsalas o bórralas |

Cada persona solo ve los avisos de lo que puede ver: a quien solo lleva las imágenes no le salen los nombres de los lugares.

## 3. Lugares

### El árbol

<img src="img/taller/02-lugares.webp" width="300" alt="Lista de lugares en forma de árbol: el bosque y Villa del Roble, y dentro de la villa la posada y el almacén, con sus marcas de mapa propio y de zona marcada">

- **Cada lugar está dentro de otro:** la península, sus reinos, sus ciudades, sus edificios y sus estancias.
- **Las marcas** dicen qué lugar tiene mapa propio y cuál tiene su zona marcada en el mapa de fuera.
- **«Lugar dentro»** crea uno nuevo ya metido en ese.

> Las **regiones y los reinos** solo agrupan: en la partida no se puede estar «en un reino», solo en un sitio concreto de él. Por eso no tienen tiendas ni caminos.

### La ficha

<img src="img/taller/03-lugar-escritorio.webp" width="760" alt="Ficha de la posada en escritorio: a la izquierda qué es, dónde está y su zona sobre el mapa de la villa; a la derecha cómo se ve en la partida y sus caminos">

- **En escritorio**, la ficha va a la izquierda y, a la derecha, **«Así se ve en la partida»**: el recorte del mapa con el lugar marcado y su ilustración.
- **En el móvil** va todo seguido.
- **Por partes:**
  - **Qué es y dónde está:** nombre, tipo y «Dentro de».
  - **Su zona en el mapa:** ver más abajo.
  - **Textos:** la descripción es lo que se ve al llegar y lo único que el narrador sabe del sitio: cuando el jugador pregunta dónde está o qué hay, responde con ella, con los caminos y con las tiendas del lugar. Escríbela como lo que el héroe ve y oye al llegar, sin secretos, porque todo lo que pongas lo puede contar. Va en español y en inglés.
  - **Imágenes:** la ilustración y el mapa propio. El mapa propio es donde se marcan los lugares de dentro.
  - **Movimiento:** «Minutos para entrar o salir» es lo que se tarda en ir de aquí al lugar de fuera.
- **La clave** (por ejemplo `posada_del_roble`) se elige al crear el lugar, o sale del nombre, y **ya no cambia**: las partidas la usan. Va siempre en minúsculas.

### Su zona en el mapa

<img src="img/taller/04-lugar-zona.webp" width="300" alt="Editor de zona en el móvil: el mapa de la villa con la zona de la posada en rojo y la del almacén con borde discontinuo">

- **Para marcarla**, arrastra sobre el mapa del lugar de fuera, con el ratón o con el dedo.
- **Las zonas con borde discontinuo** son las de los demás lugares, para que no se pisen.
- **«Medidas exactas»** sirve para escribirla a mano, en fracciones del mapa de 0 a 1.
- **Si cambias el lugar de fuera**, la zona de antes se quita, porque era de otro mapa, y la ficha te avisa.

### Caminos

<img src="img/taller/05-lugar-caminos.webp" width="300" alt="Panel de caminos de la villa: la posada y el almacén, que están dentro, y el camino al bosque de 45 minutos con su casilla para cambiarlo y el botón Quitar">

- **El panel enseña adónde se puede ir desde aquí**, lo mismo que verá el jugador:
  - el lugar de fuera;
  - los de dentro;
  - los caminos.
- **Cada camino:**
  - lleva sus minutos, que se pueden cambiar;
  - se recorre en los dos sentidos;
  - se ve desde las dos fichas.
- **«Camino nuevo»** solo ofrece los sitios que aún no tienen camino con este.
- **Entre un lugar y el de fuera no hace falta camino:** para eso están sus minutos para entrar o salir.
- **«No cuenta»** sale si dos maneras llevan al mismo sitio: cuenta la más corta.
- **Al quitar el último camino** de un lugar, el taller avisa de que se ha quedado sin salida.

Debajo están **«Lo que hay dentro»** y **«Tiendas»**. Desde «Tiendas», **«Tienda aquí»** crea una tienda ya puesta en este lugar.

### Borrar un lugar

<img src="img/taller/15-lugar-no-se-borra.webp" width="300" alt="Final de la ficha de Villa del Roble: no se puede borrar porque tiene dos lugares dentro y el escenario Villa del Roble empieza en ella"> <img src="img/taller/16-lugar-borrar.webp" width="300" alt="Final de la ficha del bosque: Borrar el lugar abierto, avisa de que desaparece con su camino y de que sus imágenes se quedan en la biblioteca, con el botón rojo para confirmar">

- **Al final de la ficha**, «Borrar el lugar» pide un clic más para confirmar.
- **Se van con él sus caminos.** Sus imágenes se quedan en la biblioteca.
- **Antes hay que quitar lo que lo impide**, y la ficha lo dice (a la izquierda, la villa):
  - los lugares de dentro: bórralos o llévalos a otro sitio;
  - sus tiendas;
  - un escenario que empiece en él: elige otro lugar de inicio;
  - las partidas que están allí.
- **Nunca deja atrapada una partida.** Si al borrarlo otro lugar con partidas se quedaría sin salida, no se deja. Si en ese otro lugar no hay partidas, sí se deja: la ficha lo dice antes («Se quedarán sin salida») y avisa después.
- **Después** vuelves a la ficha del lugar de fuera, o a la lista si no tenía.

## 4. Imágenes

<img src="img/taller/06-imagenes.webp" width="300" alt="Biblioteca de imágenes filtrable por tipo: mapa, ilustración, retrato y objeto">

- **Una imagen sirve para muchos sitios:** se sube una vez y se elige donde haga falta.
- **Hay cuatro tipos:** mapa, ilustración, retrato y objeto. El «mapa propio» de un lugar solo ofrece mapas, y la imagen de un objeto, las de tipo «objeto».
- **Al subirla**, se guarda en WebP, sin los metadatos de la foto y con 4096 px de lado como mucho. Se admiten JPG, PNG, WebP o GIF de hasta 5 MB.
- **Su ficha** dice dónde se usa. Una imagen en uso no se borra, y la que es mapa de un lugar no deja de ser mapa.

## 5. Objetos

<img src="img/taller/07-objetos.webp" width="300" alt="Catálogo de objetos filtrable por tipo, cada uno con su imagen, su mecánica, su valor y marcas como Pack de inicio o En 1 tienda">

- **El catálogo es uno para todas las tiendas y todas las partidas.** Ya trae las armas, armaduras y escudos del manual, y lo que llevan los packs de inicio.
- **Cada fila** dice su tipo, su mecánica («Armadura · CA +3»), su valor en monedas, si está en los packs de inicio y en cuántas tiendas se vende.

<img src="img/taller/08-objeto-nuevo.webp" width="300" alt="Ficha de objeto nuevo: nombre, tipo, mecánica del manual, clave y valor en tres casillas mo, mp y mc">

- **Mecánica del manual:**
  - Un arma, armadura o escudo saca de aquí su daño o su CA.
  - El desplegable **solo enseña las entradas del tipo elegido**, cada una con su mecánica («Espada larga · 1d8»).
  - Los demás tipos (equipo, consumible, tesoro) no tienen mecánica, y el desplegable se queda en «Ninguna».
  - Así se crea «Espada de Aldric» con nombre e imagen propios y la mecánica de una espada larga.
- **El valor** se escribe en tres casillas: mo, mp y mc (1 mo = 10 mp = 100 mc).
  - Es el precio si la tienda no pone otro.
  - Al comprárselo al jugador, el comerciante paga la mitad.
- **Al lado**, en la ficha de uno que ya existe:
  - cómo se ve en la partida;
  - en qué tiendas se vende y a qué precio;
  - cuántos héroes lo llevan.

<img src="img/taller/09-objeto-bloqueado.webp" width="300" alt="Ficha de la cuerda con el aviso de que está en los packs de inicio y su tipo y su mecánica no se pueden cambiar">

- **Objetos bloqueados:** en uno que está en los packs de inicio, o que algún héroe lleva puesto, el tipo y la mecánica salen bloqueados y la ficha dice por qué. Cambiarlos rompería el equipo de quien ya juega.
- **Si necesitas algo distinto, crea otro objeto.** El nombre, la imagen, los textos y el valor sí se cambian.
- **Solo se borra** un objeto que no está en los packs, que nadie lleva y que ninguna tienda vende. Si no se puede, la ficha dice por qué.

## 6. Tiendas

<img src="img/taller/11-tienda-escritorio.webp" width="760" alt="Ficha de la tienda en escritorio: qué es y dónde está, si compra objetos, y al lado cómo se ve en la partida y el botón para cerrarla">

- **Una tienda está en un lugar concreto**, nunca en una región ni en un reino.
- **Lo más fácil es crearla desde la ficha de su lugar**, con «Tienda aquí».
- **«Compra objetos al jugador»** decide si en ella también se puede vender.
- **En la partida**, quien esté en ese lugar la ve en «Comercio».

<img src="img/taller/10-tienda-a-la-venta.webp" width="300" alt="Panel A la venta: cada artículo con su precio, sus existencias y lo que paga el comerciante; uno abierto con sus casillas de precio y existencias">

- **El panel «A la venta»** lista cada artículo con:
  - su **precio** («su valor» si va vacío);
  - sus **existencias por partida** («sin límite» si va vacío);
  - si la tienda compra, **lo que paga el comerciante** por él.
- **«Cambiar»** abre el precio y las existencias de ese artículo.
- **«Quitar»** lo deja de vender.
- **«Poner a la venta»**, al final del panel, elige entre los objetos que aún no vende, agrupados por tipo.
- **Precio mínimo:** ninguna tienda cobra menos de lo que paga un comerciante por el mismo objeto. Si no, comprar y vender daría dinero sin fin. Si lo intentas, el aviso dice el mínimo.
- **Quitar un artículo** olvida lo comprado en cada partida: si vuelves a ponerlo a la venta, las existencias empiezan de nuevo.
- **Cerrar la tienda** borra sus artículos. Lo que los héroes ya compraron se lo quedan.

## 7. Escenarios

<img src="img/taller/13-escenarios.webp" width="300" alt="Lista de escenarios en el móvil: Villa del Roble, que empieza en Villa del Roble, con 2 partidas y la marca Partidas nuevas">

- **Un escenario es el punto de partida de una aventura:** el lugar donde aparece el héroe al empezar.
- **Cada partida guarda la clave de su escenario.** De momento el jugador no elige: todas las partidas nuevas son del escenario de clave `villa_del_roble`, que sale con la marca «Partidas nuevas».
- **Si ese escenario no existe**, las partidas nuevas empiezan sin lugar: solo con la imagen fija, sin moverse ni comerciar. La lista y la portada lo avisan, y «Crearlo» abre la ficha con esa clave ya puesta.
- **La lista** dice dónde empieza cada uno, cuántas partidas son suyas y si su lugar de inicio no tiene salida.

<img src="img/taller/14-escenario.webp" width="300" alt="Ficha del escenario Villa del Roble: así empieza la partida, con el recorte del mapa, la ilustración y adónde se puede ir desde allí; debajo, cuántas partidas son suyas y por qué no se puede borrar">

- **La ficha:**
  - **Qué es y dónde empieza:** el nombre y el lugar de inicio. Solo ofrece lugares concretos: no se empieza en una región ni en un reino.
  - **Textos:** de qué va, en los dos idiomas. De momento solo se ve en el taller, no en la partida.
  - **La clave** se elige al crearlo y ya no cambia: las partidas lo buscan por ella.
- **«Así empieza la partida»** enseña el lugar de inicio como lo verá el jugador y adónde podrá ir desde allí. Si no tiene salida, lo dice.
- **Cambiar el lugar de inicio** solo afecta a las partidas nuevas y a las que aún no tenían lugar. Las que están en marcha no se mueven.
- **Solo se borra** un escenario que no es el de las partidas nuevas y del que no hay ninguna partida. El lugar donde empieza no se toca.

## 8. Juego: el servicio y las partidas

<img src="img/taller/17-juego.webp" width="300" alt="Parte Juego en el móvil: el Maestro de Juego responde y tiene el modelo cargado, con el modelo, el tiempo de respuesta y las plazas; debajo, las acciones rechazadas por el servicio, las llamadas al modelo de las últimas 24 horas y las partidas en juego">

El enlace **«Juego»**, al final de la barra del taller, abre una página que **solo mira**: no cambia nada, no narra ni reintenta. Sirve para saber, sin entrar al servidor, si el juego está funcionando.

- **Maestro de Juego.** Al abrir la página se le pregunta a Ollama si responde y si tiene el modelo; la página no espera más de 3 segundos.
  - **Verde:** responde y tiene el modelo cargado.
  - **Ámbar:** responde y tiene el modelo, pero no cargado. La primera acción tardará más, porque lo carga.
  - **Rojo:** no responde, responde con un error HTTP (si usa clave, revísala), no responde como Ollama, o no tiene el modelo. Cada caso dice qué revisar.
  - Debajo: el modelo, cuánto tardó en responder, las plazas ocupadas, las que tiene cada jugador y el plazo de cada operación.
  - **Nunca enseña la dirección del servidor.** Si un error la trae, se tapa.
  - Con el Maestro de Juego falso (el de pruebas y desarrollo) lo dice y no comprueba nada.
- **Acciones rechazadas por el servicio (24 h):** las que el jugador no pudo hacer por culpa del servicio, no suya. Son tres grupos: Maestro de Juego no disponible, sin plaza libre, y error interno o interrumpidas. Se cuentan en los dos idiomas.
- **Llamadas al modelo (24 h):** cuántas para interpretar y cuántas para narrar, cuántas fallaron y cuánto tardaron de media y como mucho. También con qué versión de los prompts y qué modelo, y los cinco últimos fallos (sin direcciones).
- **Partidas en juego (24 h):** las que tuvieron alguna acción, la más reciente primero (hasta 20). De cada una solo se ve el título, el héroe, dónde está, cuántas acciones hizo y hace cuánto. **Ningún dato del jugador.**
  - **«Datos no válidos»:** el motor no acepta los datos guardados de la partida, así que no podrá jugar. Solo pasa si se tocaron sin el admin.
  - **«Sin lugar»:** la partida no está en ningún lugar, así que no puede moverse ni comerciar.
- **Narraciones sin contar:** acciones ya resueltas cuyo texto aún no se ha escrito, separadas en fallidas, narrándose y en cola. El jugador las reintenta desde su partida («Reintentar narración»); tras 5 intentos fallidos se cuentan solo los hechos.

**Quién ve qué.** Entra quien puede ver partidas (`game.view_campaign`). Las llamadas al modelo piden además ver invocaciones de la IA (`game.view_aiinvocation`). Las narraciones sin contar y los rechazos piden ver turnos (`game.view_turn`). El superusuario lo ve todo.

## 9. Lo que el taller no te deja hacer, y por qué

Todas estas reglas están en el modelo (`world/models.py`), así que valen igual en el taller que en el admin.

<img src="img/taller/12-nombre-repetido.webp" width="300" alt="Ficha de objeto con el error: ya hay un objeto llamado Espada larga">

| No te deja… | Por qué |
|---|---|
| Dos lugares con el mismo nombre **en el mismo sitio**, dos tiendas con el mismo nombre **en el mismo lugar**, dos objetos o dos escenarios con el mismo nombre, o dos imágenes del mismo tipo con el mismo título | En la partida y en los desplegables no se distinguirían. Cuenta igual «Posada», «POSADA» y «posáda»; también el nombre en inglés. Dos «Posada» en pueblos distintos sí se pueden |
| Convertir en región o reino un lugar con tiendas, caminos o partidas, o donde empieza un escenario | En una región o un reino no se puede estar |
| Que un reino o una región deje de serlo si tiene otra región o reino dentro | Una región o un reino solo puede estar dentro de otra región o reino |
| Un cambio que deje **sin salida** un lugar donde hay partidas (por ejemplo, sacar la posada del pueblo) | El héroe no podría irse. Añade antes un camino. Si no hay partidas allí, se deja hacer, pero avisa |
| Borrar un lugar con lugares dentro, tiendas, partidas o un escenario que empiece en él | Se perdería contenido sin querer, o una partida se quedaría sin lugar. Quítalo antes; sus caminos sí se van con él |
| Borrar un lugar si así otro lugar **con partidas** se quedaría sin salida | El héroe no podría irse. Añade antes otro camino |
| Que un escenario empiece en una región o un reino | En una región o un reino no se puede estar |
| Borrar el escenario de las partidas nuevas, o uno del que hay partidas, o cambiarle la clave (solo se podría en el admin) | Las partidas lo buscan por su clave: las nuevas empezarían sin lugar |
| Cambiar el tipo o la mecánica de un objeto de los packs o que alguien lleva puesto | Cambiaría el equipo de quien ya juega |
| Borrar un objeto que alguien lleva o que se vende, o una imagen en uso | Se quedarían sin él sin que nadie se diera cuenta |
| Un precio por debajo de lo que paga un comerciante | Se podría ganar dinero sin fin |
| Las claves «nuevo» y «nueva», o una clave con mayúsculas | Las dos palabras las usan las direcciones del taller para crear. Las mayúsculas se pasan a minúsculas solas |
| Un camino repetido (también al revés), entre un lugar y el de fuera, o hacia una región o un reino | No haría falta, o no contaría |

**Avisos (sí te deja, pero te lo dice):**

- Un lugar se ha quedado sin salida (al quitar un camino, al moverlo o al borrar el de al lado).
- Has cambiado o quitado el mapa propio de un lugar y los de dentro tenían su zona marcada en el anterior: revísalas.
- La zona de antes era de otro mapa y se ha quitado.

## 10. Pequeñas ayudas

- **Cambios sin guardar:** si sales de una ficha con algo cambiado, el navegador te pregunta antes de perderlo. También si el formulario volvió con errores.
- **Un solo envío:** el segundo clic en «Crear» o «Guardar» no hace nada mientras se envía el primero. Antes, un doble clic podía crear dos objetos iguales.
- **Dos personas a la vez:** si dos autores guardan a la vez algo que choca (la misma clave, el mismo artículo), al segundo le sale un aviso en el formulario en vez de un error.
- **Los avisos de un panel** (caminos, artículos) salen dentro del panel, que es adonde vuelve la página.
- **Sin JavaScript** todo sigue funcionando: el servidor comprueba siempre.

## 11. Qué hay y qué no

| | Estado |
|---|---|
| Lugares: árbol, ficha, zona en el mapa, vista previa | ✅ En el taller |
| Caminos | ✅ En el taller |
| Imágenes | ✅ En el taller |
| Objetos | ✅ En el taller |
| Tiendas y lo que venden | ✅ En el taller |
| Lo pendiente de revisar | ✅ En el taller |
| Escenarios (dónde empieza una aventura) | ✅ En el taller |
| Borrar lugares | ✅ En el taller, con sus protecciones (también en el admin) |
| Ver si el Maestro de Juego responde, las partidas en juego y las narraciones sin contar | ✅ En el taller (Juego), solo lectura |
| Ver lo que tiene cada héroe y lo que se ha comprado | 🟡 En el admin, solo lectura |
| NPC, misiones, encuentros, botín | ❌ Aún no existen en el juego |
| Historias creadas por jugadores | ❌ Idea abierta (sección 12) |

## 12. Hacia dónde va

**Mejoras del editor que harán falta cuando el mundo crezca:**

- **Buscar** en las listas de lugares y objetos, y **migas de pan** en la ficha (Península › Reino › Ciudad › Posada).
- **Aviso si otra persona editó la misma ficha** mientras la tenías abierta. Hoy gana la última en guardar.
- **Duplicar** un objeto o un lugar como punto de partida.
- **Abrir el lugar «como jugador»** en una partida de prueba.
- **Exportar e importar el mundo** (o una parte) para copias de seguridad o para compartirlo.
- **Que la descripción del escenario se vea en la partida**, por ejemplo al crearla o en la primera narración.

**Lo que traerá la Etapa 4b** (necesita tu trasfondo; el taller no inventa historia):

- **NPC**, con su retrato (las imágenes de tipo «retrato» ya existen), dónde está, qué sabe y con quién habla.
- **Misiones, pistas y encuentros** según el lugar, y **botín**.
- La aventura de Villa del Roble de principio a fin.

**Si algún día los jugadores crean sus historias:**

- Cada autor editaría solo lo suyo (se cambia en `taller/access.py`).
- Haría falta revisar lo que llega al Maestro de Juego.
- Todo lo de hoy ya es reutilizable y no depende de ninguna historia concreta: los lugares, los objetos y las tiendas sirven para cualquiera.

**Decisiones tuyas pendientes:**

- **Objetos que valen 1 mc** (la antorcha): el comerciante paga la mitad redondeando hacia abajo, así que paga 0 mc. ¿Se quedan así o esas tiendas no los compran?
- **Nombres repetidos:** hoy se bloquean en el mismo sitio, en la misma tienda y en el catálogo. Si prefieres solo avisar, se cambia en el modelo.
- **¿El jugador elige escenario al crear la partida?** Hoy todas empiezan en el de clave `villa_del_roble`. Tiene sentido cuando haya más de una aventura.

## 13. Receta: un pueblo con su posada y su tienda

1. **Imágenes:** sube el mapa del pueblo (tipo «Mapa») y la ilustración de la posada (tipo «Ilustración»). Taller → Imágenes → «Subir imagen».
2. **El pueblo:** Taller → Lugares → «Nuevo lugar».
   - Tipo «Ciudad o pueblo».
   - Dentro de su reino, si ya existe, con su zona en el mapa del reino.
   - Mapa propio: el que acabas de subir.
3. **La posada:** en la ficha del pueblo, «Lugar dentro».
   - Tipo «Edificio».
   - Dibuja su zona sobre el mapa del pueblo.
   - Elige su ilustración y escribe su descripción en los dos idiomas.
   - Pon sus «Minutos para entrar o salir».
4. **La tienda:** en la ficha del edificio donde va, «Tienda aquí». Nombre, si compra y su texto.
5. **Lo que vende:** en la ficha de la tienda, «Poner a la venta» para cada objeto, con su precio (vacío: su valor) y sus existencias (vacío: sin límite). Si falta un objeto, créalo antes en Taller → Objetos.
6. **Los caminos:** desde la ficha del pueblo, «Camino nuevo» hacia los otros pueblos o parajes, con sus minutos.
7. **Revisa el inicio:** lo pendiente te dice qué falta (zonas, ilustraciones, inglés, salidas).
8. **Dónde empieza la aventura:** Taller → Escenarios → «Nuevo escenario», y elige el lugar de inicio. Para que las partidas nuevas empiecen ahí, su clave tiene que ser `villa_del_roble`: si falta, la portada lo avisa y «Crearlo» la pone sola.

Detalle técnico de todo esto en [mundo.md](mundo.md) y [operacion.md §10](operacion.md#10-admin-de-django-y-comandos).
