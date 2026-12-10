# Reglas implementadas: «Aventuras Épicas»

Fuente: *Aventuras Épicas* (Trukulo), publicado bajo **OGL 1.0a**, basado a su vez en
Microlite20/Microlite74. El motor (`engine/`) implementa **solo reglas y datos
mecánicos**: razas, clases, habilidades y equipo con sus números.

**Fuera de alcance por decisión del proyecto:** textos de trasfondo, historia de razas,
descripciones narrativas e ilustraciones del manual. Los trasfondos del mundo
(Eldoria) los escribe el equipo. Las razas del catálogo solo llevan clave, nombre y
su efecto mecánico.

## Dónde vive cada cosa

| Qué | Archivo |
|---|---|
| Todos los números del reglamento (`Ruleset`) | `engine/ruleset.py` |
| Tablas de datos (habilidades, equipo, razas, clases) | `engine/catalog.py` |
| Atributos, PV, maná, equipo puesto (`Loadout`), CA y ataque | `engine/character.py` |
| Tiradas, ataque, iniciativa, experiencia y nivel | `engine/rules.py` |
| Rondas de combate: orden de iniciativa y enemigos que actúan | `engine/combat.py` |
| Acciones del jugador: atacar, pruebas, huir, descansar, estabilizarse, moverse, comprar, vender, equiparse y su tiempo | `engine/actions.py` |
| Monedas, dinero inicial y precio de venta | `engine/economy.py` |
| Packs de inicio (qué lleva cada clase al empezar) | `engine/catalog.py` (`STARTER_PACKS`, `COMMON_PACK`, `STARTER_KITS`) |
| Catálogo de objetos con nombre, imagen y precio (contenido, editable en el admin) | `world.Item`; carga inicial en `world/migrations/0002_catalogo_inicial.py` |
| Estado de entrada / resultados de salida | `engine/state.py`, `engine/results.py` |

Todos los números salen de `Ruleset` (`AE_RULESET` es el de *Aventuras Épicas*): dados,
crítico, daño mínimo, tirada de atributos (4d6 quedándose con los 3 mayores), PX por nivel,
dado de PV y PV mínimos al subir, cada cuántos niveles hay atributo o acción extra, umbrales
de muerte, estabilización (dificultad, PV al conseguirlo y PV que se pierden al fallar),
dificultades (normal y de huida), tope de unidades por compra y el tiempo que cuesta cada
acción. Un reglamento distinto se crea con `Ruleset(...)` y se valida al construirlo. El motor
usa siempre el que recibe, también para validar una intención (E7). El catálogo del motor
(`engine/catalog.py`) solo tiene la mecánica del equipo; su precio es contenido y está en
`world.Item`.

## Resumen de reglas

- Bono de atributo = (atributo − 10) / 2 hacia abajo. Atributos: FUE, DES, MEN.
- Generación: 4d6 descartando el menor, tres veces. Modificador racial aplicado después.
- PV iniciales = valor de FUE + 1d6. A 0 o menos: inconsciente y moribundo. Muerte a −10.
- Habilidad/salvación/iniciativa: 2d10 + bonos ≥ dificultad (10 / 15 / 20).
- Ataque: 2d10 + bono ≥ CA. Suma natural de 19 o 20: crítico, impacta siempre, daño máximo.
  Un impacto hace como mínimo 1 de daño.
- CA = 10 + bono DES + armadura + escudo. CA, ataque y daño los calcula el motor a partir
  de los atributos, el nivel, la clase y el equipo puesto (`combat_profile`).
- Iniciativa: 2d10 + bono DES (monstruos: 2d10 + su bono). Se tira al empezar el combate y
  se mantiene hasta que acaba. Cada ronda actúan todos los que están en pie, de mayor a menor.
- Maná = MEN + bono MEN × nivel. Coste de hechizo = nivel × 2 + 1 (favorito −1).
  Nivel máximo de hechizo = nivel / 2 hacia arriba. CD = 10 + nivel + bono MEN.
- Subida de nivel con 10 × nivel PX (máximo nivel 20): +1d6 + bono FUE a PV, +4 puntos de
  habilidad, +1 atributo en niveles múltiplos de 3, acción extra cada 5 niveles.

## Interpretaciones tomadas (AMBIGUO en el manual)

Cada una está marcada con `AMBIGUO` en el código. Hay que confirmarlas o cambiarlas.

1. **Acción extra:** «nivel 5 (2)» en Subida de nivel frente a «6 (2), 11 (3)» en Combate.
   Se usa nivel 5 (`actions_per_turn`).
2. **Habilidades:** la hoja de personaje trae *Prestidigitación* y omite *Leyes*; el
   manual hace lo contrario. Se sigue el manual (24 habilidades).
3. **Escudos de pícaro y mago:** el manual limita su armadura pero no menciona escudos.
   Se asume que no pueden usarlos.
4. **Armas a dos manos:** solo se marcan Mandoble y Hacha 2 manos.
5. **Bastón:** precio «1 mp» sin aclarar. Se lee como una moneda de plata: 10 mc (punto 33).
6. **Crítico:** se evalúa sobre la suma natural de los 2d10 (sin bonos). No se tiran dados
   de daño: se aplica el daño máximo (incluidos modificadores fijos).
7. **Pícaro/explorador, «+2 de daño en múltiplos de 5»:** se interpreta como acumulativo
   (+2 por cada 5 niveles). El del pícaro solo cuenta cuerpo a cuerpo y el del explorador
   siempre: así está transcrito del manual y no hay fuente que diga otra cosa (M13).
8. **CA de toque:** ignora armadura y también escudo.
9. **Muerte de monstruos:** el manual solo define la muerte de personajes (−10). Se usa 0
   para monstruos mediante `Combatant.dies_at`.
10. **Moribundo / estabilizar / sangrado:** el manual no los define. Ver regla propia en el punto 22.
11. **Subida de nivel:** el aumento de PV es como mínimo 1; los PV actuales suben lo mismo
    que el máximo (no hay curación completa).
12. **Dinero inicial:** ambiguo entre clase social y el 2d10 mo del pack de equipo. Se usan
    las 2d10 mo del pack (`Ruleset.starting_gold`); la clase social no se usa. Los héroes
    creados antes del inventario recibieron 11 mo, la media (punto 38).
13. **No existe en el manual:** botín, economía detallada ni «acciones diarias». Son
    decisiones de diseño nuestras (ver README).
14. **Reparto de atributos (decisión de diseño):** el manual permite asignar las tres tiradas
    «a gusto». Al crear el héroe el servidor tira y reparte automáticamente, el mayor al
    atributo principal de la clase (`ClassDef.attribute_order`). Pendiente: reasignación manual.
    Los puntos de atributo de los niveles 3, 6, 9… se reparten en la pantalla «Atributos»
    (+1 por punto). Cambian todo lo que se calcula con el atributo (ataque, CA, habilidades
    y maná máximo), pero no los PV máximos: los iniciales salen de la FUE al crear el héroe
    y cada nivel suma su propia tirada; no se recalculan hacia atrás (regla propia).
15. **Puntos de habilidad iniciales:** se conceden 4 en el nivel 1 (el manual solo dice +4 por
    nivel). Quedan sin repartir hasta que exista la pantalla de habilidades.
16. **Maná:** solo mago y clérigo tienen; el resto tiene 0.
17. **Equipo inicial:** cada clase recibe su pack de inicio del manual (`STARTER_PACKS`) más lo
    común a todos (`COMMON_PACK`: mochila, manta, 3 antorchas, yesca y pedernal, cuerda,
    cantimplora y 5 raciones) y 2d10 mo. Empieza con puesto lo de `STARTER_KITS`, que sale de
    su pack. Decisiones de diseño:
    - El guerrero y el explorador tienen dos packs en el manual; se usa el primero.
    - La «túnica» del mago es la armadura de tela (CA +1).
    - El clérigo lleva escudo mediano, como su pack (antes, pequeño). Solo afecta a héroes nuevos.

    El pack de guerrero (malla + escudo mediano) da CA 18 con DES +1, igual que el «Pack Guerrero 1».
18. **Arma a dos manos + escudo:** no se permite combinarlos (`Loadout` lo rechaza).
19. **Tope de nivel por habilidad:** el manual no lo fija; no hay tope. El bono total de una
    habilidad = nivel + bono del atributo + bono de clase.
20. **PX por monstruo (provisional):** el manual no los da. El lobo (estadísticas del bestiario:
    13 PV, CA 14, +3, 1d6+1) otorga 3 PX (`engine/bestiary.py`).
21. **Combate por rondas:** con enemigos en pie, atacar, hacer una prueba o intentar huir
    gasta la ronda del héroe; en esa ronda actúan todos por orden de iniciativa y cada
    enemigo en pie ataca al héroe. Conversar o pedir una aclaración no gastan la ronda. Con
    acciones extra (nivel 5, 10…), si el objetivo cae, los ataques restantes van al primer
    enemigo en pie. Quien se une a un combate ya empezado tira su iniciativa al principio de
    la ronda siguiente. El combate acaba cuando no queda ningún enemigo en pie.
22. **Héroe moribundo (0 a −9 PV), regla propia:** su única acción es intentar estabilizarse:
    prueba de Sanación/Hierbas (2d10 + nivel + bono MEN + bono de clase) contra 10. Éxito:
    recobra el sentido con 1 PV. Fallo: pierde 1 PV. A −10 muere. Si cae a mitad de ronda,
    los enemigos que aún no han actuado ya no actúan, y mientras está caído tampoco. No se
    consulta al modelo. Si cae en la misma ronda en que sube de nivel, suben sus PV máximos
    pero no recobra el sentido.
23. **Dificultad de las pruebas (S7), regla propia:** la decide el motor: normal (15) por
    defecto. El intérprete solo puede subirla a difícil (20) cuando la tarea lo es
    claramente; si propone «fácil» (10), por ejemplo porque el jugador lo dice, se queda en 15.
24. **Descanso, regla propia provisional:** sin enemigos a la vista, recupera todos los PV y
    el maná. No se permite si ya está al máximo. Su coste en acciones diarias llegará con el
    sistema de jornada.
25. **Clases y razas alternativas** (Bárbaro, Inmortal, Golem, Semiorco) no se han incluido.
26. **Armas ligeras (M13):** las clases que pueden usar DES con armas ligeras (guerrero,
    pícaro, explorador) usan el mejor de FUE y DES; a igualdad, FUE. Si usan DES, la FUE no
    suma al daño. Antes un guerrero con FUE 16 / DES 8 y daga atacaba con +1 en vez de +5.
27. **Armas a dos manos (M13):** el ×2 de FUE al daño solo se aplica a un bono positivo; una
    penalización de FUE cuenta una sola vez.
28. **Daño mínimo (M13):** un impacto hace como mínimo 1 de daño (`Ruleset.min_damage`),
    aunque las penalizaciones lo dejen en 0 o menos. Es la regla del SRD del que deriva el
    manual.
29. **Iniciativa (regla propia donde el manual calla):** a igual total actúa antes el héroe y,
    entre enemigos, el que apareció antes. Los monstruos tienen +0 de iniciativa mientras el
    bestiario no diga otra cosa (`MonsterDef.initiative_bonus`).
30. **Huir, regla propia:** solo con enemigos en pie. Prueba de Atletismo (2d10 + nivel +
    bono DES) contra 15 antes de que nadie actúe. Éxito: escapa sin daño y los enemigos se
    quedan atrás (salen de la escena sin dar PX). Fallo: pierde la ronda y todos los enemigos
    en pie le atacan.
31. **Tiempo de juego (provisional, hasta diseñar la jornada):** una ronda de combate (atacar,
    probar o huir en combate, estabilizarse) son 6 segundos; una prueba fuera de combate, 10
    minutos; el descanso, 8 horas; comprar o vender, 5 minutos; equiparse o quitarse algo, 1
    minuto; moverse, lo que dure el camino; conversar y aclarar, nada. La aventura empieza el
    día 1 a las 8:00 y la escena muestra el día y la hora.
32. **Objetivo del ataque (S7), regla propia:** con varios enemigos iguales a la vista, el
    objetivo lo dice el jugador: por su número («el lobo 2»), un ordinal («el segundo lobo») o
    el botón de ataque de cada enemigo. Si no lo dice, o el intérprete elige otro distinto, el
    Maestro de Juego pregunta a cuál ataca y el turno no tiene efectos ni gasta tiempo.
33. **Monedas (decisión de diseño):** el manual usa mo y mp sin dar el cambio. Se usa el habitual:
    1 mo = 10 mp = 100 mc. Todo se guarda en cobre (`engine/economy.py`).
34. **Comprar y vender, regla propia:** solo en una tienda del lugar donde está el héroe y sin
    enemigos en pie. Se compran hasta 99 unidades de una vez, si quedan existencias en la partida
    y llega el dinero. Al vender, el comerciante paga el 50 % del valor del objeto, redondeando
    hacia abajo (`Ruleset.sell_percent`, **provisional**), solo si esa tienda compra. Lo vendido
    no vuelve a la tienda. Una tienda nunca cobra menos de lo que paga un comerciante por el mismo
    objeto (`buy_price` en `engine/economy.py`): si no, comprar y vender daría dinero sin fin.
35. **Equiparse, regla propia:** sin enemigos en pie. Se aplican las mismas restricciones que al
    crear el héroe: las armaduras y escudos de su clase, y nunca un arma a dos manos con escudo.
    Lo que había en ese hueco queda en la bolsa. Lo último que queda de algo que se lleva puesto
    no se puede vender sin quitárselo antes.
36. **Moverse, regla propia:** sin enemigos en pie. Se puede entrar en lo que hay dentro del lugar
    o salir a lo de fuera, e ir por los caminos que salen de él. Cuesta el tiempo del camino.
    Detalle en `docs/mundo.md`.
37. **Precio de los objetos de aventura (provisional):** el manual no lo da. Valores de partida:

    | Objeto | Precio |
    |---|---|
    | Mochila | 2 mo |
    | Manta | 5 mp |
    | Antorcha | 1 mc |
    | Yesca y pedernal | 5 mp |
    | Cuerda (10 m) | 1 mo |
    | Cantimplora | 2 mp |
    | Ración de viaje (1 día) | 5 mp |
    | Ganzúas | 25 mo |
    | Garfio | 2 mo |

    Se cambian en el admin (Mundo → Objetos), sin tocar código.
38. **Héroes creados antes del inventario:** la migración `game 0011` les dio su pack de inicio,
    con lo que llevaban puesto marcado como puesto, y 11 mo si no tenían dinero.
39. **Equipo puesto, una sola fuente:** lo que lleva puesto el héroe solo está en su inventario.
    La CA, el ataque y el daño salen de la base de las piezas puestas (`loadout_of` en
    `engine/state.py`). Cuando la migración `game 0012` encontró un inventario que no coincidía
    con los antiguos campos del héroe, mandaron los campos, que eran lo que usaba el combate.
40. **Estado que el motor no admite** (`check_state` en `engine/actions.py`): un nivel por encima
    del máximo, PX que ya dan el nivel siguiente sin haber subido o dos enemigos con la misma
    referencia. Ese estado no se resuelve: el turno se rechaza sin efectos.

## Obligaciones OGL 1.0a (revisar antes de publicar)

Estado y pasos pendientes: `docs/legal/ogl.md`. Texto de la licencia: `LICENSE-OGL.txt`.


- Incluir el texto de la licencia OGL 1.0a con el proyecto.
- La *Sección 15* debe listar el contenido original: el manual solo cita el SRD de WotC;
  hay que añadir Microlite20, Microlite74 y *Aventuras Épicas*.
- No reutilizar las ilustraciones del manual (Hakan Ackegard) ni su texto narrativo.
- Colocar los PDF de referencia en `docs/reglas/` (`AE_Manual.pdf`, `ae_print.pdf`,
  `hoja_aventuras_Epicas.pdf`) si se quieren versionar con el proyecto.
