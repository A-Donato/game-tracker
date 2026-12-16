# RFC-001: Arquitectura Local de Tracking y Análisis Táctico para Fútbol 7

* **Estado:** Borrador (Draft), revisado
* **Autor:** Proyecto Personal
* **Fecha:** Diciembre 2026
* **Hardware Objetivo:** Workstation Local (GPU NVIDIA RTX 3070 Ti - 8 GB VRAM)
* **Stack Principal:** Python (extractor) + Rust (motor táctico y visor)

Los términos del dominio están definidos en [`GLOSSARY.md`](../GLOSSARY.md).

---

## 1. Resumen Ejecutivo

Sistema local (*offline-first*) para entender cómo ocupa el espacio un equipo de Fútbol 7 y qué tan compacto está. Procesa video de una única cámara en altura, obtiene las posiciones de los jugadores en metros sobre la cancha y las muestra en un visor 2D sincronizado con el video.

El extractor (Python) y el motor con su visor (Rust) están desacoplados por un contrato de datos versionado. El mayor riesgo es que el video no dé posiciones útiles, por lo que se prueba primero, antes de construir el resto.

---

## 2. Motivación y Objetivos

### 2.1 Problema
Las herramientas comerciales de análisis táctico requieren suscripciones costosas, procesamiento en la nube o hardware multicámara. Las alternativas *open-source* suelen estar acopladas a formatos de proveedores profesionales o a Fútbol 11 con tomas televisivas.

### 2.2 Objetivos
1. **Una pregunta principal:** ¿cómo ocupa el espacio el equipo propio y qué tan compacto está? El único usuario es el autor.
2. **100% local:** todo corre en hardware propio, sin costos recurrentes.
3. **Desacoplamiento mediante contrato:** un esquema versionado aísla el extractor del motor.
4. **Datos honestos:** el sistema distingue lo observado, lo estimado y lo que no sabe.

Aprender visión por computadora y Rust es un objetivo secundario que no define el alcance.

### 2.3 Fuera de alcance en v1
* Procesamiento en tiempo real.
* Métricas por jugador, como la distancia recorrida. Un track no equivale a un jugador.
* *Pitch Control*, porque depende de velocidades confiables.
* Detección obligatoria del balón y estimación de su altura.
* Cámaras que se desplazan o siguen la jugada. Compensar la oscilación de una cámara montada en altura sí está dentro del alcance.
* Visor 3D y compilación a WASM.
* Más de una cancha. El formato admite otras medidas, pero no se prueban.

---

## 3. Arquitectura del Sistema

```text
+----------------+   +----------------+   +---------------------+
| Video          |   | Lente          |   | Calibración         |
| (MP4)          |   | (lens.json)    |   | (calibration.json)  |
+-------+--------+   +-------+--------+   +----------+----------+
        |                    |                       |
        +--------------------+-----------------------+
                             v
        +-------------------------------------------+
        | 1. EXTRACTOR (Python)                     |
        |    - Detección en 4K por partes           |
        |      -> detections_v1.jsonl (píxeles)     |
        |    - Compensación de movimiento de cámara |
        |    - Tracking (ByteTrack / OC-SORT)       |
        |    - Agrupación por color de camiseta     |
        |    - Corrección de lente y proyección     |
        +--------------------+----------------------+
                             v
        +-------------------------------------------+
        | 2. CONTRATO: solo lo observado            |
        |    match_meta.json + tracking_v1.jsonl    |
        +--------------------+----------------------+
                             v
        +-------------------------------------------+      +--------------------+
        | 3. MOTOR Y VISOR (Rust + Tauri)           |<---->| annotations.json   |
        |    - Suavizado y huecos cortos            |      | (correcciones y    |
        |    - Bloque y Voronoi                     |      |  posesión)         |
        |    - Tablero 2D junto al video            |      +--------------------+
        +-------------------------------------------+
```

### Cómo se usa en la PC
Un único programa de Windows (`.exe`) ejecuta el extractor como un proceso aparte y lee sus archivos. El extractor es un comando que funciona por sí solo, por lo que también se puede usar desde la terminal o desde una skill de Claude Code ([ADR-0002](adr/0002-un-programa-de-escritorio-que-ejecuta-el-extractor-como-comando.md)).

Cada partido es una carpeta fuera del repo, con el video, la calibración, las detecciones, el tracking y las anotaciones. La lente se guarda aparte, porque se comparte entre partidos.

---

## 4. Diseño Detallado

### 4.1 Grabación
La cámara definitiva va montada en altura, con un soporte propio que está en desarrollo. Grabar a 2 m es solo una prueba de concepto del procesamiento.

* Celular (Galaxy S24 FE o S25 FE) en horizontal, con el ultra gran angular (0.5x), en 4K a 30 fps. Falta confirmar en el equipo que ese lente grabe en 4K.
* Estabilización de video apagada: mueve la imagen y rompe la calibración.
* Enfoque, exposición y zoom fijos, si la app lo permite.
* Primera grabación (prueba de concepto): 10 minutos continuos de partido, desde un córner, a unos 2 m de altura y apuntando al córner opuesto.
* En altura, el soporte tiene que ser lo más rígido posible. A 8 m, una inclinación de 0,5° corre unos 2 m la posición de un jugador a 42 m.
* Si el soporte lleva otra cámara, se mide su propia lente.
* Los equipos usan colores bien distintos, con pecheras si hace falta.

### 4.2 Extractor (Python)
Programa de línea de comandos que recibe un video, una lente y una calibración. Trabaja en dos pasos: la detección, que es lo costoso, y todo lo demás, que se puede repetir sin volver a usar la GPU.

* **Detecciones en píxeles:** el primer paso guarda cada recuadro en `detections_v1.jsonl`, en píxeles de la imagen original y sin filtrar. Corregir la calibración, el tracking o un filtro no obliga a detectar de nuevo.
* **Resolución:** procesa el 4K completo dividido en partes. A 58 m un jugador mide unos 40 px en 4K, pero solo unos 14 px a 1280 px de ancho.
* **Cuadros:** procesa todos. Analizar menos cuadros por segundo es una optimización que solo se adopta si, comparada con el resultado completo, no lo empeora.
* **Movimiento de cámara:** estima cuánto se movió la imagen respecto del cuadro de calibración, usando las líneas y el fondo, y lo compensa antes de proyectar. Si no puede estimarlo, no escribe posiciones para ese cuadro.
* **Memoria:** inferencia en `FP16` y lectura del video en *streaming*, para no superar los 8 GB de VRAM. La velocidad no es prioritaria.
* **Ancla de proyección:** el punto medio inferior del *bounding box*, suponiendo contacto con el suelo. Si otro jugador tapa los pies, el recuadro termina más arriba y la posición se corre hacia el fondo, por lo que hay que identificar esos casos.
* **Personas que no juegan:** suplentes y público se descartan por su posición fuera de la cancha, con un margen acorde al error. El árbitro se separa por color.
* **Equipos:** agrupa los tracks por color de camiseta, sin decidir cuál es el equipo propio. Eso lo indica el usuario en el visor.

### 4.3 Lente y calibración
Son dos archivos porque cambian en momentos distintos.

**Lente (`lens.json`)**: se mide una sola vez por cámara y modo de video, con un tablero de ajedrez impreso. Es necesaria desde v1, porque un ultra gran angular curva las líneas.

```json
{
  "lens_id": "s24fe_ultrawide_4k30",
  "image_size_px": [3840, 2160],
  "camera_matrix": [
    [1395.0, 0.0, 1920.0],
    [0.0, 1395.0, 1080.0],
    [0.0, 0.0, 1.0]
  ],
  "distortion": { "k1": 0.0, "k2": 0.0, "p1": 0.0, "p2": 0.0 }
}
```

**Calibración (`calibration.json`)**: se hace en cada grabación, marcando a mano al menos 4 puntos conocidos de la cancha que estén en cuadro, sin 3 de ellos alineados. Otros puntos se reservan para medir el error y no se usan para calibrar.

```json
{
  "calibration_id": "f7_fecha04_corner",
  "lens_id": "s24fe_ultrawide_4k30",
  "camera_position_m": [-25.5, -15.5, 2.0],
  "pitch_points_px": [[3100, 1150], [1150, 1120], [2500, 1085], [1900, 1080]],
  "pitch_points_m": [[0.0, -15.0], [0.0, 15.0], [25.0, -15.0], [25.0, 15.0]],
  "homography_3x3": [
    [1.0, 0.0, 0.0],
    [0.0, 1.0, 0.0],
    [0.0, 0.0, 1.0]
  ]
}
```

Los valores numéricos de los ejemplos son ilustrativos.

### 4.4 Contrato de datos
`detections_v1.jsonl` es un archivo intermedio del extractor: el motor no lo lee. Cada línea es un cuadro, con los recuadros como `[x1, y1, x2, y2]`:

```json
{
  "frame": 120,
  "timestamp_ms": 4000,
  "detections": [
    { "bbox_px": [2310.5, 1102.0, 2342.0, 1178.5], "confidence": 0.94 }
  ]
}
```

El contrato con el motor son `match_meta.json` y `tracking_v1.jsonl`. Contiene solo lo observado y no se modifica después de generado ([ADR-0001](adr/0001-el-tracking-guarda-solo-lo-observado.md)).

* **Coordenadas:** metros, con origen en el centro de la cancha. X es el largo ($\pm L/2$) e Y el ancho ($\pm W/2$), sin importar dónde esté la cámara.
* **Tiempo:** `timestamp_ms` es el tiempo real del cuadro en el video. No se calcula a partir de los fps, porque un celular puede grabar con fps variables.
* **Balón:** opcional. `ball` es `null` si no se detectó.
* **Origen:** `detection_run_id` y `calibration_id` dicen de qué detecciones y de qué calibración salió el tracking. Cada nuevo procesamiento genera otro `run_id`.
* **Zona confiable:** `reliable_distance_m` es la distancia a la cámara hasta la que se confía en las posiciones (ver 4.6).

`match_meta.json`:

```json
{
  "schema_version": "1.0",
  "run_id": "f7_fecha04_run01",
  "source_video": "f7_fecha04.mp4",
  "detection_run_id": "f7_fecha04_det01",
  "calibration_id": "f7_fecha04_corner",
  "reliable_distance_m": 40.0,
  "nominal_fps": 30.0,
  "pitch_length_m": 50.0,
  "pitch_width_m": 30.0
}
```

Cada línea de `tracking_v1.jsonl` es un cuadro:

```json
{
  "frame": 120,
  "timestamp_ms": 4000,
  "ball": null,
  "tracks": [
    { "track_id": 7, "shirt_group": "a", "x": 16.5, "y": -1.8, "confidence": 0.94 }
  ]
}
```

### 4.5 Anotaciones del usuario (`annotations.json`)
Las escribe el visor, atadas al `run_id` del tracking que corrigen. Guardan:

* qué color es el equipo propio y cuál el rival
* quiénes son los arqueros y las correcciones de equipo por track
* la posesión: propia, rival o en disputa
* hacia qué arco ataca el equipo propio en cada tiempo

### 4.6 Motor y visor (Rust + Tauri)
* **Visor:** aplicación de escritorio con el tablero 2D y el video original sincronizados. Puede mostrar al equipo propio siempre atacando hacia la derecha.
* **Procesamiento:** desde la ventana se elige el video, se inicia el extractor y se ve su avance.
* **Huecos:** completa los de hasta 1 segundo y los marca como estimados.
* **Bloque:** largo y ancho en metros del rectángulo que contiene a los 6 jugadores de campo. Si falta alguno, el instante queda "sin dato".
* **Zona confiable:** hasta la distancia en que el error de profundidad estimado llega a unos 2 m. Depende de la altura y de la lente: a 2 m de altura son unos 40 m, y a 8 m debería abarcar toda la cancha. Los jugadores más lejanos se muestran atenuados. Si uno de ellos define el borde del bloque, ese bloque es poco confiable.
* **Promedios:** excluyen los instantes sin dato y los bloques poco confiables. El visor muestra qué porcentaje del partido tiene datos, y permite separar los promedios por posesión.
* **Voronoi:** muestra qué espacio ocupa cada jugador.

---

## 5. Limitaciones Conocidas

Error de profundidad estimado para una cámara quieta, en 4K, con unos 108° de apertura horizontal y 3 px de vibración en el *bounding box*. Son estimaciones geométricas que la Fase 0 debe contrastar.

| Distancia | Error a 2 m de altura | Error a 8 m de altura | Cancha (50 × 30 m) dentro de esa distancia |
| :--- | :--- | :--- | :--- |
| 30 m | ~1 m | ~0,3 m | ~47% |
| 42 m | ~2 m | ~0,5 m | ~76% |
| 58 m | ~3,6 m | ~0,9 m | 100% |

| Limitación | Impacto | Mitigación |
| :--- | :--- | :--- |
| **Compresión de profundidad** | El error crece con el cuadrado de la distancia. | Subir la cámara lo reduce en proporción a la altura. Zona confiable calculada para cada grabación. |
| **Movimiento de la cámara** | En altura, el viento puede inclinarla y la calibración deja de valer. | Soporte rígido y compensación por cuadro. Medirlo en la Fase 0. |
| **Oclusiones** | A 2 m los jugadores cercanos tapan a los del fondo y los tracks se cortan. | Completar huecos cortos, marcar el resto "sin dato" y subir la cámara. |
| **Bloque incompleto** | Necesita a los 6 jugadores de campo a la vez. Con 80% de detección por jugador y fallos independientes, ocurriría en solo el 26% de los cuadros. | Medirlo en la Fase 0. |
| **Balón** | Es pequeño y sale movido. | Opcional en v1. La posesión se marca a mano. |

---

## 6. Hoja de Ruta

### Fase 0: Prueba de viabilidad (Python, código descartable)
**Etapa A: prueba de concepto a 2 m.** Grabar el video de la sección 4.1, calibrarlo y detectar jugadores. Sirve para comprobar que el procesamiento funciona de punta a punta. Se miden los mismos números que en la etapa B, pero un mal resultado a esta altura no descarta el proyecto.

**Etapa B: cámara en altura.** Se repite con el soporte definitivo, o con otro que alcance una altura similar, y se mide también cuánto se mueve la cámara. Para avanzar a la Fase 1, dentro de la zona confiable tiene que cumplir:

* error de hasta 2 m en marcas conocidas que no se usaron para calibrar
* al menos 80% de los jugadores visibles detectados, contados a mano en 20 cuadros

También se mide en qué porcentaje del tiempo se puede calcular el bloque del equipo propio. No condiciona el avance.

Si no cumple, se revisan la altura, el soporte o la detección antes de empezar la Fase 1.

### Fase 1: Extractor (Python)
Herramientas de lente y calibración, detección en 4K por partes, compensación de movimiento, tracking, agrupación por color y escritura del contrato.

### Fase 2: Motor y visor (Rust + Tauri)
Lectura del contrato, tablero 2D con video, bloque, Voronoi, posesión y correcciones.

---

## 7. Delirios a Futuro

Ideas sin compromiso, fecha ni fase asignada. No condicionan el diseño de v1.

* **Electrónica propia para seguir a los jugadores:** Un dispositivo que lleve puesto cada jugador (ej. GPS o UWB con balizas alrededor de la cancha, más un acelerómetro). Daría lo que la cámara no puede garantizar: la identidad de cada jugador durante todo el partido, sin cortes por oclusión y, con ella, métricas individuales como la distancia recorrida. Sería una fuente de datos alternativa o complementaria al video. Queda por averiguar la precisión real, el costo, la autonomía y si es cómodo y seguro jugar con eso puesto.
* **Visión en Rust:** Exportar los modelos a `.onnx` y reemplazar el extractor de Python por inferencia nativa con el *crate* `ort` y CUDA. El contrato de datos lo permite sin tocar el resto.
