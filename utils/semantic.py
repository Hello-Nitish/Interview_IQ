"""Meaning-based matching with a local embedding model (Qwen3-Embedding-0.6B, ONNX int8).

Optional: with no model files present, available() is False and matching stays literal.
"""
import os
from functools import lru_cache
from typing import List, Optional, Tuple

import numpy as np

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_TASK = "Instruct: Given a job requirement, retrieve the resume line that shows the candidate has it\nQuery: "
MAX_TOKENS = 96


def model_dir() -> str:
    override = os.environ.get("INTERVIEWIQ_MODEL_DIR")
    if override:
        return override
    local = os.path.join(os.environ.get("LOCALAPPDATA", ""), "InterviewIQ", "models", "qwen3-embedding")
    return local if os.path.isdir(local) else os.path.join(_ROOT, "build", "models", "qwen3-embedding")


def available() -> bool:
    return all(os.path.exists(os.path.join(model_dir(), f)) for f in ("model.onnx", "tokenizer.json"))


@lru_cache(maxsize=1)
def _load():
    import onnxruntime as ort
    from tokenizers import Tokenizer
    session = ort.InferenceSession(os.path.join(model_dir(), "model.onnx"), providers=["CPUExecutionProvider"])
    return session, Tokenizer.from_file(os.path.join(model_dir(), "tokenizer.json"))


@lru_cache(maxsize=4096)
def _embed(text: str) -> Tuple[float, ...]:
    """One unit vector, taken from the last token as the model expects."""
    session, tokenizer = _load()
    ids = tokenizer.encode(text).ids[:MAX_TOKENS]
    n = len(ids)
    feed = {"input_ids": np.array([ids], np.int64), "attention_mask": np.ones((1, n), np.int64),
            "position_ids": np.arange(n, dtype=np.int64)[None]}
    for item in session.get_inputs():
        if item.name.startswith("past_key_values"):
            feed[item.name] = np.zeros((1, item.shape[1], 0, item.shape[3]), np.float32)
    vector = session.run(["last_hidden_state"], feed)[0][0, -1]
    return tuple(vector / (np.linalg.norm(vector) or 1.0))


def best_line(requirement: str, lines: List[str]) -> Optional[Tuple[int, float]]:
    """(index of the closest line, cosine similarity)."""
    if not lines:
        return None
    query = np.array(_embed(_TASK + requirement))
    scores = [float(query @ np.array(_embed(line))) for line in lines]
    index = int(np.argmax(scores))
    return index, scores[index]


# Measured with scripts/benchmark_meaning.py. At this level half of the unrelated lines still pass, so a
# hit only asks the reader to look: it never counts as met and never changes a score.
SUGGEST_AT = 0.352


def suggest(requirement: str, lines: List[str]) -> Optional[Tuple[int, str]]:
    """(1-based line number, text) of the work line closest in meaning, if close enough."""
    if not available():
        return None
    bullets = [(i, line) for i, line in enumerate(lines, 1) if line.lstrip().startswith(("-", "*", "\u2022"))]
    hit = best_line(requirement, [line for _, line in bullets])
    if not hit or hit[1] < SUGGEST_AT:
        return None
    number, line = bullets[hit[0]]
    return number, line.strip()[:160]
