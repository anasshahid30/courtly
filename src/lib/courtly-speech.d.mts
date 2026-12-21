export type CourtlySpeechRole = 'judge' | 'opposing_counsel' | 'witness' | 'client' | 'student';
export type CourtlySpeechStatus = 'unavailable' | 'muted' | 'idle' | 'queued' | 'speaking';
export function chooseEnglishVoice(voices: SpeechSynthesisVoice[], role: CourtlySpeechRole): SpeechSynthesisVoice | null;
export class CourtlySpeechPlayback {
  constructor(options?: { synth?: SpeechSynthesis | null; makeUtterance?: (text: string) => SpeechSynthesisUtterance });
  readonly status: CourtlySpeechStatus;
  readonly queuedCount: number;
  isBusy(): boolean;
  subscribe(listener: (status: CourtlySpeechStatus, queuedCount: number) => void): () => void;
  setVoices(voices: SpeechSynthesisVoice[]): void;
  setMuted(muted: boolean): void;
  speak(text: string, role: CourtlySpeechRole, onStart?: () => void, onEnd?: () => void, onUnavailable?: () => void): boolean;
  cancel(): void;
}
