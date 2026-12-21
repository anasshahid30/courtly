const ROLE_SETTINGS = {
  judge: { pitch: 0.84, rate: 0.94 },
  opposing_counsel: { pitch: 1.08, rate: 1.02 },
  witness: { pitch: 0.98, rate: 0.94 },
  client: { pitch: 1.02, rate: 0.96 },
  student: { pitch: 1, rate: 1 },
};

export function chooseEnglishVoice(voices, role) {
  const english = (voices ?? []).filter((voice) => /\ben[-_](?:gb|us|au|ca)\b/iu.test(voice.lang));
  if (!english.length) return null;
  if (role === 'opposing_counsel' && english.length > 1) return english[1];
  if (role === 'witness' && english.length > 2) return english[2];
  if (role === 'client' && english.length > 3) return english[3];
  return english[0];
}

export class CourtlySpeechPlayback {
  constructor({ synth = globalThis.speechSynthesis, makeUtterance = (text) => new globalThis.SpeechSynthesisUtterance(text) } = {}) {
    this.synth = synth ?? null;
    this.makeUtterance = makeUtterance;
    this.voices = this.synth?.getVoices?.() ?? [];
    this.queue = [];
    this.active = null;
    this.muted = false;
    this.listeners = new Set();
  }

  get status() {
    if (!this.synth || typeof this.makeUtterance !== 'function') return 'unavailable';
    if (this.muted) return 'muted';
    if (this.active?.started) return 'speaking';
    if (this.active || this.queue.length) return 'queued';
    return 'idle';
  }

  get queuedCount() { return this.queue.length; }
  isBusy() { return Boolean(this.active || this.queue.length); }

  subscribe(listener) {
    this.listeners.add(listener);
    listener(this.status, this.queuedCount);
    return () => this.listeners.delete(listener);
  }

  setVoices(voices) {
    this.voices = Array.isArray(voices) ? voices : [];
  }

  setMuted(muted) {
    this.muted = Boolean(muted);
    if (this.muted) this.cancel();
    this.notify();
  }

  speak(text, role, onStart, onEnd, onUnavailable) {
    const cleanText = String(text ?? '').trim();
    if (!cleanText) return false;
    if (!this.synth || typeof this.makeUtterance !== 'function' || this.muted) {
      onUnavailable?.();
      return false;
    }
    this.queue.push({ text: cleanText, role: ROLE_SETTINGS[role] ? role : 'witness', onStart, onEnd, onUnavailable });
    this.notify();
    this.playNext();
    return true;
  }

  cancel() {
    const current = this.active;
    this.active = null;
    this.queue = [];
    try { this.synth?.cancel?.(); } catch { /* Cancellation is best effort; text stays available. */ }
    current?.onEnd?.();
    this.notify();
  }

  notify() {
    const status = this.status;
    for (const listener of this.listeners) listener(status, this.queuedCount);
  }

  playNext() {
    if (this.active || this.muted || !this.synth || !this.queue.length) return;
    const item = this.queue.shift();
    let utterance;
    try {
      utterance = this.makeUtterance(item.text);
      const settings = ROLE_SETTINGS[item.role] ?? ROLE_SETTINGS.witness;
      utterance.pitch = settings.pitch;
      utterance.rate = settings.rate;
      utterance.volume = 0.9;
      utterance.voice = chooseEnglishVoice(this.voices, item.role) ?? null;
    } catch {
      item.onUnavailable?.();
      this.notify();
      this.playNext();
      return;
    }
    const active = { ...item, utterance, started: false };
    this.active = active;
    utterance.onstart = () => {
      if (this.active !== active) return;
      active.started = true;
      active.onStart?.();
      this.notify();
    };
    const finish = (failed) => {
      if (this.active !== active) return;
      this.active = null;
      if (failed) active.onUnavailable?.();
      active.onEnd?.();
      this.notify();
      this.playNext();
    };
    utterance.onend = () => finish(false);
    utterance.onerror = () => finish(true);
    this.notify();
    try {
      this.synth.speak(utterance);
    } catch {
      finish(true);
    }
  }
}
