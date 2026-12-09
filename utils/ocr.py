"""
utils/ocr.py
Optional OCR for scanned (image-only) PDF pages, using RapidOCR on ONNX Runtime.

RapidOCR is an optional extra (requirements-ocr.txt, about 205 MB installed). When it is not
installed, ocr_available() returns False and callers must report the scan to the user instead.
OCR text is lower-trust than a real text layer: it can miss or misread lines, so results carry
a mean confidence and the caller labels the text as OCR.
"""

from __future__ import annotations

import threading
from typing import Any, Dict, List, Optional

RENDER_DPI = 200
_engine = None
_lock = threading.Lock()


def ocr_available() -> bool:
    """True when the optional RapidOCR extra is installed (checked without importing it)."""
    import importlib.util
    try:
        return importlib.util.find_spec("rapidocr_onnxruntime") is not None
    except (ImportError, ValueError):
        return False


def _get_engine():
    global _engine
    with _lock:
        if _engine is None:
            from rapidocr_onnxruntime import RapidOCR
            _engine = RapidOCR()
        return _engine


def _boxes_to_lines(results: List[Any]) -> List[str]:
    """Groups OCR boxes into lines by vertical overlap, left to right within a line."""
    items = []
    for box, text, score in results or []:
        ys = [p[1] for p in box]
        xs = [p[0] for p in box]
        items.append({"top": min(ys), "bottom": max(ys), "x0": min(xs), "text": text, "score": float(score)})
    items.sort(key=lambda it: (it["top"], it["x0"]))
    lines: List[List[Dict[str, Any]]] = []
    for it in items:
        mid = (it["top"] + it["bottom"]) / 2.0
        if lines:
            last = lines[-1]
            top = min(x["top"] for x in last)
            bottom = max(x["bottom"] for x in last)
            if top <= mid <= bottom:
                last.append(it)
                continue
        lines.append([it])
    return [" ".join(x["text"] for x in sorted(ln, key=lambda x: x["x0"])) for ln in lines]


def ocr_pdf_pages(file_bytes: bytes, page_indexes: List[int]) -> Dict[int, Dict[str, Any]]:
    """OCRs the given pages. Returns {index: {"text": str, "confidence": float, "boxes": int}}."""
    import pypdfium2

    engine = _get_engine()
    doc = pypdfium2.PdfDocument(file_bytes)
    out: Dict[int, Dict[str, Any]] = {}
    for index in page_indexes:
        if index >= len(doc):
            continue
        image = doc[index].render(scale=RENDER_DPI / 72.0).to_numpy()
        results, _ = engine(image)
        results = results or []
        scores = [float(r[2]) for r in results]
        out[index] = {
            "text": "\n".join(_boxes_to_lines(results)),
            "confidence": round(sum(scores) / len(scores), 3) if scores else 0.0,
            "boxes": len(results),
        }
    return out


def mean_confidence(pages: Dict[int, Dict[str, Any]]) -> Optional[float]:
    values = [p["confidence"] for p in pages.values() if p.get("boxes")]
    return round(sum(values) / len(values), 3) if values else None
