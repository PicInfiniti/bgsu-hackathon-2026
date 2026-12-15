// Audio worklet: passes each block of microphone samples to the page (voice-recorder.js). Nothing leaves the device.
class FalconTap extends AudioWorkletProcessor {
  process(inputs) {
    const ch = inputs[0] && inputs[0][0];
    if (ch) this.port.postMessage(ch.slice(0));
    return true;
  }
}
registerProcessor('falcon-tap', FalconTap);
