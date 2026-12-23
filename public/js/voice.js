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

  // ------------------------------------------------------------------ ElevenLabs jonli call-markaz (WebSocket)
  const b64ToBytes = b => { const s = atob(b); const u = new Uint8Array(s.length); for (let i = 0; i < s.length; i++) u[i] = s.charCodeAt(i); return u; };
  const bytesToB64 = u => { let s = ""; for (let i = 0; i < u.length; i += 0x8000) s += String.fromCharCode.apply(null, u.subarray(i, i + 0x8000)); return btoa(s); };

  class LiveCall {
    /** h: { onState(st), onUser(text), onAgent(text), onLevel(rms), onEnd(reason), onError(msg) } */
    constructor(url, lang, h) { this.url = url; this.lang = lang; this.h = h; this.muted = false; this.srcs = new Set(); this.next = 0; this.outRate = 16000; this.closed = false; }
    async start() {
      const c = actx();
      this.stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 } });
      this.an = c.createAnalyser(); this.an.fftSize = 512; this.an.connect(c.destination);
      this.ws = new WebSocket(this.url);
      this.ws.onopen = () => this.ws.send(JSON.stringify({ type: "conversation_initiation_client_data", conversation_config_override: { agent: { language: this.lang } } }));
      this.ws.onmessage = e => this.onMsg(JSON.parse(e.data));
      this.ws.onerror = () => this.h.onError && this.h.onError("WebSocket");
      this.ws.onclose = ev => { if (!this.closed) { this.closed = true; this.cleanup(); this.h.onEnd && this.h.onEnd(ev.reason || "closed"); } };
      // mikrofon → 16 kHz PCM16 → ~250 ms bo'laklar
      this.src = c.createMediaStreamSource(this.stream);
      this.proc = c.createScriptProcessor(2048, 1, 1);
      const ratio = c.sampleRate / 16000;
      let pend = [], pendLen = 0, carry = 0;
      this.proc.onaudioprocess = ev => {
        const d = ev.inputBuffer.getChannelData(0);
        let sum = 0; for (let i = 0; i < d.length; i++) sum += d[i] * d[i];
        if (!this.speakingNow()) this.h.onLevel && this.h.onLevel(this.muted ? 0 : Math.sqrt(sum / d.length) * 1.6);
        if (!this.ready || this.ws.readyState !== 1) return;
        const out = [];
        for (let t = carry; t < d.length; t += ratio) out.push(this.muted ? 0 : d[Math.floor(t)]);
        carry = (carry + out.length * ratio) - d.length;
        const pcm = new Int16Array(out.length);
        for (let i = 0; i < out.length; i++) { const x = Math.max(-1, Math.min(1, out[i])); pcm[i] = x < 0 ? x * 0x8000 : x * 0x7fff; }
        pend.push(pcm); pendLen += pcm.length;
        if (pendLen >= 4000) {
          const all = new Int16Array(pendLen); let o = 0; for (const p of pend) { all.set(p, o); o += p.length; }
          pend = []; pendLen = 0;
          this.ws.send(JSON.stringify({ user_audio_chunk: bytesToB64(new Uint8Array(all.buffer)) }));
        }
      };
      this.src.connect(this.proc); this.proc.connect(c.destination);
      this.levelLoop();
    }
    speakingNow() { return this.srcs.size > 0; }
    levelLoop() {
      if (this.closed) return;
      if (this.speakingNow()) {
        const data = new Uint8Array(this.an.fftSize); this.an.getByteTimeDomainData(data);
        let s = 0; for (let i = 0; i < data.length; i++) { const x = (data[i] - 128) / 128; s += x * x; }
        this.h.onLevel && this.h.onLevel(Math.sqrt(s / data.length));
      }
      requestAnimationFrame(() => this.levelLoop());
    }
    onMsg(m) {
      switch (m.type) {
        case "conversation_initiation_metadata": {
          const f = (m.conversation_initiation_metadata_event || {}).agent_output_audio_format || "pcm_16000";
          this.outRate = parseInt(f.split("_")[1], 10) || 16000;
          this.ready = true; this.h.onState && this.h.onState("listen"); break;
        }
        case "audio": this.playPcm((m.audio_event || {}).audio_base_64); break;
        case "agent_response": this.h.onAgent && this.h.onAgent((m.agent_response_event || {}).agent_response || ""); break;
        case "user_transcript": this.h.onUser && this.h.onUser((m.user_transcription_event || {}).user_transcript || ""); this.h.onState && this.h.onState("think"); break;
        case "interruption": this.flush(); this.h.onState && this.h.onState("listen"); break;
        case "ping": {
          const ev = m.ping_event || {};
          setTimeout(() => this.ws.readyState === 1 && this.ws.send(JSON.stringify({ type: "pong", event_id: ev.event_id })), ev.ping_ms || 0);
          break;
        }
      }
    }
    playPcm(b64) {
      if (!b64) return;
      const c = actx(), u = b64ToBytes(b64);
      const n = u.length >> 1, dv = new DataView(u.buffer);
      if (!n) return;
      const buf = c.createBuffer(1, n, this.outRate), ch = buf.getChannelData(0);
      for (let i = 0; i < n; i++) ch[i] = dv.getInt16(i * 2, true) / 0x8000;
      const src = c.createBufferSource(); src.buffer = buf; src.connect(this.an);
      const t = Math.max(c.currentTime + 0.03, this.next);
      src.start(t); this.next = t + buf.duration;
      this.srcs.add(src);
      this.h.onState && this.h.onState("speak");
      src.onended = () => { this.srcs.delete(src); if (!this.srcs.size && !this.closed) { this.h.onLevel && this.h.onLevel(0); this.h.onState && this.h.onState("listen"); } };
    }
    flush() { for (const s of this.srcs) { try { s.stop(); } catch (e) {} } this.srcs.clear(); this.next = 0; }
    setMuted(v) { this.muted = v; }
    cleanup() {
      this.flush();
      try { this.proc && this.proc.disconnect(); this.src && this.src.disconnect(); this.an && this.an.disconnect(); } catch (e) {}
      this.stream && this.stream.getTracks().forEach(t => t.stop());
    }
    stop() { if (this.closed) return; this.closed = true; try { this.ws && this.ws.close(); } catch (e) {} this.cleanup(); }
  }

  window.Voice = { actx, Mic, toB64, play, speak, cancelSpeak, stopPlayback, beep, LiveCall };
})();
