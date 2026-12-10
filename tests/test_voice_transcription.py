"""
tests/test_voice_transcription.py
Near-live transcription (2026-12-10): WAV capture and chunking in the page, consent on the server,
and no placeholder transcript when recognition fails. No test here contacts Google.
"""

import _isolation  # noqa: F401  (must precede app imports; see tests/_isolation.py)

import base64
import io
import json
import math
import os
import shutil
import struct
import subprocess
import unittest
import wave
from unittest import mock

from sidecar.directml.whisper_stt import get_speech_engine

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODULE = os.path.join(ROOT, "frontend", "dist", "assets", "voice-capture.js").replace("\\", "/")


def tone_wav(seconds=1.0, rate=16000):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(2 * math.pi * 200 * i / rate)))
                                for i in range(int(seconds * rate))))
    return buf.getvalue()


class TranscriptionHonestyTests(unittest.TestCase):
    def test_unreadable_audio_gives_no_transcript_and_no_metrics(self):
        result = get_speech_engine().transcribe_base64(base64.b64encode(b"\x1aE\xdf\xa3webm" * 500).decode())
        self.assertFalse(result["success"])
        self.assertEqual(result["transcript"], "")
        self.assertNotIn("wpm", result)
        self.assertTrue(result["error"])

    def test_invalid_base64_is_reported(self):
        result = get_speech_engine().transcribe_base64("not base64 !!")
        self.assertFalse(result["success"])
        self.assertEqual(result["transcript"], "")

    def test_nothing_recognised_is_marked_as_no_speech(self):
        with mock.patch("speech_recognition.Recognizer.recognize_google", return_value=[]):
            result = get_speech_engine().transcribe_audio_bytes(tone_wav())
        self.assertEqual((result["success"], result["no_speech"], result["transcript"]), (False, True, ""))

    def test_service_failure_is_not_reported_as_silence(self):
        import speech_recognition as sr
        with mock.patch("speech_recognition.Recognizer.recognize_google", side_effect=sr.RequestError("down")):
            result = get_speech_engine().transcribe_audio_bytes(tone_wav())
        self.assertFalse(result["no_speech"])
        self.assertIn("unreachable", result["error"])

    def test_recognised_speech_gets_metrics_over_the_whole_recording(self):
        seen = {}

        def fake(_self, audio, **_kwargs):
            seen["seconds"] = len(audio.frame_data) / (audio.sample_rate * audio.sample_width)
            return {"alternative": [{"transcript": "I built the pipeline", "confidence": 0.9}]}

        with mock.patch("speech_recognition.Recognizer.recognize_google", fake):
            result = get_speech_engine().transcribe_audio_bytes(tone_wav(2.0))
        self.assertTrue(result["success"])
        self.assertEqual(result["word_count"], 4)
        self.assertEqual(result["duration_seconds"], 2.0)
        self.assertAlmostEqual(seen["seconds"], 2.0, places=2)  # nothing trimmed from the start


HARNESS = r"""
const V = require(%s);
const R = V.RATE;
const tone = (sec) => Float32Array.from({length: Math.round(sec * R)}, (_, i) => 0.3 * Math.sin(2*Math.PI*200*i/R));
const quiet = (sec) => new Float32Array(Math.round(sec * R));
const secs = (chunks) => chunks.filter(Boolean).map(c => +(c.length / R).toFixed(2));
function run(parts, block = 683) {
  const c = new V.Chunker(), done = [];
  for (const p of parts) for (let i = 0; i < p.length; i += block) done.push(...c.push(p.subarray(i, i + block)));
  return { pushed: secs(done), rest: secs([c.flush()]) };
}
const out = {
  silence: run([quiet(30)]),
  pause: run([tone(5), quiet(1), tone(2)]),
  sentenceEnd: run([tone(1), quiet(1), tone(1)]),
  breath: run([tone(1), quiet(0.4), tone(1)]),
  click: run([tone(0.05), quiet(3), tone(1)]),
  long: run([tone(30)]),
  leading: run([quiet(10), tone(1)]),
  downsampled: V.downsample(new Float32Array(48000).fill(0.5), 48000, R).length,
  value: V.downsample(new Float32Array(48000).fill(0.5), 48000, R)[100],
  wav: Buffer.from(V.encodeWav(Float32Array.from([0, 1, -1, 2]), R)).toString("base64"),
};
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which("node"), "node is required")
class VoiceCaptureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        result = subprocess.run(["node", "-e", HARNESS % json.dumps(MODULE)], capture_output=True, text=True)
        assert result.returncode == 0, result.stderr
        cls.out = json.loads(result.stdout)

    def test_silence_is_never_turned_into_a_chunk(self):
        self.assertEqual(self.out["silence"], {"pushed": [], "rest": []})

    def test_chunk_is_cut_at_a_pause_after_the_minimum_length(self):
        self.assertEqual(self.out["pause"]["pushed"], [5.5])
        self.assertEqual(len(self.out["pause"]["rest"]), 1)

    def test_a_sentence_length_pause_cuts_even_a_short_chunk(self):
        # Two utterances in one request come back as one, so they must not share a chunk.
        self.assertEqual(self.out["sentenceEnd"]["pushed"], [1.7])
        self.assertEqual(self.out["sentenceEnd"]["rest"], [1.3])

    def test_a_breath_does_not_cut_a_short_chunk(self):
        self.assertEqual(self.out["breath"], {"pushed": [], "rest": [2.4]})

    def test_a_click_is_discarded(self):
        self.assertEqual(self.out["click"]["pushed"], [])
        self.assertLessEqual(self.out["click"]["rest"][0], 1.5)

    def test_speech_without_pauses_is_cut_at_the_maximum(self):
        self.assertEqual(self.out["long"], {"pushed": [12.0, 12.0], "rest": [6.0]})

    def test_leading_silence_is_trimmed(self):
        self.assertLessEqual(self.out["leading"]["rest"][0], 1.5)

    def test_downsampling_keeps_length_and_level(self):
        self.assertEqual(self.out["downsampled"], 16000)
        self.assertAlmostEqual(self.out["value"], 0.5)

    def test_wav_is_readable_by_python_and_clipped_to_range(self):
        with wave.open(io.BytesIO(base64.b64decode(self.out["wav"])), "rb") as wf:
            self.assertEqual((wf.getnchannels(), wf.getsampwidth(), wf.getframerate()), (1, 2, 16000))
            self.assertEqual(struct.unpack("<4h", wf.readframes(4)), (0, 32767, -32768, 32767))


class VoiceUiTests(unittest.TestCase):
    def test_audio_is_only_sent_with_consent(self):
        with open(os.path.join(ROOT, "frontend", "dist", "index.html"), encoding="utf-8") as fh:
            html = fh.read()
        for needle in ('id="voiceConsent"', 'src="assets/voice-capture.js"', "if (take.transcribe) {",
                       'if (!document.getElementById("voiceConsent").checked) return;',
                       "take.stream.getTracks().forEach(t => t.stop())"):
            self.assertIn(needle, html)
        self.assertNotIn("MediaRecorder", html)


if __name__ == "__main__":
    unittest.main()
