// Loaded on demand only in --windows-voice mode. No file APIs or browser speech service.
async function post(path, lang, signal, body, headers={}) {
  const response = await fetch(path, {
    method:'POST', signal, body, cache:'no-store', credentials:'omit', mode:'same-origin', redirect:'error',
    headers:{'Content-Type':'application/octet-stream', 'X-Voice-Language':lang, ...headers}
  });
  if (!response.ok) throw new Error('voice');
  return response;
}

async function sample(ctx, lang, key, signal) {
  const response = await post('/api/voice/sample', lang, signal, new ArrayBuffer(0),
                              {'X-Voice-Sample':key});
  const pcm = await response.arrayBuffer();
  signal.throwIfAborted();
  const view = new DataView(pcm);
  const buffer = ctx.createBuffer(1, pcm.byteLength / 2, 16000);
  const channel = buffer.getChannelData(0);
  for (let i=0; i<channel.length; i++) channel[i] = view.getInt16(i * 2, true) / 32768;
  const audio = ctx.createBufferSource();
  audio.buffer = buffer;
  audio.connect(ctx.destination);
  await new Promise((resolve, reject) => {
    const cancel = () => { audio.stop(); reject(signal.reason); };
    signal.addEventListener('abort', cancel, {once:true});
    audio.onended = () => { signal.removeEventListener('abort', cancel); resolve(); };
    audio.start();
  });
  return pcm;
}

async function record(ctx, signal, ready) {
  await ctx.audioWorklet.addModule('/voice-pcm.js');
  signal.throwIfAborted();
  const stream = await navigator.mediaDevices.getUserMedia({
    video:false, audio:{channelCount:1, echoCancellation:false, noiseSuppression:false, autoGainControl:false}
  });
  const stop = () => stream.getTracks().forEach(track => track.stop());
  let timer, node, source;
  try {
    // Native permission prompts cannot be recalled. Drop a late stream before connecting it.
    signal.throwIfAborted();
    source = ctx.createMediaStreamSource(stream);
    node = new AudioWorkletNode(ctx, 'voice-pcm', {
      channelCount:1, channelCountMode:'explicit', outputChannelCount:[1]
    });
    source.connect(node);
    node.connect(ctx.destination); // The processor never writes any output.
    return await new Promise((resolve, reject) => {
      const limit = () => reject(new Error('limit'));
      signal.addEventListener('abort', () => reject(signal.reason), {once:true});
      timer = setTimeout(limit, 8000);
      stream.getAudioTracks()[0].onended = () => reject(new Error('device'));
      node.onprocessorerror = () => reject(new Error('processor'));
      node.port.onmessage = ({data}) => data === 'limit' ? limit() : resolve(data);
      ready(() => {
        stop();
        clearTimeout(timer);
        timer = setTimeout(() => reject(new Error('flush')), 1000);
        node.port.postMessage('release');
      });
    });
  } finally {
    clearTimeout(timer);
    stop();
    source?.disconnect();
    node?.disconnect();
    node?.port.close();
  }
}

export async function transcribe(ctx, lang, key, signal, ready, decoding) {
  signal.throwIfAborted();
  if (ctx.sampleRate !== 16000) throw new Error('rate');
  const pcm = key ? await sample(ctx, lang, key, signal) : await record(ctx, signal, ready);
  signal.throwIfAborted();
  if (pcm.byteLength < 6400 || pcm.byteLength > 256000 || pcm.byteLength % 2) throw new Error('length');
  decoding();
  const result = await post('/api/voice', lang, signal, pcm);
  return result.json();
}
