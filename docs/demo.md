# La demo: `manage.py seed_demo`

Monta en cualquier base de datos (SQLite o PostgreSQL) un mundo completo, cuentas de prueba y partidas
ya empezadas, para probar el juego, el Taller del autor y el Maestro de Juego (también con Ollama) sin
crear nada a mano. **No es el trasfondo del autor**: todo es contenido de demostración.

## Ponerla en marcha

```bash
python manage.py migrate                 # la demo necesita las tablas y el catálogo del manual
python manage.py seed_demo               # crea o actualiza la demo; da las contraseñas al crear las cuentas
python manage.py runserver               # y entra con una de las cuentas
```

| Opción | Qué hace |
|---|---|
| `--yes` | Obligatoria con `DEBUG=False` (en un servidor): confirma que quieres la demo en esa base. |
| `--password CLAVE` | Contraseña para las tres cuentas. Sin ella, se inventa una al crearlas y se muestra **una sola vez**. |
| `--with-ai` | Los turnos de texto los interpreta y narra el Maestro de Juego configurado (`GAME_MASTER`, Ollama). Sin ella, el falso. |
| `--reset` | Borra todas las partidas de las cuentas de la demo y las vuelve a crear. |
| `--redraw` | Vuelve a dibujar los mapas y las ilustraciones. |
| `--no-campaigns` | Solo el mundo y las cuentas. |
| `--remove` | Borra todo lo de la demo y nada más. Si algo de fuera la usa (una partida de otro jugador en un lugar de la demo, un objeto de la demo en otra tienda), no borra nada y dice qué es. |

Se puede ejecutar las veces que haga falta: actualiza lo que ya existe y no duplica nada. Las partidas
que ya existen (por título) no se tocan, salvo con `--reset`.

## Qué crea

- **Mundo** (`game/demo/content.py`): la región «Eldoria (demo)» con cuatro reinos y 30 lugares de
  todos los tipos (ciudades, zonas salvajes, edificios y estancias), con sus zonas en los mapas, sus
  minutos de entrada y 12 caminos (2 son puertas entre estancias del castillo).
  - Norte: Roca Alta (taberna, forja y castillo con patio de armas, sala del trono y mazmorra), Paso de
    montaña y Minas abandonadas.
  - Oeste: Bosque Hondo (con una torre en ruinas y su sótano) y un campamento de leñadores.
  - Este: Puerto Salobre (muelles, taberna y faro) y los acantilados.
  - Sur: Puente Viejo (posada con habitación, mercado y templo), una aldea y unos viñedos.
- **Imágenes** (`game/demo/maps.py`, con Pillow): 9 mapas (península, un mapa por reino, tres planos de
  ciudad y el plano del castillo) y 11 ilustraciones. Sin textos: los nombres los pone el juego. Los
  iconos de los objetos son los del prototipo (`static/imgs/items`).
- **25 objetos** de todos los tipos, **9 tiendas** (que compran o no, con y sin existencias, dos en el
  mismo lugar) y **4 escenarios** («Demo · …»). Precios y valores **de demostración**.
- **Cuentas** (se entra con el correo, ya verificado):

  | Cuenta | Correo | Para |
  |---|---|---|
  | `demo_jugador` | `demo_jugador@eldoria.example.com` | jugar en español |
  | `demo_player` | `demo_player@eldoria.example.com` | jugar en inglés |
  | `demo_autor` | `demo_autor@eldoria.example.com` | el Taller del autor (`/taller/`): grupo «Autores (demo)» con todo el contenido y la parte «Juego» en lectura |

- **Partidas**, creadas como en la web (`NewCampaignForm`) y jugadas con los mismos servicios
  (`submit_turn`, `submit_action`):

  | Partida | Situación |
  |---|---|
  | Demo · Recién llegado | Guerrera en la Posada del Puente, con dos turnos de texto. |
  | Demo · Lobos en el camino | Exploradora en el Bosque Hondo con dos lobos; a 2 PX de subir de nivel. |
  | Demo · De compras | Pícaro en el mercado con 150 mo y joyas; ya ha comprado y vendido. |
  | Demo · Herido en la mina | Clérigo con un tercio de su salud. |
  | Demo · Al borde de la muerte | Mago con −3 PV en el sótano de la torre: solo puede estabilizarse. |
  | Demo · First steps | (inglés) Explorador en los muelles, con dos turnos de texto. |
  | Demo · Into the castle | (inglés) Guerrera que ya ha ido del patio de armas a la sala del trono. |

## Para otra IA o persona que la mantenga

- **Solo datos en `content.py`**: para añadir un lugar, un objeto o una partida, se añade ahí y se vuelve
  a ejecutar el comando. Las claves empiezan por `demo_` (así `--remove` sabe qué es suyo); los títulos de
  las imágenes acaban en «(demo)». Las descripciones no llevan marca: las lee el narrador.
- **Mapas y zonas coinciden** porque salen de los mismos datos: `MARKERS` (dónde está cada lugar en la
  península), `KINGDOM_VIEWS` (qué parte enseña el mapa de cada reino) y `ZONES` (edificios y estancias
  en los planos). Si mueves algo, usa `--redraw`.
- **Validación**: todo pasa por `full_clean`, como en el taller; un dato que el taller no aceptaría para
  el comando con un error claro. Las partidas se comprueban con `state_error` (lo que el motor acepta).
- **Límites**: las partidas cuentan para `GAME_CAMPAIGNS_PER_DAY` y los turnos para los límites de
  acciones por minuto. Con los valores por defecto cabe de sobra; con `--reset` las partidas borradas
  dejan de contar.
- **Pruebas**: `game/test_demo.py` (con mapas pequeños y `MEDIA_ROOT` temporal).
