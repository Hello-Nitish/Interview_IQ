/*
 * live-audio.js: delivery measurements for the voice simulator (Phase 28).
 *
 * Pure functions plus a small tracker, run in the browser on microphone samples while recording.
 * Everything stays on this computer. It measures delivery (loudness, pitch, pauses) and makes no
 * claim about emotion or confidence. Also loadable in Node for tests (see tests/test_live_audio.py).
 */
(function (root) {
  "use strict";

  var SPEECH_DB = -45;      // a frame louder than this counts as sound
  var PAUSE_SECONDS = 0.7;  // silence this long, after speech has started, is a pause
  var PITCH_MIN = 70;       // Hz, lowest voice fundamental searched
  var PITCH_MAX = 400;      // Hz, highest voice fundamental searched
  var PITCH_CONFIDENCE = 0.5;

  function rms(samples) {
    var sum = 0;
    for (var i = 0; i < samples.length; i++) sum += samples[i] * samples[i];
    return samples.length ? Math.sqrt(sum / samples.length) : 0;
  }

  function toDb(value) {
    return 20 * Math.log10(Math.max(value, 1e-8));
  }

  // Fundamental frequency by normalised autocorrelation. Returns Hz, or null for silence or noise.
  function detectPitch(samples, sampleRate) {
    var n = samples.length;
    if (n < 256 || toDb(rms(samples)) < SPEECH_DB) return null;
    var minLag = Math.floor(sampleRate / PITCH_MAX);
    var maxLag = Math.min(Math.floor(sampleRate / PITCH_MIN), n - 1);
    var energy = 0;
    for (var i = 0; i < n; i++) energy += samples[i] * samples[i];
    if (energy === 0) return null;

    var best = 0, bestLag = 0;
    var prev = 0, prev2 = 0;
    var corrs = new Array(maxLag + 2);
    for (var lag = minLag - 1; lag <= maxLag + 1; lag++) {
      var c = 0;
      for (var j = 0; j + lag < n; j++) c += samples[j] * samples[j + lag];
      corrs[lag] = c / energy;
    }
    // Take the first strong local peak, which avoids picking a multiple of the true period.
    for (var l = minLag; l <= maxLag; l++) {
      var v = corrs[l];
      if (v > PITCH_CONFIDENCE && v >= corrs[l - 1] && v >= corrs[l + 1]) {
        if (v > best * 0.9 || bestLag === 0) { best = v; bestLag = l; }
        if (bestLag) break;
      }
    }
    if (!bestLag) return null;
    // Parabolic interpolation around the peak for sub-sample accuracy.
    var a = corrs[bestLag - 1], b = corrs[bestLag], d = corrs[bestLag + 1];
    var denom = a - 2 * b + d;
    var shift = denom !== 0 ? 0.5 * (a - d) / denom : 0;
    return sampleRate / (bestLag + shift);
  }

  function percentile(sorted, p) {
    if (!sorted.length) return null;
    var idx = Math.min(sorted.length - 1, Math.max(0, Math.round(p * (sorted.length - 1))));
    return sorted[idx];
  }

  function DeliveryTracker(sampleRate) {
    this.sampleRate = sampleRate;
    this.reset();
  }

  DeliveryTracker.prototype.reset = function () {
    this.duration = 0;
    this.speakingSeconds = 0;
    this.started = false;
    this.silentRun = 0;
    this.pauseCount = 0;
    this.totalPause = 0;
    this.longestPause = 0;
    this.inPause = false;
    this.pitches = [];
  };

  // samples: Float32Array of one analysis frame. Returns what was measured for that frame.
  DeliveryTracker.prototype.push = function (samples) {
    var dt = samples.length / this.sampleRate;
    var level = toDb(rms(samples));
    var speaking = level >= SPEECH_DB;
    var pitch = speaking ? detectPitch(samples, this.sampleRate) : null;
    this.duration += dt;

    if (speaking) {
      this.started = true;
      this.speakingSeconds += dt;
      this.silentRun = 0;
      this.inPause = false;
      if (pitch) this.pitches.push(pitch);
    } else if (this.started) {
      this.silentRun += dt;
      if (this.silentRun >= PAUSE_SECONDS) {
        if (!this.inPause) {  // the pause has just become long enough to count
          this.inPause = true;
          this.pauseCount += 1;
          this.totalPause += this.silentRun;
        } else {
          this.totalPause += dt;
        }
        if (this.silentRun > this.longestPause) this.longestPause = this.silentRun;
      }
    }
    return { level: level, speaking: speaking, pitch: pitch, inPause: this.inPause };
  };

  DeliveryTracker.prototype.summary = function () {
    var sorted = this.pitches.slice().sort(function (a, b) { return a - b; });
    var lo = percentile(sorted, 0.1), hi = percentile(sorted, 0.9);
    return {
      durationSeconds: this.duration,
      speakingSeconds: this.speakingSeconds,
      speakingRatio: this.duration ? this.speakingSeconds / this.duration : 0,
      pauseCount: this.pauseCount,
      totalPauseSeconds: this.totalPause,
      longestPauseSeconds: this.longestPause,
      pitchMedianHz: percentile(sorted, 0.5),
      // Spread between the 10th and 90th percentile pitch, in semitones.
      pitchRangeSemitones: lo && hi ? 12 * Math.log2(hi / lo) : null,
      voicedFrames: sorted.length
    };
  };

  var api = {
    SPEECH_DB: SPEECH_DB, PAUSE_SECONDS: PAUSE_SECONDS,
    rms: rms, toDb: toDb, detectPitch: detectPitch, DeliveryTracker: DeliveryTracker
  };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.LiveAudio = api;
})(typeof window !== "undefined" ? window : this);
