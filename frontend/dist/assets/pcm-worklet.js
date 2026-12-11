/* pcm-worklet.js: hands raw microphone samples to the page for transcription chunking. */
class PcmTap extends AudioWorkletProcessor {
  constructor() {
    super();
    this.buffer = new Float32Array(2048);
    this.length = 0;
    this.port.onmessage = () => {  // "flush": send what is left, then confirm
      this.port.postMessage({ samples: this.buffer.slice(0, this.length), last: true });
      this.length = 0;
    };
  }

  process(inputs) {
    const channel = inputs[0] && inputs[0][0];
    if (channel) {
      for (let i = 0; i < channel.length; i++) {
        this.buffer[this.length++] = channel[i];
        if (this.length === this.buffer.length) {
          this.port.postMessage({ samples: this.buffer.slice(0), last: false });
          this.length = 0;
        }
      }
    }
    return true;
  }
}

registerProcessor("pcm-tap", PcmTap);
