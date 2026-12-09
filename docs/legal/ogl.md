# OGL 1.0a en Crónicas de Eldoria

Las reglas del juego salen de *Aventuras Épicas* (Trukulo), que deriva de Microlite20 y Microlite74 y, a través de ellos, del System Reference Document de Wizards of the Coast. Todo eso se publica bajo la **Open Game License 1.0a**. Usar sus mecánicas obliga a cumplir la licencia (hallazgo H8 de la auditoría). **No es asesoramiento legal:** antes de publicar conviene que lo revise alguien que sepa de licencias.

## Qué hay hecho

- **Texto de la licencia:** `LICENSE-OGL.txt`, en la raíz del proyecto, copiado tal cual de <https://opengamingfoundation.org/ogl.html> el 9-dic-2026 (secciones 1 a 14 sin cambios). Delante lleva unas notas internas que la página web no muestra.
- **Página `/licencia/`:** muestra la licencia y su Sección 15. El pie de todas las páginas la enlaza («OGL 1.0a»). La sección 10 de la licencia exige acompañar el contenido con una copia.
- **Aviso automático:** mientras la Sección 15 tenga líneas «[PENDIENTE…]», `manage.py check --deploy` avisa con `main.W004`. La CI lo silencia a propósito (`DJANGO_SILENCED_CHECKS` en `.github/workflows/ci.yml`) para no quedarse en rojo. Quita esa línea cuando la sección esté completa.

## Qué falta antes de publicar

1. **Sección 15 completa.** Según la sección 6 de la licencia, hay que copiar **el texto exacto** de la Sección 15 de la obra que usamos, que debe incluir las de las obras de las que deriva, y añadir la nuestra. Hace falta el manual:
   - Pon los PDF de *Aventuras Épicas* en `docs/reglas/` (`AE_Manual.pdf`, `ae_print.pdf`) o pásame su Sección 15.
   - Cuando lo revisamos, el manual solo citaba el SRD. Si es así, las líneas de Microlite20 y Microlite74 hay que copiarlas de sus propios manuales.
   - La línea del SRD que hay ahora es la de la página de la Open Gaming Foundation (2000-2003, con la lista larga de autores). Hay que confirmar que es la que cita el manual.
2. **Nuestra línea de la Sección 15:** título, año y titular de los derechos (tu nombre, un seudónimo o una entidad). La decides tú.
3. **Identificación (sección 8)** y **Identidad de Producto (secciones 1e y 7):** hay que decir claramente qué es contenido abierto y qué no. Borrador para que lo apruebes:
   - **Open Game Content:** las reglas y los datos de juego de `engine/` (dados, `Ruleset`, catálogo de habilidades, armas, armaduras, razas y clases, bestiario, fórmulas de personaje, combate y acciones) y su resumen en `docs/reglas_aventuras_epicas.md`. También las reglas propias que derivan de ellas: la licencia trata las obras derivadas como contenido abierto.
   - **Identidad de Producto:** el nombre «Crónicas de Eldoria» y su emblema; el mundo (Villa del Roble y el resto de lugares), sus personajes, historias, misiones y textos narrativos; las ilustraciones, los iconos y el diseño de la interfaz.
   - El **código de la aplicación web** no es contenido de juego: su licencia (si se publica el código) es una decisión aparte.
4. **Nombres de los autores (sección 11):** no se pueden usar para promocionar el juego sin su permiso por escrito. El pie dice «Reglas basadas en «Aventuras Épicas»» como reconocimiento, no como reclamo. Revísalo antes de anunciar nada, y no uses esos nombres en publicidad.
5. **Lo que no se usa:** ni las ilustraciones del manual (Hakan Ackegard) ni su texto narrativo. Solo mecánicas.
