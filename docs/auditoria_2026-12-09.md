# Auditoría del proyecto (9 de diciembre de 2026)

Estado de lo construido hasta hoy, para decidir cómo seguir. Los códigos (por ejemplo **M1**, **S3**, **U2**) se usan en [roadmap.md](roadmap.md).

## Resumen

**La base es sana.** Las dos promesas centrales del proyecto se cumplen y están probadas:

- **El motor manda:** ninguna respuesta del modelo puede conceder efectos.
- **Cada jugador solo ve lo suyo:** el aislamiento entre usuarios no tiene fugas.

Las 212 pruebas pasan en unos 2 s y el motor tiene cerca de un 95 % de líneas cubiertas. No se encontró ningún fallo crítico.

**Lo que falla se agrupa en cuatro frentes:**

1. **Fallos concretos del motor y del servicio de turnos.** Errores 500 con entradas raras, turnos que se quedan atascados y el maná que no crece al subir de nivel. Son baratos de arreglar.
2. **El bucle de juego en móvil es incómodo.** Hay mucho scroll tras cada acción, ningún aviso de "pensando" y la pantalla de habilidades se sale de la pantalla.
3. **Falta el "juego".** No hay mundo, lugares, NPC, misiones, inventario ni comercio. Hoy solo se puede luchar contra lobos añadidos a mano.
4. **Higiene y producción.** No hay git, el README está desfasado, PostgreSQL no está configurado, no hay CI, no hay límites de uso del modelo y la configuración de producción está sin hacer.

## Cómo se hizo

- **Tres revisiones independientes en paralelo:** backend y seguridad, motor de reglas, y frontend y experiencia de uso.
- **Revisión propia** de la arquitectura frente al README.
- **Pruebas reales:** cada revisor probó lo que afirma con scripts en una base de datos temporal o renderizando 33 páginas a 360 px en un navegador sin interfaz. Los hallazgos más graves se volvieron a reproducir antes de escribir este documento.
- **Sin cambios en el código:** la auditoría no modificó ningún archivo del proyecto.

---

## 1. Motor de reglas (`engine/`)

| Código | Gravedad | Hallazgo | Ejemplo comprobado |
|---|---|---|---|
| M1 | Alta | **El maná máximo no se recalcula al subir de nivel.** Ningún resultado del motor lo devuelve y el servicio no lo actualiza | Mago con MEN 16: 19 de maná en nivel 1; en nivel 2 debería tener 22 y se queda en 19. El descanso solo rellena hasta 19 |
| M2 | Media | **Una acción desconocida se resuelve como un ataque.** `resolve_intent` no comprueba que la acción sea `attack` antes de atacar | `Intent('flee', target_id='lobo_1')` produce dos ataques |
| M3 | Media | **`resolve_intent` no revalida la intención y lanza excepciones que el servicio no captura.** El turno se queda atascado en `received` para siempre | Dificultad `None` → `TypeError`; habilidad inexistente → `ValueError` (no `ActionError`) |
| M4 | Media | **Un enemigo ya caído cuenta como nueva victoria y vuelve a dar PX.** La muerte a 0 de los monstruos vive en `game/models.py`, no en el motor | Enemigo a −3 PV con el valor por defecto de muerte: cada turno da `foe_defeated` y +3 PX |
| M5 | Media-baja | **El maná máximo puede ser negativo** y la regla "solo magos y clérigos" está en el formulario, no en el motor | MEN 9 a nivel 10 → −1 de maná |
| M6 | Baja | **El registro de eventos y la base de datos no coinciden** en PV por debajo de −10 | El evento dice −29; la BD guarda −10 |
| M7 | Baja | **Casos límite de PX:** con un `HeroProgress` incoherente se sube de nivel ganando 0 PX; en nivel 20 el evento informa PX que no se aplican | — |
| M8 | Baja | **Datos "congelados" que se pueden cambiar.** `HeroState.skills` y `ClassDef.skill_bonuses` son diccionarios compartidos; cambiar uno altera los cálculos de todo el proceso | — |
| M9 | Baja | **`validate_intent` acepta o rompe con tipos raros:** acepta `difficulty: 15.0` y una lista como `skill` lanza `TypeError` | — |
| M10 | Diseño | **`Ruleset` solo se respeta a medias.** Hay números fuera de él (CD de estabilizar, dado de PV 1d6, "cada 5 niveles", y el −10 repetido en 7 sitios) | — |
| M11 | Diseño | **El ataque y la CA se calculan en Django (`Hero.to_combatant`), no en el motor.** Cambiar equipo o repartir atributos exigirá moverlo al motor | — |
| M12 | Diseño | **El combate es de un solo enemigo y una acción por bando.** Iniciativa, varios enemigos, huida y hechizos piden antes una tabla de acciones y un estado de encuentro | — |
| M13 | Reglas | **Interpretaciones no documentadas:** el pícaro no suma +2 a distancia; el guerrero con daga usa DES aunque tenga más FUE; el ×2 de FUE a dos manos también duplica penalizaciones; un impacto puede hacer 0 de daño | Guerrero FUE 16 / DES 8 con daga: +1; un mago con los mismos atributos: +4 |
| M14 | Pruebas | **Huecos en las pruebas:** ninguna usa un `Ruleset` distinto; una es tautológica; la prueba de independencia del motor no detecta `urllib`, `socket` ni importaciones dinámicas | — |

**Bien hecho:**

- Funciones puras con dados inyectables y deterministas, y resultados que guardan las tiradas reales.
- El esquema de intenciones es estricto.
- Todas las fórmulas del resumen de reglas coinciden con el código.
- Las marcas `AMBIGUO` del código cuadran con el documento de reglas.

## 2. Servicio de turnos, seguridad y backend

| Código | Gravedad | Hallazgo | Escenario |
|---|---|---|---|
| S1 | Alta | **Uso del modelo sin límites y bloqueante.** No hay límite por usuario, ni un solo turno en curso por partida, ni un tope de llamadas simultáneas a Ollama. El timeout de 60 s es por lectura, no total: una respuesta lenta puede durar indefinidamente. Además, los turnos con revisión obsoleta o con el héroe muerto llaman al modelo antes de rechazarse | Un script enviando turnos ocupa la GPU y todos los procesos del servidor; en producción, el servidor mataría procesos a mitad de turno |
| S2 | Media | **No hay recuperación de turnos interrumpidos.** "La narración se está preparando" se queda así para siempre (no hay botón ni proceso de reintento). Una excepción dentro de la resolución deja el turno en `received` | Ollama cae al narrar → el turno queda pendiente sin salida |
| S3 | Media | **Un turno puede pisar un reparto de habilidades simultáneo:** el héroe se lee sin bloqueo y se guarda entero | Con PostgreSQL: se reparten puntos mientras se resuelve un turno → los puntos vuelven a 4 |
| S4 | Media | **En SQLite, dos turnos simultáneos dan un error 500** ("database is locked") y dejan un turno atascado. El estado no se corrompe | Dos pestañas enviando a la vez |
| S5 | Media | **Si Ollama falla, al jugador se le dice que reformule.** La captura genérica de excepciones convierte timeouts y errores internos en "No he entendido…" | Con Ollama apagado, cada reintento cuesta otros 60 s |
| S6 | Media | **Sin registro de errores con DEBUG desactivado:** un 500 no deja rastro | — |
| S7 | Media | **Inyección en el prompt:** el texto del jugador va entre `"""`, que se puede cerrar desde el propio texto; el nombre del héroe va sin delimitar; la dificultad de las pruebas la elige el modelo ("esto es fácil"); la narración no se contrasta con los hechos | Hoy el impacto es bajo (las pruebas no dan recompensas); dejará de serlo cuando las den |
| S8 | Media | **No está listo para producción.** Email solo por consola (con verificación obligatoria nadie podría registrarse), cookies no seguras, sin HTTPS/HSTS, sin `CSRF_TRUSTED_ORIGINS`, base de datos fija en SQLite, caché local, sin servir estáticos. `check --deploy`: 1 error y 5 avisos | — |
| S9 | Baja | **Errores 500 con entradas manipuladas:** una `revision` negativa o enorme en el formulario de turno | Confirmado: `revision=-1` → 500 |
| S10 | Baja | **Doble envío del formulario de habilidades → error 500** | Confirmado |
| S11 | Baja | **Crear un segundo usuario desde el admin → error 500** (no pide email y el email es único) | — |
| S12 | Baja | **El adaptador de Ollama descarta campos desconocidos antes de validar**, así que el principio de "campos extra prohibidos" del README no se cumple al pie de la letra. No concede nada | — |
| S13 | Baja | **`spawn_foe` numera con "cuántos hay + 1"**: si se borra un enemigo en el admin, el siguiente choca | — |
| S14 | Baja | **Configuración de pruebas por `'test' in sys.argv`:** cambia en silencio el hasher y el Maestro de Juego; sería más seguro un módulo de settings de pruebas | — |

**Bien hecho:**

- Todas las vistas filtran por propietario y una partida ajena da 404.
- El propietario lo fija el servidor.
- Hay idempotencia por petición y se rechazan las revisiones obsoletas.
- Narrar va después de confirmar el resultado y un fallo no revierte efectos.
- Las restricciones de la base de datos protegen PV, maná y nivel.
- Los prompts llevan el mínimo contexto y las trazas de IA no guardan prompts ni secretos.
- CSRF está activo en todos los POST y las plantillas no usan `|safe`.

## 3. Frontend y experiencia de juego

| Código | Gravedad | Hallazgo | Arreglo propuesto |
|---|---|---|---|
| U1 | Alta | **Mucho scroll tras cada acción en móvil.** Tras actuar la página vuelve arriba; el formulario empieza a ~950 px en una partida vacía y a ~3250 px con 10 turnos | Volver al formulario (ancla y foco). Mejor: mini-ficha y compositor fijo abajo, como en el POC |
| U2 | Alta | **Pantalla de habilidades inutilizable en móvil:** la columna para añadir puntos queda fuera de la pantalla; los 24 campos no tienen etiqueta para lectores de pantalla; no hay contador de puntos restantes | Filas apiladas, etiquetas ocultas y un contador en JS |
| U3 | Alta | **Lejos de la dirección visual del POC:** no hay ilustraciones, textura de papel, paneles ornamentados, burbujas de chat, barra de PX ni navegación inferior en móvil | Extraer arte y tokens del POC y construir los componentes |
| U4 | Alta | **Ninguna señal mientras se procesa un turno**, que con Ollama tarda 2–4 s (o hasta 60 s si falla): el botón sigue activo y nada indica que el Maestro de Juego trabaja | JS que desactive el botón y muestre "El Maestro de Juego está narrando…"; después, actualización sin recargar |
| U5 | Alta | **La narración pendiente nunca se resuelve** (ver S2) | Botón "Reintentar narración" |
| U6 | Media | **El anillo de foco dorado apenas se ve sobre el pergamino** (contraste 1,9:1; mínimo 3:1) | Doble anillo azul noche + dorado |
| U7 | Media | **Un texto largo sin espacios rompe la página** (2685 px de ancho) y los saltos de línea de la narración se pierden | `overflow-wrap` y `white-space: pre-line` |
| U8 | Media | **Los resultados muestran claves internas:** "Prueba de advertir_notar" | Mostrar el nombre de la habilidad |
| U9 | Media | **Los errores pierden el texto escrito y los rechazos se muestran dos veces** (mensaje arriba y en el historial) | Conservar el texto; mostrar el error junto al formulario |
| U10 | Media | **Dados y narración poco legibles:** gris pequeño; jugador y narrador se parecen | Componente "tirada" con color de éxito/fallo |
| U11 | Media | **Sin introducción:** una partida nueva solo dice "Aún no has hecho nada…": no hay escena ni sugerencias | Turno de apertura y "acciones rápidas" (como el POC) |
| U12 | Media | **"Moribundo" y "muerto" pasan desapercibidos;** la barra de salud no muestra PV negativos; no hay botón de nueva partida al morir; las tarjetas no avisan de héroes muertos | Banner de estado y llamada a la acción |
| U13 | Media | **El menú móvil no aparece sin JavaScript** | Ocultarlo solo cuando JS ha cargado |
| U14 | Media | **Fallos de modularidad CSS:** `.auth-card` (CSS de autenticación) usado en el formulario de partida; un componente dentro de `pages/`; colores fijos fuera de `variables.css`; carga de CSS de componentes repartida | Mover piezas compartidas a `components/`; solo tokens |
| U15 | Media | **La portada no tiene forma de entrar:** el único botón dice "Próximamente" aunque ya se puede jugar | Registro / entrar / continuar partida |
| U16 | Media | **Formulario de nueva partida:** los desplegables dicen "- Select an option -" en inglés (comprobado); los campos raciales siempre visibles; errores con texto técnico del motor | Etiquetas en español; mostrar campos según la raza |
| U17 | Baja | **Detalles de allauth y pantallas:** botones primarios sin estilo en algunas páginas; "usted" frente a "tú"; sin enlace a la cuenta; sin páginas 404/500 con el diseño del juego; referencias internas "(lobo_1)" visibles; "EXP" y "PX" mezclados; los puntos de atributo no aparecen en ninguna pantalla; el historial muestra solo los 20 últimos turnos sin avisar | — |

**Bien hecho:**

- **Accesibilidad básica:** idioma `es`, enlace de salto, movimiento reducido, estructura semántica, orden de encabezados correcto y errores de formulario asociados.
- **Contraste del texto:** bueno, de 5,4:1 a 12,7:1.
- **CSS y JS:** CSS por capas sin código muerto ni estilos en línea, y JS en módulos pequeños.
- **Login y registro:** todas las páginas de allauth salen con el diseño del sitio.

## 4. Arquitectura, documentación e higiene

| Código | Gravedad | Hallazgo |
|---|---|---|
| H1 | Alta | **El proyecto no está en git.** No hay historial ni forma de volver atrás, y no existe copia fuera de este ordenador. El README pide commits pequeños |
| H2 | Media | **El README estaba desfasado:** decía que no había aplicación Django; la estructura propuesta (`config/`, `apps/`) no es la real; nombres de variables distintos. *Corregido con esta auditoría* |
| H3 | Media | **Stack distinto del propuesto, sin decisión registrada:** Django 6.1 (el README proponía 5.2 LTS, con soporte más largo); Python 3.14 (proponía 3.12/3.13); validación propia en vez de Pydantic; `urllib` en vez de httpx o el cliente de Ollama; `unittest` en vez de pytest; CSS propio en vez de Bootstrap. Son decisiones razonables, pero hay que confirmarlas |
| H4 | Media | **PostgreSQL sin configurar.** Los bloqueos de concurrencia no hacen nada en SQLite, así que esa garantía aún no está verificada (el README la exige) |
| H5 | Media | **Sin CI ni linter** (el README propone Ruff y GitHub Actions) |
| H6 | Media | **Orden de fases alterado:** la fase 4 (IA real) está hecha y la 3 (aventura vertical) sin empezar; la fase 2 (motor mínimo) está a medias, sin inventario, comercio ni movimiento. Se respetó la condición del README de tener el contrato y la autoridad del motor antes de conectar Ollama |
| H7 | Baja | **No hay ADR:** las decisiones viven en la tabla del README y en `docs/reglas_aventuras_epicas.md` |
| H8 | Pendiente legal | **Cumplimiento OGL 1.0a:** falta incluir el texto de la licencia y la Sección 15 completa antes de publicar nada |
