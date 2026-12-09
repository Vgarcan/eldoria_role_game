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
| Tablas de datos (habilidades, equipo, razas, clases) | `engine/catalog.py` |
| Atributos, PV, maná, CA, perfiles de ataque | `engine/character.py` |
| Tiradas, ataque, ronda, experiencia y nivel | `engine/rules.py` |
| Estado de entrada / resultados de salida | `engine/state.py`, `engine/results.py` |

## Resumen de reglas

- Bono de atributo = (atributo − 10) / 2 hacia abajo. Atributos: FUE, DES, MEN.
- Generación: 4d6 descartando el menor, tres veces. Modificador racial aplicado después.
- PV iniciales = valor de FUE + 1d6. A 0 o menos: inconsciente y moribundo. Muerte a −10.
- Habilidad/salvación/iniciativa: 2d10 + bonos ≥ dificultad (10 / 15 / 20).
- Ataque: 2d10 + bono ≥ CA. Suma natural de 19 o 20: crítico, impacta siempre, daño máximo.
- CA = 10 + bono DES + armadura + escudo.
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
5. **Bastón:** precio «1 mp» sin aclarar (¿plata?). Se deja sin precio.
6. **Crítico:** se evalúa sobre la suma natural de los 2d10 (sin bonos). No se tiran dados
   de daño: se aplica el daño máximo (incluidos modificadores fijos).
7. **Pícaro/explorador, «+2 de daño en múltiplos de 5»:** se interpreta como acumulativo
   (+2 por cada 5 niveles).
8. **CA de toque:** ignora armadura y también escudo.
9. **Muerte de monstruos:** el manual solo define la muerte de personajes (−10). Se usa 0
   para monstruos mediante `Combatant.dies_at`.
10. **Moribundo / estabilizar / sangrado:** el manual no los define. Ver regla propia en el punto 22.
11. **Subida de nivel:** el aumento de PV es como mínimo 1; los PV actuales suben lo mismo
    que el máximo (no hay curación completa).
12. **Dinero inicial:** ambiguo entre clase social y el 2d10 mo del pack de equipo.
13. **No existe en el manual:** botín, economía detallada ni «acciones diarias». Son
    decisiones de diseño nuestras (ver README).
14. **Reparto de atributos (decisión de diseño):** el manual permite asignar las tres tiradas
    «a gusto». Al crear el héroe el servidor tira y reparte automáticamente, el mayor al
    atributo principal de la clase (`ClassDef.attribute_order`). Pendiente: reasignación manual.
15. **Puntos de habilidad iniciales:** se conceden 4 en el nivel 1 (el manual solo dice +4 por
    nivel). Quedan sin repartir hasta que exista la pantalla de habilidades.
16. **Maná:** solo mago y clérigo tienen; el resto tiene 0.
17. **Equipo inicial (provisional):** cada clase nace con un kit fijo y legal
    (`STARTER_KITS`) en vez de los «packs» del manual, aún no volcados. El kit de guerrero
    (malla + escudo mediano) da CA 18 con DES +1, igual que el «Pack Guerrero 1».
18. **Arma a dos manos + escudo:** no se permite combinarlos.
19. **Tope de nivel por habilidad:** el manual no lo fija; no hay tope. El bono total de una
    habilidad = nivel + bono del atributo + bono de clase.
20. **PX por monstruo (provisional):** el manual no los da. El lobo (estadísticas del bestiario:
    13 PV, CA 14, +3, 1d6+1) otorga 3 PX (`engine/bestiary.py`).
21. **Combate simplificado:** una acción por bando y solo el objetivo contraataca; no hay
    iniciativa ni acciones extra todavía (las funciones existen en `engine/rules.py`).
22. **Héroe moribundo (0 a −9 PV), regla propia:** su única acción es intentar estabilizarse:
    prueba de Sanación/Hierbas (2d10 + nivel + bono MEN + bono de clase) contra 10. Éxito:
    recobra el sentido con 1 PV. Fallo: pierde 1 PV. A −10 muere. Mientras está caído, los
    enemigos no actúan (no hay paso del tiempo todavía). No se consulta al modelo.
23. **Dificultad de las pruebas:** la propone el intérprete, pero solo se aceptan 10, 15 o 20.
24. **Descanso, regla propia provisional:** sin enemigos a la vista, recupera todos los PV y
    el maná. No se permite si ya está al máximo. Su coste real (tiempo, acciones diarias)
    llegará con el sistema de jornada.
25. **Clases y razas alternativas** (Bárbaro, Inmortal, Golem, Semiorco) no se han incluido.

## Obligaciones OGL 1.0a (revisar antes de publicar)

- Incluir el texto de la licencia OGL 1.0a con el proyecto.
- La *Sección 15* debe listar el contenido original: el manual solo cita el SRD de WotC;
  hay que añadir Microlite20, Microlite74 y *Aventuras Épicas*.
- No reutilizar las ilustraciones del manual (Hakan Ackegard) ni su texto narrativo.
- Colocar los PDF de referencia en `docs/reglas/` (`AE_Manual.pdf`, `ae_print.pdf`,
  `hoja_aventuras_Epicas.pdf`) si se quieren versionar con el proyecto.
