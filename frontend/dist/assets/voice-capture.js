/*
 * voice-capture.js: turns microphone samples into small WAV files for near-live transcription.
 *
 * The server's speech library reads WAV, not the webm that MediaRecorder produces. Audio is
 * resampled to 16 kHz mono and cut into chunks at pauses, so text appears while the person is
 * still speaking. A chunk with no speech in it is dropped, so silence is never sent anywhere.
 *
 * Google's endpoint answers with a single utterance: audio holding two sentences separated by a
 * long pause comes back with one of them, or with nothing (measured 2026-12-10). So every
 * sentence-length pause ends a chunk, however short the chunk is.
 */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.VoiceCapture = api;
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  const RATE = 16000;
  const FRAME = 320;          // 20 ms at 16 kHz
  const SPEECH_RMS = 0.01;    // about -40 dBFS, the same threshold the delivery meter uses

  /* Block-average resampling to a lower rate. */
  function downsample(samples, fromRate, toRate) {
    if (fromRate <= toRate) return Float32Array.from(samples);
    const ratio = fromRate / toRate;
    const out = new Float32Array(Math.floor(samples.length / ratio));
    for (let i = 0; i < out.length; i++) {
      const start = Math.floor(i * ratio);
      const end = Math.min(samples.length, Math.floor((i + 1) * ratio));
      let sum = 0;
      for (let j = start; j < end; j++) sum += samples[j];
      out[i] = sum / Math.max(1, end - start);
    }
    return out;
  }

  /* 16-bit mono PCM WAV. */
  function encodeWav(samples, sampleRate) {
    const bytes = new Uint8Array(44 + samples.length * 2);
    const view = new DataView(bytes.buffer);
    const text = (offset, value) => {
      for (let i = 0; i < value.length; i++) bytes[offset + i] = value.charCodeAt(i);
    };
    text(0, "RIFF");
    view.setUint32(4, 36 + samples.length * 2, true);
    text(8, "WAVE");
    text(12, "fmt ");
    view.setUint32(16, 16, true);
    view.setUint16(20, 1, true);              // PCM
    view.setUint16(22, 1, true);              // mono
    view.setUint32(24, sampleRate, true);
    view.setUint32(28, sampleRate * 2, true); // bytes per second
    view.setUint16(32, 2, true);              // bytes per frame
    view.setUint16(34, 16, true);             // bits per sample
    text(36, "data");
    view.setUint32(40, samples.length * 2, true);
    for (let i = 0; i < samples.length; i++) {
      const s = Math.max(-1, Math.min(1, samples[i]));
      view.setInt16(44 + i * 2, Math.round(s * (s < 0 ? 32768 : 32767)), true);
    }
    return bytes;
  }

  /*
   * Collects 16 kHz samples and returns a chunk
   *   - at a long pause (longPauseSeconds), at any length;
   *   - at a shorter pause (pauseSeconds) once the chunk has reached minSeconds;
   *   - at a breath when it is close to maxSeconds, and at maxSeconds regardless.
   */
  class Chunker {
    constructor(options) {
      const o = options || {};
      this.minSamples = Math.round((o.minSeconds || 4) * RATE);
      this.maxSamples = Math.round((o.maxSeconds || 12) * RATE);
      this.pauseSamples = Math.round((o.pauseSeconds || 0.5) * RATE);
      this.longPauseSamples = Math.round((o.longPauseSeconds || 0.7) * RATE);
      this.breathSamples = Math.round(0.2 * RATE);
      this.minVoiced = Math.round(0.15 * RATE);  // less than this is a click, not speech
      this._reset();
      this._rest = new Float32Array(0);
    }

    _reset() {
      this._frames = [];
      this._length = 0;
      this._quiet = 0;
      this._voiced = 0;
    }

    _take() {
      let chunk = null;
      if (this._voiced >= this.minVoiced) {
        chunk = new Float32Array(this._length);
        let offset = 0;
        for (const frame of this._frames) {
          chunk.set(frame, offset);
          offset += frame.length;
        }
      }
      this._reset();
      return chunk;
    }

    /* Adds samples and returns the chunks that are now complete. */
    push(samples) {
      const all = new Float32Array(this._rest.length + samples.length);
      all.set(this._rest);
      all.set(samples, this._rest.length);
      const done = [];
      let i = 0;
      for (; i + FRAME <= all.length; i += FRAME) {
        const frame = all.slice(i, i + FRAME);
        let sum = 0;
        for (let j = 0; j < FRAME; j++) sum += frame[j] * frame[j];
        if (Math.sqrt(sum / FRAME) >= SPEECH_RMS) {
          this._voiced += FRAME;
          this._quiet = 0;
        } else {
          this._quiet += FRAME;
        }
        this._frames.push(frame);
        this._length += FRAME;
        // Before anyone has spoken, keep only the last half second so silence does not pile up.
        if (!this._voiced && this._length > this.pauseSamples) {
          this._length -= this._frames.shift().length;
        }
        if (!this._voiced) continue;
        const longPause = this._quiet >= this.longPauseSamples;
        if (longPause && this._voiced < this.minVoiced) {
          this._reset();  // a click followed by silence
          continue;
        }
        const cut = longPause
          || (this._quiet >= this.pauseSamples && this._length >= this.minSamples)
          || (this._quiet >= this.breathSamples && this._length >= this.maxSamples * 2 / 3)
          || this._length >= this.maxSamples;
        if (cut) {
          const chunk = this._take();
          if (chunk) done.push(chunk);
        }
      }
      this._rest = all.slice(i);
      return done;
    }

    /* The unfinished chunk, or null when it holds no speech. */
    flush() {
      this._rest = new Float32Array(0);
      return this._take();
    }
  }

  return { RATE, downsample, encodeWav, Chunker };
});
