# RFC-001: Arquitectura Local de Tracking y Análisis Táctico para Fútbol 7

* **Estado:** Borrador (Draft)
* **Autor:** Proyecto Personal
* **Fecha:** Diciembre 2026
* **Hardware Objetivo:** Workstation Local (GPU NVIDIA RTX 3070 Ti - 8 GB VRAM)
* **Stack Principal:** Python (Extracción CV / Caja Cerrada) + Rust (Motor Táctico & Visor)

---

## 1. Resumen Ejecutivo (Abstract)

Este documento define la arquitectura técnica y los contratos de datos para un sistema local (*offline-first*) de análisis táctico de partidos de Fútbol 7. El sistema procesa video grabado desde una única cámara fija, extrae las trayectorias de jugadores y balón proyectadas a coordenadas reales de cancha (en metros), y alimenta un motor de simulación y visualización táctica de alto rendimiento escrito en Rust.

El diseño prioriza el **desacoplamiento estricto** entre la etapa de visión por computadora (implementada inicialmente en Python para agilizar la experimentación) y el núcleo de análisis/reproducción (en Rust), permitiendo migrar la inferencia a Rust nativo en el futuro sin alterar el resto del sistema.

---

## 2. Motivación y Objetivos

### 2.1 Problema
Las herramientas comerciales de análisis táctico requieren suscripciones costosas, procesamiento en la nube o hardware especializado multicámara. Por otro lado, las alternativas *open-source* existentes suelen estar acopladas a formatos de proveedores profesionales (SkillCorner, Metrica) o a canchas de Fútbol 11 con tomas televisivas.

### 2.2 Objetivos
1. **100% Local:** Ejecutar todo el *pipeline* de inferencia y visualización en hardware propio (RTX 3070 Ti) sin costos recurrentes de nube.
2. **Desacoplamiento mediante Contrato:** Definir un esquema de datos versionado (`v1`) que aísle el extractor de video del motor táctico.
3. **Calibración Evolutiva:** Soportar desde el día uno distintas alturas y ángulos de cámara (iniciando a ~2 m sobre un arco y escalando a 4–6 m) mediante perfiles de configuración externos.
4. **Rendimiento Nativo:** Garantizar reproducción fluida (*scrubbing* sin latencia) y cálculos espaciales rápidos (Voronoi, *Pitch Control*, velocidades) utilizando Rust.

### 2.3 No-Objetivos (Fuera de alcance en v1)
* Procesamiento en tiempo real (*live streaming*) durante el partido.
* Estimación precisa de altura ($z$) del balón desde cámara monocular.
* Seguimiento con cámaras móviles (*pan/tilt/zoom* dinámico) en la primera iteración.

---

## 3. Arquitectura del Sistema

El sistema se divide en tres componentes independientes conectados por archivos estructurados en disco:

```text
+-------------------+      +------------------------+      +-----------------------+
|   Video Fuente    |      |  Perfiles de Cámara    |      |   Datos Abiertos      |
|   (MP4 / MOV)     |      |  (camera_profile.json) |      | (SkillCorner/Metrica) |
+---------+---------+      +-----------+------------+      +-----------+-----------+
          |                            |                               |
          v                            v                               |
+---------------------------------------------------+                  |
| 1. EXTRACTOR DE TRACKING (Caja Cerrada - Python)  |                  |
|    - Detección (YOLO FP16 en RTX 3070 Ti)         |                  |
|    - Multi-Object Tracking (ByteTrack / OC-SORT)  |                  |
|    - Proyección Homográfica (bottom_center -> m)  |                  |
+-------------------------+-------------------------+                  |
                          |                                            |
                          v                                            |
              +-----------------------+                                |
              | 2. CONTRATO DE DATOS  |                                |
              |   tracking_v1.jsonl   |                                |
              +-----------+-----------+                                |
                          |                                            |
                          +--------------------+-----------------------+
                                               |
                                               v
                      +-------------------------------------------------+
                      | 3. MOTOR TÁCTICO Y VISOR (Núcleo en Rust)       |
                      |    - Ingesta y validación de esquema (serde)    |
                      |    - Suavizado y derivación física (vx, vy)     |
                      |    - Modelos espaciales (Voronoi/Pitch Control) |
                      |    - Renderizado 2D/3D (WASM o App Tauri)       |
                      +-------------------------------------------------+
```

---

## 4. Diseño Detallado de Componentes

### 4.1 Componente 1: Extractor de Tracking (Python)
Actúa como un *worker* CLI invocado por archivo de video y perfil de cámara.
* **Presupuesto de Memoria (8 GB VRAM):**
  * Inferencia ejecutada en precisión media (`FP16`).
  * Resolución de entrada controlada (ej. `1280px` de ancho) para maximizar FPS y mantener el consumo de VRAM bajo margen seguro (< 4 GB).
  * Procesamiento secuencial por lotes (*streaming* de cuadros vía `ffmpeg` / OpenCV) para evitar saturar la RAM del sistema en partidos completos.
* **Ancla de Proyección:** Para mitigar el error de perspectiva en tomas bajas, la posición en cancha de cada jugador se calcula proyectando el **punto medio inferior de su *bounding box*** (`bottom_center`), asumiendo contacto con el plano del suelo ($z = 0$).

### 4.2 Componente 2: Perfiles de Cámara Evolutivos (`camera_profile.json`)
Para permitir cambiar la ubicación de la cámara (ej. pasar del travesaño a 2 m hacia un mástil a 6 m) sin modificar el código fuente, la calibración geométrica se externaliza por sesión.

```json
{
  "profile_id": "arco_7v7_travesano_v1",
  "mount_type": "goal_post_center",
  "estimated_height_m": 2.1,
  "lens_distortion": {
    "k1": 0.0,
    "k2": 0.0,
    "p1": 0.0,
    "p2": 0.0
  },
  "homography_3x3": [
    [1.0, 0.0, 0.0],
    [0.0, 1.0, 0.0],
    [0.0, 0.0, 1.0]
  ],
  "pitch_points_px": [[120, 450], [1160, 450], [340, 210], [940, 210]],
  "pitch_points_m": [[-15.0, -25.0], [15.0, -25.0], [-15.0, 25.0], [15.0, 25.0]],
  "anchor_mode": "bottom_center"
}
```

* **Herramienta de Calibración:** Un script auxiliar extraerá el primer cuadro estable del video, permitirá marcar manualmente 4 a 6 intersecciones conocidas de la cancha y persistirá la matriz $H_{3\times3}$ resultante.

### 4.3 Componente 3: Contrato de Datos (`tracking_v1.jsonl`)
Se adopta **JSON Lines (`.jsonl`)** para el flujo de cuadros (una línea por cuadro, ideal para lectura en *streaming* y depuración humana), precedido por un archivo o cabecera de metadatos del encuentro (`match_meta.json`).

#### Convenciones Espaciales y Temporales
* **Sistema de Coordenadas:** En metros reales. Origen `(0.0, 0.0)` ubicado en el centro exacto del campo. Eje $X$ representa el largo de la cancha ($\pm L/2$) y eje $Y$ el ancho ($\pm W/2$).
* **Tiempo:** Se registran tanto el índice de cuadro (`frame`) como la marca de tiempo (`timestamp_ms`) para garantizar sincronización independiente del *framerate*.

#### Estructura de `match_meta.json`
```json
{
  "schema_version": "1.0",
  "source_video": "f7_fecha04.mp4",
  "camera_profile_id": "arco_7v7_travesano_v1",
  "fps": 25.0,
  "pitch_length_m": 50.0,
  "pitch_width_m": 30.0,
  "origin": "center"
}
```

#### Estructura de cada línea en `tracking_v1.jsonl`
```json
{
  "frame": 120,
  "timestamp_ms": 4800,
  "ball": {
    "x": 14.2,
    "y": -3.1,
    "z": null,
    "confidence": 0.86,
    "occluded": false
  },
  "tracks": [
    {
      "track_id": 7,
      "role": "player",
      "team": "home",
      "x": 16.5,
      "y": -1.8,
      "vx": null,
      "vy": null,
      "confidence": 0.94
    }
  ]
}
```

### 4.4 Componente 4: Motor Táctico y Visor (Rust)
* **Ingesta y Filtrado:** Lectura tipada mediante `serde`. Aplicación de filtros de suavizado (ej. Savitzky-Golay o filtro de Kalman ligero) para eliminar vibraciones de detección y derivar vectores de velocidad ($v_x, v_y$) y aceleración.
* **Manejo de Incertidumbre:** Cuando `ball.occluded == true` o `ball.confidence < umbral`, el motor interpola visualmente o atenúa el indicador para evitar trayectorias erráticas.
* **Cálculos Tácticos:** Generación en tiempo real de diagramas de Voronoi, control de espacio (*Pitch Control*), compactación de líneas y distancias recorridas por jugador.
* **Interfaz:** Compilable a **WebAssembly (WASM)** para correr en navegador o empaquetado como aplicación de escritorio ligera con **Tauri**.

---

## 5. Limitaciones Conocidas y Mitigaciones

| Limitación | Impacto en Cámara Baja (~2 m en arco) | Estrategia de Mitigación |
| :--- | :--- | :--- |
| **Compresión de profundidad** | Pequeños errores en píxeles cerca del arco opuesto generan desviaciones de 1–2 m reales. | Aceptar tolerancia táctica en v1; priorizar elevar cámara a 4–6 m en v2. |
| **Oclusiones frontales** | Jugadores cercanos tapan a los del fondo, provocando pérdida temporal de `track_id`. | Usar *trackers* con predicción de movimiento (ByteTrack/OC-SORT) y reasociación por color de camiseta. |
| **Detección de balón** | El balón pequeño se confunde con el fondo o sufre *motion blur*. | Registrar campo `confidence` explícito y permitir interpolación controlada en el visor Rust. |
| **Distorsión gran angular** | Curvatura de líneas laterales en lentes abiertos. | Reservar coeficientes `lens_distortion` en `camera_profile.json` para calibración futura. |

---

## 6. Hoja de Ruta (Roadmap)

* **Fase 1 — Núcleo y Visor en Rust:** Implementar el parser de `tracking_v1.jsonl` y el tablero 2D interactivo en Rust, validándolo inicialmente con *datasets* abiertos (SkillCorner / Metrica adaptados al esquema).
* **Fase 2 — Caja Cerrada en Python:** Construir el calibrador manual de homografía y el script de inferencia (YOLO + ByteTrack) optimizado para la RTX 3070 Ti con cámara fija a ~2 m sobre el arco.
* **Fase 3 — Evolución de Cámara y Refinamiento:** Elevar la cámara (4–6 m), generar el nuevo perfil de calibración y ajustar clasificación de equipos por color de camiseta.
* **Fase 4 — Unificación Nativa en Rust:** Exportar los modelos entrenados/ajustados a formato `.onnx` y reemplazar el *worker* de Python por inferencia nativa en Rust usando el *crate* `ort` con aceleración CUDA.