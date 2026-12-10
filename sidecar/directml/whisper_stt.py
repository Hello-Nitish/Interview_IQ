"""
DirectML Speech-to-Text & Real-Time Vocal Analytics Engine.
Transcribes candidate audio responses, computes speech metrics (WPM, filler words, clarity),
and reports the available hardware. Transcription itself uses SpeechRecognition (Google).
"""

import base64
import re
from typing import Any, Dict, List, Optional

from sidecar.directml.engine import get_directml_engine
from utils.speech_engine import GoogleLocalSpeechEngine

FILLER_WORDS = {
    "um", "uh", "er", "ah", "like", "basically", "actually",
    "literally", "you know", "sort of", "kind of", "i mean", "right"
}


class DirectMLSpeechEngine:
    """Processes candidate voice audio and computes diagnostic speech metrics."""

    def __init__(self) -> None:
        self.engine = get_directml_engine()

    def analyze_text_speech_metrics(self, transcript: str, duration_seconds: float) -> Dict[str, Any]:
        """Calculates WPM, filler word count, and structured STAR response flags."""
        clean_text = transcript.strip()
        words = re.findall(r"\b\w+\b", clean_text.lower())
        word_count = len(words)

        duration_min = max(0.05, duration_seconds / 60.0)
        wpm = round(word_count / duration_min, 1)

        # Detect filler words
        fillers_detected: List[str] = []
        for word in words:
            if word in FILLER_WORDS:
                fillers_detected.append(word)

        # Check multi-word fillers
        lower_trans = clean_text.lower()
        for phrase in ["you know", "sort of", "kind of", "i mean"]:
            count = lower_trans.count(phrase)
            fillers_detected.extend([phrase] * count)

        # STAR detection heuristics
        has_situation = any(k in lower_trans for k in ["situation", "when i was", "at my previous", "in my role", "project started"])
        has_task = any(k in lower_trans for k in ["task", "responsible for", "my goal", "challenge was", "needed to"])
        has_action = any(k in lower_trans for k in ["action", "i implemented", "i built", "i designed", "i led", "i investigated", "i created"])
        has_result = any(k in lower_trans for k in ["result", "outcome", "increased", "reduced", "delivered", "achieved", "improved by", "%"])

        star_score = sum([has_situation, has_task, has_action, has_result])

        return {
            "transcript": clean_text,
            "word_count": word_count,
            "duration_seconds": round(duration_seconds, 2),
            "wpm": wpm,
            "wpm_status": "Ideal (130-160 WPM)" if 130 <= wpm <= 165 else ("Too Fast" if wpm > 165 else "Paced / Deliberate"),
            "filler_count": len(fillers_detected),
            "fillers_detected": list(set(fillers_detected))[:5],
            "star_alignment": {
                "score_out_of_4": star_score,
                "has_situation": has_situation,
                "has_task": has_task,
                "has_action": has_action,
                "has_result": has_result,
            },
            "hardware_acceleration": self.engine.get_device_info()["device_name"],
        }

    def transcribe_audio_bytes(self, audio_bytes: bytes) -> Dict[str, Any]:
        """
        Transcribes WAV audio. Speech recognition runs on Google's servers.

        A failure returns an empty transcript and the reason. No placeholder text is substituted
        and no metrics are computed, because they would describe words the candidate never said.
        `no_speech` separates "nothing was said" from a real failure.
        """
        result = GoogleLocalSpeechEngine.transcribe_audio_bytes(audio_bytes)
        transcript = (result.get("transcript") or "").strip()
        duration = float((result.get("audio_quality") or {}).get("duration_seconds") or 0.0)
        if not transcript:
            return {
                "success": False,
                "transcript": "",
                "no_speech": bool(result.get("no_speech")),
                "error": result.get("error") or "No speech was transcribed.",
                "duration_seconds": round(duration, 2),
            }
        metrics = self.analyze_text_speech_metrics(transcript, duration)
        metrics.update({"success": True, "no_speech": False})
        return metrics

    def transcribe_base64(self, b64_audio: str) -> Dict[str, Any]:
        """Transcribes a base64-encoded WAV payload (a data URL prefix is accepted)."""
        try:
            if "," in b64_audio:
                b64_audio = b64_audio.split(",", 1)[1]
            raw_bytes = base64.b64decode(b64_audio, validate=True)
        except (ValueError, TypeError):
            return {"success": False, "transcript": "", "no_speech": False,
                    "error": "The audio payload is not valid base64.", "duration_seconds": 0.0}
        return self.transcribe_audio_bytes(raw_bytes)


_speech_engine_instance: Optional[DirectMLSpeechEngine] = None


def get_speech_engine() -> DirectMLSpeechEngine:
    global _speech_engine_instance
    if _speech_engine_instance is None:
        _speech_engine_instance = DirectMLSpeechEngine()
    return _speech_engine_instance
