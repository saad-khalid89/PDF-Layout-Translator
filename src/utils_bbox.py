from __future__ import annotations

from typing import Iterable


def normalize_bbox(bbox: Iterable[float]) -> list[float]:
    x0, y0, x1, y1 = [float(v) for v in bbox]
    return [min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)]


def width(bbox: list[float]) -> float:
    return max(0.0, bbox[2] - bbox[0])


def height(bbox: list[float]) -> float:
    return max(0.0, bbox[3] - bbox[1])


def area(bbox: list[float]) -> float:
    return width(bbox) * height(bbox)


def intersection(a: list[float], b: list[float]) -> list[float] | None:
    x0 = max(a[0], b[0])
    y0 = max(a[1], b[1])
    x1 = min(a[2], b[2])
    y1 = min(a[3], b[3])
    if x1 <= x0 or y1 <= y0:
        return None
    return [x0, y0, x1, y1]


def rectangles_intersect(a: list[float], b: list[float]) -> bool:
    return intersection(a, b) is not None


def intersection_area(a: list[float], b: list[float]) -> float:
    inter = intersection(a, b)
    return area(inter) if inter else 0.0


def bbox_overlap_ratio(container: list[float], candidate: list[float]) -> float:
    inter_area = intersection_area(container, candidate)
    candidate_area = area(candidate)
    if candidate_area == 0:
        return 0.0
    return inter_area / candidate_area


def union_bbox(bboxes: Iterable[list[float]]) -> list[float]:
    bboxes = list(bboxes)
    return [
        min(b[0] for b in bboxes),
        min(b[1] for b in bboxes),
        max(b[2] for b in bboxes),
        max(b[3] for b in bboxes),
    ]


def near_top(page_height: float, bbox: list[float], band_ratio: float = 0.07) -> bool:
    return bbox[1] <= page_height * band_ratio


def near_bottom(page_height: float, bbox: list[float], band_ratio: float = 0.07) -> bool:
    return bbox[3] >= page_height * (1.0 - band_ratio)
