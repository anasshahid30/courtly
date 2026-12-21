export interface PresentationCameraSessionOwner {
  updateContext(input: { sessionId: string | number | null; hearingActive: boolean; hearingCompleted: boolean }): void;
  getStream(sessionId: string | number): MediaStream | null;
  getLastReleaseReason(sessionId: string | number): string | null;
  attach(sessionId: string | number, stream: MediaStream): { attached: boolean; stream: MediaStream | null; reason: string };
  acquire(sessionId: string | number, createStream: () => Promise<MediaStream>): Promise<{ stream: MediaStream | null; reason: string }>;
  release(reason: string, expectedSessionId?: string | number): boolean;
  dispose(reason?: string): boolean;
  isEnabled(sessionId: string | number): boolean;
}
export function createPresentationCameraSessionOwner(onLifecycleEvent?: (event: { event: string; reason: string; trackCount: number; sessionId: string | null }) => void): PresentationCameraSessionOwner;
