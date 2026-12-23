/* NVPRO — ovoz: mikrofon (WAV 16 kHz), ovoz darajasi (VAD), ijro navbati */
(function () {
  let ctx = null;
  function actx() {
    if (!ctx) ctx = new (window.AudioContext || window.webkitAudioContext)();
    if (ctx.state === "suspended") ctx.resume();
    return ctx;
  }

  class Mic {
    async start(onLevel) {
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) throw new Error("Bu qurilmada mikrofon qo'llab-quvvatlanmaydi");
      this.stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 } });
      const c = actx();
      this.rate = c.sampleRate;
      this.src = c.createMediaStreamSource(this.stream);
      this.proc = c.createScriptProcessor(2048, 1, 1);
      this.chunks = []; this.rec = false; this.levels = [];
      this.proc.onaudioprocess = e => {
        const d = e.inputBuffer.getChannelData(0);
        let s = 0;
        for (let i = 0; i < d.length; i++) s += d[i] * d[i];
        const rms = Math.sqrt(s / d.length);
        if (this.rec) { this.chunks.push(new Float32Array(d)); this.levels.push(rms); }
        onLevel && onLevel(rms);
      };
      this.src.connect(this.proc);
      this.proc.connect(c.destination);
    }
    begin() { this.chunks = []; this.levels = []; this.rec = true; }
    duration() { return this.chunks.reduce((a, c) => a + c.length, 0) / (this.rate || 48000); }
    take() {
      this.rec = false;
      const wav = encodeWav(this.chunks, this.rate, 16000);
      const levels = this.levels;
      this.chunks = []; this.levels = [];
      return { wav, levels, dur: wav.size ? (wav.size - 44) / 32000 : 0 };
    }
    stop() {
      this.rec = false;
      try { this.proc && this.proc.disconnect(); this.src && this.src.disconnect(); } catch (e) {}
      this.stream && this.stream.getTracks().forEach(t => t.stop());
      this.stream = null;
    }
  }

  function encodeWav(chunks, inRate, outRate) {
    const len = chunks.reduce((a, c) => a + c.length, 0);
    const all = new Float32Array(len);
    let o = 0;
    for (const c of chunks) { all.set(c, o); o += c.length; }
    const ratio = inRate / outRate;
    const n = Math.floor(len / ratio);
    const buf = new ArrayBuffer(44 + n * 2);
    const v = new DataView(buf);
    const w = (p, s) => { for (let i = 0; i < s.length; i++) v.setUint8(p + i, s.charCodeAt(i)); };
    w(0, "RIFF"); v.setUint32(4, 36 + n * 2, true); w(8, "WAVE"); w(12, "fmt ");
    v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true);
    v.setUint32(24, outRate, true); v.setUint32(28, outRate * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true);
    w(36, "data"); v.setUint32(40, n * 2, true);
    let peak = 0;
    for (let i = 0; i < len; i++) peak = Math.max(peak, Math.abs(all[i]));
    const gain = peak > 0 && peak < 0.5 ? Math.min(4, 0.9 / peak) : 1; // sokin ovozni kuchaytirish
    for (let i = 0; i < n; i++) {
      const a = Math.floor(i * ratio), b = Math.min(len, Math.floor((i + 1) * ratio));
      let s = 0;
      for (let j = a; j < b; j++) s += all[j];
      const x = Math.max(-1, Math.min(1, (s / Math.max(1, b - a)) * gain));
      v.setInt16(44 + i * 2, x < 0 ? x * 0x8000 : x * 0x7fff, true);
    }
    return new Blob([buf], { type: "audio/wav" });
  }

  const toB64 = blob => new Promise(res => { const r = new FileReader(); r.onload = () => res(String(r.result).split(",")[1]); r.readAsDataURL(blob); });

  // ijro — AudioContext orqali (iOS/Telegram'da avtomatik ijro cheklovlarini chetlab o'tadi)
  let current = null;
  async function play(arrayBuf, onLevel) {
    const c = actx();
    const ab = await c.decodeAudioData(arrayBuf.slice ? arrayBuf.slice(0) : arrayBuf);
    return new Promise(res => {
      const src = c.createBufferSource();
      src.buffer = ab;
      const an = c.createAnalyser(); an.fftSize = 512;
      src.connect(an); an.connect(c.destination);
      const data = new Uint8Array(an.fftSize);
      let raf;
      const tick = () => {
        an.getByteTimeDomainData(data);
        let s = 0; for (let i = 0; i < data.length; i++) { const x = (data[i] - 128) / 128; s += x * x; }
        onLevel && onLevel(Math.sqrt(s / data.length));
        raf = requestAnimationFrame(tick);
      };
      src.onended = () => { cancelAnimationFrame(raf); onLevel && onLevel(0); if (current === src) current = null; res(); };
      current = src;
      src.start();
      tick();
    });
  }
  function stopPlayback() { if (current) { try { current.stop(); } catch (e) {} current = null; } }

  let speakToken = 0;
  /** matn bo'laklarini parallel ovozlashtirib, ketma-ket ijro etadi */
  async function speak(chunks, fetchTts, onLevel) {
    const my = ++speakToken;
    const jobs = chunks.map(t => fetchTts(t).catch(() => null));
    for (const j of jobs) {
      const buf = await j;
      if (my !== speakToken) return false;
      if (buf) await play(buf, onLevel);
      if (my !== speakToken) return false;
    }
    return true;
  }
  function cancelSpeak() { speakToken++; stopPlayback(); }

  function beep(freqs = [440, 480], dur = 0.35, gap = 0.12, times = 2) {
    const c = actx();
    let t = c.currentTime + 0.05;
    for (let k = 0; k < times; k++) {
      const g = c.createGain(); g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(0.06, t + 0.03); g.gain.linearRampToValueAtTime(0, t + dur);
      g.connect(c.destination);
      freqs.forEach(f => { const o = c.createOscillator(); o.frequency.value = f; o.connect(g); o.start(t); o.stop(t + dur); });
      t += dur + gap;
    }
    return new Promise(r => setTimeout(r, (t - c.currentTime) * 1000));
  }

  window.Voice = { actx, Mic, toB64, play, speak, cancelSpeak, stopPlayback, beep };
})();
