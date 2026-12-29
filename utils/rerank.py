"""Yes/no judgement of whether a resume line shows a requirement (Qwen3-Reranker-0.6B, ONNX, local).

Optional: with no model files present, available() is False.
"""
import os
from functools import lru_cache
from typing import Tuple

import numpy as np

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_SYSTEM = ('<|im_start|>system\nJudge whether the Document meets the requirements based on the Query and the '
           'Instruct provided. Note that the answer can only be "yes" or "no".<|im_end|>\n<|im_start|>user\n')
_TAIL = "<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"
_TASK = "Decide whether the resume line is evidence that the candidate has the requirement"
MAX_TOKENS = 220


def model_dir() -> str:
    override = os.environ.get("INTERVIEWIQ_RERANK_DIR")
    if override:
        return override
    local = os.path.join(os.environ.get("LOCALAPPDATA", ""), "InterviewIQ", "models", "qwen3-reranker")
    return local if os.path.isdir(local) else os.path.join(_ROOT, "build", "models", "qwen3-reranker")


def available() -> bool:
    return all(os.path.exists(os.path.join(model_dir(), f)) for f in ("model.onnx", "tokenizer.json"))


@lru_cache(maxsize=1)
def _load() -> Tuple:
    import onnxruntime as ort
    from tokenizers import Tokenizer
    session = ort.InferenceSession(os.path.join(model_dir(), "model.onnx"), providers=["CPUExecutionProvider"])
    tokenizer = Tokenizer.from_file(os.path.join(model_dir(), "tokenizer.json"))
    return session, tokenizer, tokenizer.token_to_id("yes"), tokenizer.token_to_id("no")


@lru_cache(maxsize=2048)
def supports(requirement: str, line: str) -> float:
    """Probability, 0 to 1, that the line shows the requirement."""
    session, tokenizer, yes, no = _load()
    text = f"{_SYSTEM}<Instruct>: {_TASK}\n<Query>: {requirement}\n<Document>: {line}{_TAIL}"
    ids = tokenizer.encode(text).ids[-MAX_TOKENS:]
    n = len(ids)
    feed = {"input_ids": np.array([ids], np.int64), "attention_mask": np.ones((1, n), np.int64),
            "position_ids": np.arange(n, dtype=np.int64)[None]}
    for item in session.get_inputs():
        if item.name.startswith("past_key_values"):
            feed[item.name] = np.zeros((1, item.shape[1], 0, item.shape[3]), np.float32)
    logits = session.run(["logits"], feed)[0][0, -1]
    pair = np.array([logits[no], logits[yes]], np.float64)
    pair = np.exp(pair - pair.max())
    return float(pair[1] / pair.sum())
