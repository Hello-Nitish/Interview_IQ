"""
tests/test_live_audio.py
Phase 28 (2026-12-09): live delivery measurements (frontend/dist/assets/live-audio.js).
The signal code is tested in Node with synthetic tones, silence and noise. Skipped without node.
"""

import _isolation  # noqa: F401  (must precede app imports; see tests/_isolation.py)

import json
import os
import shutil
import subprocess
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODULE = os.path.join(ROOT, "frontend", "dist", "assets", "live-audio.js").replace("\\", "/")

HARNESS = r"""
const L = require(%s);
const SR = 16000, FRAME = 1024;
const tone = (hz, n, amp=0.3) => Float32Array.from({length: n}, (_, i) => amp * Math.sin(2*Math.PI*hz*i/SR));
const silence = (n) => new Float32Array(n);
const lcg = (() => { let s = 12345; return () => (s = (s * 1664525 + 1013904223) %% 4294967296) / 4294967296; })();
const noise = (n, amp=0.3) => Float32Array.from({length: n}, () => amp * (lcg() * 2 - 1));
function feed(t, parts) {
  // parts: [samples...]; each is cut into frames
  for (const p of parts) for (let i = 0; i + FRAME <= p.length; i += FRAME) t.push(p.subarray(i, i + FRAME));
}
const out = {};
out.pitch120 = L.detectPitch(tone(120, FRAME), SR);
out.pitch220 = L.detectPitch(tone(220, FRAME), SR);
out.pitchSilence = L.detectPitch(silence(FRAME), SR);
out.pitchQuiet = L.detectPitch(tone(150, FRAME, 0.001), SR);
out.pitchNoise = L.detectPitch(noise(FRAME), SR);
out.db = [L.toDb(L.rms(tone(100, FRAME, 1))), L.toDb(0)];

let t = new L.DeliveryTracker(SR);
feed(t, [tone(150, SR), silence(SR), tone(150, SR)]);   // 1 s speech, 1 s pause, 1 s speech
out.pause = t.summary();

t = new L.DeliveryTracker(SR);
feed(t, [silence(SR), tone(150, SR)]);                   // leading silence is not a pause
out.leading = t.summary();

t = new L.DeliveryTracker(SR);
feed(t, [tone(150, SR), silence(Math.floor(SR * 0.3)), tone(150, SR)]);  // a short gap is not a pause
out.short = t.summary();

t = new L.DeliveryTracker(SR);
feed(t, [tone(100, SR), tone(200, SR)]);                 // one octave = 12 semitones
out.range = t.summary();

t = new L.DeliveryTracker(SR);
t.push(tone(150, FRAME)); t.reset();
out.reset = t.summary();
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which("node"), "node is required")
class LiveAudioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        script = HARNESS % json.dumps(MODULE)
        result = subprocess.run(["node", "-e", script], capture_output=True, text=True)
        assert result.returncode == 0, result.stderr
        cls.out = json.loads(result.stdout)

    def test_pitch_of_pure_tones(self):
        self.assertAlmostEqual(self.out["pitch120"], 120, delta=3)
        self.assertAlmostEqual(self.out["pitch220"], 220, delta=4)

    def test_no_pitch_for_silence_quiet_signal_or_noise(self):
        self.assertIsNone(self.out["pitchSilence"])
        self.assertIsNone(self.out["pitchQuiet"])
        self.assertIsNone(self.out["pitchNoise"])

    def test_decibel_scale(self):
        self.assertAlmostEqual(self.out["db"][0], -3.0, delta=0.2)   # RMS of a unit sine is 0.707
        self.assertLessEqual(self.out["db"][1], -150)

    def test_one_second_pause_between_speech_is_counted_once(self):
        s = self.out["pause"]
        self.assertEqual(s["pauseCount"], 1)
        self.assertAlmostEqual(s["longestPauseSeconds"], 1.0, delta=0.1)
        self.assertAlmostEqual(s["durationSeconds"], 3.0, delta=0.2)  # whole 1024-sample frames only
        self.assertAlmostEqual(s["speakingRatio"], 2 / 3, delta=0.05)

    def test_leading_silence_and_short_gaps_are_not_pauses(self):
        self.assertEqual(self.out["leading"]["pauseCount"], 0)
        self.assertEqual(self.out["short"]["pauseCount"], 0)

    def test_pitch_range_is_reported_in_semitones(self):
        self.assertAlmostEqual(self.out["range"]["pitchRangeSemitones"], 12, delta=1.0)
        self.assertGreater(self.out["range"]["voicedFrames"], 20)

    def test_reset_clears_everything(self):
        s = self.out["reset"]
        self.assertEqual((s["pauseCount"], s["voicedFrames"], s["durationSeconds"]), (0, 0, 0))
        self.assertIsNone(s["pitchMedianHz"])


class UiWiringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(ROOT, "frontend", "dist", "index.html"), encoding="utf-8") as fh:
            cls.html = fh.read()

    def test_page_loads_the_module_and_draws_the_waveform(self):
        self.assertIn('src="assets/live-audio.js"', self.html)
        self.assertIn("new LiveAudio.DeliveryTracker(", self.html)
        self.assertIn('id="liveAudioReadout"', self.html)
        self.assertIn('id="deliverySummary"', self.html)

    def test_delivery_summary_makes_no_emotion_claims(self):
        body = self.html.split("function renderDeliverySummary(", 1)[1].split("// ---- Voice capture and near-live transcription", 1)[0]
        for word in ("confident", "nervous", "emotion", "sentiment", "anxious", "enthusias"):
            self.assertNotIn(word, body.lower())
        self.assertNotIn("innerHTML", body)


if __name__ == "__main__":
    unittest.main()
