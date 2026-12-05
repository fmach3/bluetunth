/**
 * HandsFreeVoice — continuous hands-free STT/TTS loop for BlueTunth
 *
 * Flow (once activated):
 *   AudioContext VAD → speech detected → MediaRecorder captures →
 *   silence detected → send to Whisper STT → AI response → TTS playback →
 *   auto-resume listening (skips VAD while TTS is playing)
 *
 * No manual start/stop per utterance. One toggle button runs the whole loop.
 */

class HandsFreeVoice {
  constructor(opts = {}) {
    // VAD thresholds
    this.SPEECH_THRESHOLD  = opts.speechThreshold  || 18;   // RMS level to start recording
    this.SILENCE_THRESHOLD = opts.silenceThreshold || 12;   // RMS level considered silence
    this.SILENCE_DURATION  = opts.silenceDuration  || 1400; // ms of silence before cutting
    this.MIN_SPEECH_MS     = opts.minSpeechMs      || 400;  // ignore clips shorter than this
    this.MAX_RECORD_MS     = opts.maxRecordMs      || 15000; // safety cap

    // State
    this.active      = false;   // hands-free mode on/off
    this.recording   = false;   // currently capturing audio
    this.speaking    = false;   // TTS is playing — pause VAD
    this.processing  = false;   // waiting for STT/AI

    // Audio objects
    this._stream       = null;
    this._ctx          = null;
    this._analyser     = null;
    this._recorder     = null;
    this._chunks       = [];
    this._vadTimer     = null;   // requestAnimationFrame handle
    this._silenceStart = null;
    this._speechStart  = null;
    this._recTimeout   = null;

    // Callbacks — set by the page
    this.onStatusChange = null;  // (msg, cssClass) => void
    this.onTranscript   = null;  // (text) => void — called with final STT text
    this.onError        = null;  // (msg) => void
  }

  // ── Public API ──────────────────────────────────────────────────────────────

  async start() {
    if (this.active) return;
    try {
      this._stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, sampleRate: 16000 }
      });
    } catch (e) {
      this._error('Mic access denied: ' + e.message);
      return false;
    }

    this._ctx      = new AudioContext();
    const source   = this._ctx.createMediaStreamSource(this._stream);
    this._analyser = this._ctx.createAnalyser();
    this._analyser.fftSize      = 512;
    this._analyser.smoothingTimeConstant = 0.4;
    source.connect(this._analyser);

    this.active = true;
    this._status('👂 Listening...', 'listening');
    this._vadLoop();
    return true;
  }

  stop() {
    this.active    = false;
    this.recording = false;
    this.speaking  = false;
    this.processing = false;
    cancelAnimationFrame(this._vadTimer);
    clearTimeout(this._recTimeout);
    if (this._recorder && this._recorder.state !== 'inactive') {
      this._recorder.stop();
    }
    this._stream?.getTracks().forEach(t => t.stop());
    if (this._ctx?.state !== 'closed') this._ctx?.close();
    this._ctx = this._analyser = this._stream = this._recorder = null;
    this._status('', 'idle');
  }

  /** Call this when TTS audio begins playing */
  ttsBegan() {
    this.speaking = true;
    if (this.recording) this._stopRecording(false); // discard any overlap
    this._status('🔊 Speaking...', 'speaking');
  }

  /** Call this when TTS audio finishes */
  ttsEnded() {
    this.speaking   = false;
    this.processing = false;
    if (this.active) {
      this._status('👂 Listening...', 'listening');
      this._vadLoop();
    }
  }

  // ── VAD loop ────────────────────────────────────────────────────────────────

  _vadLoop() {
    if (!this.active || this.speaking || this.processing) return;

    const buf = new Uint8Array(this._analyser.fftSize);
    const tick = () => {
      if (!this.active || this.speaking || this.processing) return;

      this._analyser.getByteTimeDomainData(buf);
      const rms = this._rms(buf);

      if (!this.recording) {
        if (rms > this.SPEECH_THRESHOLD) {
          this._speechStart = this._speechStart || Date.now();
          // Require 200ms of consistent speech before starting to avoid pops
          if (Date.now() - this._speechStart > 200) {
            this._startRecording();
          }
        } else {
          this._speechStart = null;
        }
      } else {
        // Already recording
        if (rms < this.SILENCE_THRESHOLD) {
          this._silenceStart = this._silenceStart || Date.now();
          if (Date.now() - this._silenceStart >= this.SILENCE_DURATION) {
            this._stopRecording(true); // commit this utterance
            return;
          }
        } else {
          this._silenceStart = null;
        }
      }

      this._vadTimer = requestAnimationFrame(tick);
    };

    this._vadTimer = requestAnimationFrame(tick);
  }

  _rms(buf) {
    let sum = 0;
    for (let i = 0; i < buf.length; i++) {
      const s = (buf[i] - 128) / 128;
      sum += s * s;
    }
    return Math.sqrt(sum / buf.length) * 100;
  }

  _startRecording() {
    if (this.recording) return;
    this.recording     = true;
    this._silenceStart = null;
    this._chunks       = [];

    const mimeType = MediaRecorder.isTypeSupported('audio/webm;codecs=opus')
      ? 'audio/webm;codecs=opus' : 'audio/webm';

    this._recorder = new MediaRecorder(this._stream, { mimeType });
    this._recorder.ondataavailable = e => { if (e.data.size > 0) this._chunks.push(e.data); };
    this._recorder.onstop = () => this._onRecorderStop();
    this._recorder.start(100); // collect in 100ms chunks

    this._status('🔴 Hearing you...', 'recording');

    // Safety cap
    this._recTimeout = setTimeout(() => {
      if (this.recording) this._stopRecording(true);
    }, this.MAX_RECORD_MS);
  }

  _stopRecording(commit) {
    if (!this.recording) return;
    this.recording = false;
    this._silenceStart = null;
    clearTimeout(this._recTimeout);
    this._commitOnStop = commit;
    if (this._recorder && this._recorder.state !== 'inactive') {
      this._recorder.stop();
    }
  }

  async _onRecorderStop() {
    if (!this._commitOnStop || !this.active) {
      this._chunks = [];
      if (this.active && !this.speaking) this._vadLoop();
      return;
    }

    const blob = new Blob(this._chunks, { type: 'audio/webm' });
    this._chunks = [];

    // Too short? Ignore.
    if (blob.size < 1500) {
      if (this.active && !this.speaking) {
        this._status('👂 Listening...', 'listening');
        this._vadLoop();
      }
      return;
    }

    this.processing = true;
    this._status('⏳ Transcribing...', 'processing');

    await this._sendForSTT(blob);
  }

  async _sendForSTT(blob) {
    const fd = new FormData();
    fd.append('audio', blob, 'utterance.webm');
    try {
      const r   = await fetch('/api/ai/stt', { method: 'POST', body: fd });
      const d   = await r.json();
      const txt = (d.text || '').trim();
      if (!txt) {
        this._status('👂 Listening...', 'listening');
        this.processing = false;
        if (this.active && !this.speaking) this._vadLoop();
        return;
      }
      this._status(`🗣 "${txt.slice(0, 60)}${txt.length > 60 ? '…' : ''}"`, 'heard');
      this.onTranscript?.(txt);
      // onTranscript is responsible for calling AI and then calling ttsBegan/ttsEnded
    } catch (e) {
      this._error('STT error: ' + e.message);
      this.processing = false;
      if (this.active && !this.speaking) {
        setTimeout(() => { this._status('👂 Listening...', 'listening'); this._vadLoop(); }, 1500);
      }
    }
  }

  _status(msg, cls) { this.onStatusChange?.(msg, cls); }
  _error(msg)       { this.onError?.(msg); this._status('❌ ' + msg, 'error'); }
}

// Singleton
window.handsFreeVoice = new HandsFreeVoice();
