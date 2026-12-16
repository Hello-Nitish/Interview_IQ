"""
utils/ocr.py
Optional OCR for scanned (image-only) PDF pages.

Two engines, tried in this order:
  1. OCRia-nano through LiteParse, when `pip install liteparse` and `lit models pull ocria-nano`
     have been run on this computer. It keeps the spaces between words, which RapidOCR often
     drops. The model has its own licence (use limits, share-alike); read it before bundling it.
  2. RapidOCR on ONNX Runtime, an optional extra (requirements-ocr.txt, about 205 MB installed).
When neither is installed, ocr_available() returns False and callers must report the scan.
OCR text is lower-trust than a real text layer: it can miss or misread lines, so results carry
a mean confidence and the caller labels the text as OCR.
"""

from __future__ import annotations

import threading
from typing import Any, Dict, List, Optional

RENDER_DPI = 200
_engine = None
_lock = threading.Lock()


def _use_bundled_model() -> None:
    """In the packaged app the model sits beside the code; tell LiteParse where (it looks in
    %LOCALAPPDATA%\\liteparse otherwise). A value the user set is left alone."""
    import os
    import sys
    bundled = os.path.join(getattr(sys, "_MEIPASS", ""), "ocria", "models")
    if getattr(sys, "frozen", False) and os.path.isdir(bundled):
        os.environ.setdefault("LITEPARSE_MODEL_DIR", bundled)


def _ocria_ready() -> bool:
    """True when LiteParse and the complete OCRia-nano model package are installed."""
    import importlib.util
    _use_bundled_model()
    try:
        if importlib.util.find_spec("liteparse") is None:
            return False
        from liteparse import models
        return any(m.name == "ocria-nano" and m.complete for m in models.list())
    except Exception:  # a broken install means "not available", never a failed upload
        return False


def _rapidocr_installed() -> bool:
    import importlib.util
    try:
        return importlib.util.find_spec("rapidocr_onnxruntime") is not None
    except (ImportError, ValueError):
        return False


def ocr_available() -> bool:
    """True when an OCR engine is installed (checked without loading the models)."""
    return _ocria_ready() or _rapidocr_installed()


def _ocria_pages(file_bytes: bytes, page_indexes: List[int]) -> Dict[int, Dict[str, Any]]:
    from liteparse import LiteParse

    wanted = sorted({i for i in page_indexes if i >= 0})
    parser = LiteParse(ocr_backend="ocria-nano", target_pages=",".join(str(i + 1) for i in wanted), quiet=True)
    out: Dict[int, Dict[str, Any]] = {}
    for page in parser.parse(file_bytes).pages:
        index = page.page_num - 1
        if index not in wanted:
            continue
        scores = [float(item.confidence) for item in page.text_items if item.confidence is not None]
        out[index] = {
            "text": page.text or "",
            "confidence": round(sum(scores) / len(scores), 3) if scores else 0.0,
            "boxes": len(page.text_items),
        }
    return out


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
    if _ocria_ready():
        try:
            return _ocria_pages(file_bytes, page_indexes)
        except Exception:
            if not _rapidocr_installed():
                raise  # no second engine: report the failure instead of returning nothing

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
