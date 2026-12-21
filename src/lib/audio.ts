// Courtly voice playback uses the browser speech engine. Text remains authoritative when playback is unavailable.
import { CourtlySpeechPlayback, type CourtlySpeechRole, type CourtlySpeechStatus } from './courtly-speech.mjs';

class CourtlySpeechService {
  private playback: CourtlySpeechPlayback | null = null;

  constructor() {
    if (typeof window === 'undefined' || !('speechSynthesis' in window)) return;
    this.playback = new CourtlySpeechPlayback({
      synth: window.speechSynthesis,
      makeUtterance: (text) => new SpeechSynthesisUtterance(text),
    });
    const loadVoices = () => this.playback?.setVoices(window.speechSynthesis.getVoices());
    loadVoices();
    window.speechSynthesis.addEventListener?.('voiceschanged', loadVoices);
    if (!window.speechSynthesis.addEventListener) window.speechSynthesis.onvoiceschanged = loadVoices;
  }

  public speak(
    text: string,
    role: CourtlySpeechRole,
    onStart?: () => void,
    onEnd?: () => void,
    onUnavailable?: () => void,
  ): boolean {
    if (!this.playback) {
      onUnavailable?.();
      return false;
    }
    return this.playback.speak(text, role, onStart, onEnd, onUnavailable);
  }

  public setMuted(muted: boolean) {
    this.playback?.setMuted(muted);
  }

  public cancel() {
    this.playback?.cancel();
  }

  public isBusy() {
    return this.playback?.isBusy() ?? false;
  }

  public getStatus(): CourtlySpeechStatus {
    return this.playback?.status ?? 'unavailable';
  }

  public subscribe(listener: (status: CourtlySpeechStatus, queuedCount: number) => void) {
    return this.playback?.subscribe(listener) ?? (() => undefined);
  }
}

export const speechService = new CourtlySpeechService();
