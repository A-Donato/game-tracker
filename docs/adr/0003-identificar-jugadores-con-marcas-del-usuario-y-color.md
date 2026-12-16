# Identificar jugadores con marcas del usuario y color de ropa

**Estado:** propuesto. Se confirma o se descarta después de analizar el video de un partido real. Lo hecho hasta ahora con `fase0/detect.py` fue una prueba.

Un track no equivale a un jugador: se corta en los cruces, las oclusiones y las salidas de cuadro, y los compañeros visten igual. Para saber quién es quién, el usuario señala a cada jugador al inicio del video, el nombre se mantiene mientras dura el track y, cuando se corta, el sistema propone la continuación por cercanía, velocidad y color. Si hay dudas, pregunta en lugar de adivinar: un hueco es preferible a dos nombres cambiados sin aviso.

Las marcas del usuario son correcciones: se guardan en un archivo aparte y nunca modifican el tracking ([ADR-0001](0001-el-tracking-guarda-solo-lo-observado.md)).

Para reconocer a un jugador cuando reaparece, se propone que use una prenda de color visible, como medias, gorra o pechera. El color se lee dentro de los recuadros ya detectados, sin reentrenar el detector, y alcanza con verlo bien algunas veces por track.

## Plan

1. Grabar y procesar un partido real, y revisar las detecciones.
2. Armar un script de tracking que lea `detections_v1.jsonl`, dibuje los `track_id` sobre el video y cuente los cortes.
3. Probar brazalete, medias, gorra y pechera a 10, 25, 40 y 58 m con la cámara real, para saber a qué distancia se distingue cada color.
4. Con esos resultados, decidir si la identidad completa entra en v1 o si alcanza con el equipo y el arquero, que es lo que necesita el bloque.
5. Reentrenar RF-DETR con cuadros propios, o cambiar de modelo, solo si los fallos medidos vienen de la detección.

## Considered Options

- **Marcar solo al inicio:** menos trabajo para el usuario, pero la identidad se pierde en el primer corte que el sistema no pueda resolver.
- **Brazaletes de colores:** baratos y cómodos, pero a 58 m ocuparían unos 2 px, y el cuerpo los tapa seguido. Se incluyen en la prueba para confirmarlo.
- **Un modelo más potente:** puede mejorar la detección y los cruces, pero no recupera detalles que la cámara no grabó.
- **Detectar goles automáticamente:** la pelota mediría unos 5 px a 58 m, y con una sola cámara no siempre se ve si cruzó la línea. Como son pocos por partido, se marcan a mano.

## Consequences

- El costo para el usuario depende de cuántas veces se corten los tracks. Con cientos de cortes por partido, el etiquetado no sería práctico.
- Si se vuelve a generar el tracking, las marcas no se pueden aplicar a ciegas, porque los `track_id` pueden cambiar.
- El RFC 001 no cambia por ahora: las métricas por jugador siguen fuera de v1.
