"""Detecta personas en un video y guarda los recuadros en píxeles.

Uso: uv run python detect.py VIDEO CARPETA_PARTIDO [--tile 640]

Escribe en la carpeta del partido:
  detections_v1.jsonl    un cuadro por línea, sin filtrar por cancha ni equipo
  detections_preview.mp4 el video con los recuadros dibujados

Cada cuadro se procesa en partes solapadas y además completo y reducido, para
no perder a quien sea más grande que una parte.
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

import av
import cv2
import numpy as np

PERSON = 1  # id de "person" en las clases COCO de RF-DETR
EDGE_PX = 2


def starts(length, tile, step):
    if length <= tile:
        return [0]
    return sorted({min(s, length - tile) for s in range(0, length - tile + step, step)})


def make_tiles(width, height, tile, overlap):
    step = int(tile * (1 - overlap))
    return [
        (x, y, min(x + tile, width), min(y + tile, height))
        for y in starts(height, tile, step)
        for x in starts(width, tile, step)
    ]


def cut_by_tile(boxes, tile, width, height):
    """Recuadros cortados por un borde interno: otra parte o el cuadro completo los ve enteros."""
    x1, y1, x2, y2 = tile
    return (
        ((boxes[:, 0] <= x1 + EDGE_PX) & (x1 > 0))
        | ((boxes[:, 1] <= y1 + EDGE_PX) & (y1 > 0))
        | ((boxes[:, 2] >= x2 - EDGE_PX) & (x2 < width))
        | ((boxes[:, 3] >= y2 - EDGE_PX) & (y2 < height))
    )


def merge(boxes, scores, iou):
    """Une las detecciones repetidas entre partes."""
    if len(boxes) == 0:
        return boxes, scores
    xywh = np.column_stack([boxes[:, :2], boxes[:, 2:] - boxes[:, :2]])
    keep = np.array(cv2.dnn.NMSBoxes(xywh.tolist(), scores.tolist(), 0.0, iou)).flatten().astype(int)
    return boxes[keep], scores[keep]


def detect_frame(model, rgb, tiles, batch, threshold, iou):
    height, width = rgb.shape[:2]
    regions = [(0, 0, width, height)] + [t for t in tiles if t != (0, 0, width, height)]
    all_boxes, all_scores = [np.empty((0, 4))], [np.empty(0)]
    for i in range(0, len(regions), batch):
        chunk = regions[i : i + batch]
        images = [rgb[y1:y2, x1:x2].copy() for x1, y1, x2, y2 in chunk]
        results = model.predict(images, threshold=threshold)
        if not isinstance(results, list):
            results = [results]
        for region, det in zip(chunk, results, strict=True):
            person = det.class_id == PERSON
            boxes = det.xyxy[person] + np.array([region[0], region[1]] * 2)
            ok = ~cut_by_tile(boxes, region, width, height)
            all_boxes.append(boxes[ok])
            all_scores.append(det.confidence[person][ok])
    return merge(np.concatenate(all_boxes), np.concatenate(all_scores), iou)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("video", type=Path)
    p.add_argument("out", type=Path, help="carpeta del partido")
    p.add_argument("--tile", type=int, default=640, help="lado de cada parte en px; 0 = solo cuadro completo")
    p.add_argument("--overlap", type=float, default=0.25)
    p.add_argument("--threshold", type=float, default=0.2, help="confianza mínima que se guarda")
    p.add_argument("--draw-threshold", type=float, default=0.5, help="confianza mínima que se dibuja")
    p.add_argument("--iou", type=float, default=0.6)
    p.add_argument("--batch", type=int, default=8)
    args = p.parse_args()
    if not args.video.is_file():
        sys.exit(f"No existe el video: {args.video}")

    from rfdetr import RFDETRMedium

    model = RFDETRMedium()
    args.out.mkdir(parents=True, exist_ok=True)
    final = args.out / "detections_v1.jsonl"
    partial = args.out / "detections_v1.jsonl.partial"

    start, count, total = time.perf_counter(), 0, 0
    with (
        av.open(str(args.video)) as src,
        av.open(str(args.out / "detections_preview.mp4"), "w") as dst,
        partial.open("w", encoding="utf-8", newline="\n") as jsonl,
    ):
        vin = src.streams.video[0]
        vin.thread_type = "AUTO"
        expected = vin.frames
        vout = None
        for n, frame in enumerate(src.decode(vin)):
            rgb = frame.to_ndarray(format="rgb24")
            height, width = rgb.shape[:2]
            if vout is None:
                tiles = make_tiles(width, height, args.tile, args.overlap) if args.tile else []
                vout = dst.add_stream("libx264", rate=vin.average_rate)
                vout.width, vout.height, vout.pix_fmt = width // 2 * 2, height // 2 * 2, "yuv420p"
                vout.options = {"crf": "20"}
                print(f"{width}x{height}, {len(tiles)} partes + cuadro completo", flush=True)

            boxes, scores = detect_frame(model, rgb, tiles, args.batch, args.threshold, args.iou)
            line = {
                "frame": n,
                "timestamp_ms": round(frame.time * 1000),
                "detections": [
                    {"bbox_px": [round(float(v), 1) for v in b], "confidence": round(float(s), 3)}
                    for b, s in zip(boxes, scores, strict=True)
                ],
            }
            jsonl.write(json.dumps(line) + "\n")

            canvas = rgb.copy()
            for b, s in zip(boxes, scores, strict=True):
                if s >= args.draw_threshold:
                    x1, y1, x2, y2 = (int(round(v)) for v in b)
                    cv2.rectangle(canvas, (x1, y1), (x2, y2), (255, 230, 0), max(1, width // 1200))
            canvas = np.ascontiguousarray(canvas[: vout.height, : vout.width])
            for packet in vout.encode(av.VideoFrame.from_ndarray(canvas, format="rgb24")):
                dst.mux(packet)

            count, total = n + 1, total + len(boxes)
            if count % 100 == 0:
                fps = count / (time.perf_counter() - start)
                print(f"{count}/{expected or '?'} cuadros, {fps:.1f} por segundo", flush=True)
        if vout is None:
            sys.exit("El video no tiene cuadros")
        for packet in vout.encode():
            dst.mux(packet)

    os.replace(partial, final)
    print(f"Listo: {count} cuadros, {total} detecciones en {time.perf_counter() - start:.0f} s -> {final}")


if __name__ == "__main__":
    main()
