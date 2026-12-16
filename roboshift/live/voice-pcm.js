// The enclosing AudioContext resamples the microphone to 16 kHz and mixes to mono.
// The output stays silent. Transfer the buffer once, only on explicit release.
class VoicePCM extends AudioWorkletProcessor {
  constructor() {
    super();
    this.pcm = new DataView(new ArrayBuffer(8 * 16000 * 2));
    this.offset = 0;
    this.port.onmessage = ({data}) => {
      if (data !== 'release' || !this.pcm) return;
      const buffer = this.pcm.buffer.slice(0, this.offset);
      this.pcm = null;
      this.port.postMessage(buffer, [buffer]);
    };
  }
  process(inputs) {
    if (!this.pcm) return false;
    const block = inputs[0]?.[0];
    if (!block) return true;
    if (this.offset + block.length * 2 > this.pcm.byteLength) {
      this.pcm = null;
      this.port.postMessage('limit');
      return false;
    }
    for (const value of block) {
      const sample = Math.max(-32768, Math.min(32767, Math.round(value * 32768)));
      this.pcm.setInt16(this.offset, sample, true);
      this.offset += 2;
    }
    return true;
  }
}
registerProcessor('voice-pcm', VoicePCM);
