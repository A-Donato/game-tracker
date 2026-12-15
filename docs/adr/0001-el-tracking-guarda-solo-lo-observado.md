# El tracking guarda solo lo observado

El archivo de tracking contiene únicamente lo que el extractor observó en el video, y nunca se modifica después de generado. Las velocidades, el suavizado y los huecos completados los calcula el motor en Rust; las correcciones del usuario y la posesión se guardan en un archivo aparte. Así se puede cambiar un cálculo sin volver a procesar el video, y siempre se distingue un dato observado de uno estimado o corregido a mano.

## Considered Options

- **Un solo archivo con todo:** más simple de leer, pero volver a procesar el video pisaría las correcciones, y se perdería el origen de cada dato.
- **Velocidades calculadas por el extractor:** evita un paso en Rust, pero obliga a reprocesar el video cada vez que se ajusta el suavizado.

## Consequences

- Si se vuelve a procesar un video, los `track_id` pueden cambiar. Las correcciones quedan atadas a una ejecución concreta del extractor y no se pueden aplicar a ciegas a otra.
