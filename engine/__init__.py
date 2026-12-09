"""Motor de reglas: dominio Python puro, independiente de Django, HTTP e IA.

Las funciones reciben estado inmutable y una fuente de dados inyectada, y
devuelven resultados explícitos. Quien las llama (el servicio de partida)
decide qué cambios aplicar y persistir.
"""
