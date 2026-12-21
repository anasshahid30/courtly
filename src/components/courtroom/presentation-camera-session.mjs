const STOP_REASONS = new Set([
  'user-disabled',
  'courtroom-left',
  'hearing-ended',
  'session-changed',
  'track-ended',
  'startup-failure',
  'permission-revoked',
  'device-unavailable',
  'unrecoverable-error',
  'cancelled-start',
]);

const sameSession = (left, right) => left != null && right != null && String(left) === String(right);

export function createPresentationCameraSessionOwner(onLifecycleEvent = () => {}) {
  let sessionId = null;
  let hearingActive = false;
  let hearingCompleted = false;
  let stream = null;
  let disposed = false;
  let acquisition = null;
  let acquisitionGeneration = 0;
  let lastReleaseReason = null;
  let lastReleaseSessionId = null;
  const endedListeners = new Map();

  const emit = (event, reason, trackCount = 0) => {
    try {
      onLifecycleEvent({ event, reason, trackCount, sessionId });
    } catch {
      // Diagnostics must not change camera resource ownership.
    }
  };

  const release = (reason, expectedSessionId) => {
    if (!STOP_REASONS.has(reason)) throw new TypeError(`Unsupported camera shutdown reason: ${String(reason)}`);
    if (expectedSessionId != null && !sameSession(sessionId, expectedSessionId)) return false;
    acquisitionGeneration += 1;
    acquisition = null;
    const current = stream;
    lastReleaseReason = reason;
    lastReleaseSessionId = sessionId;
    if (!current) return false;
    stream = null;
    const listeners = endedListeners.get(current);
    if (listeners) {
      for (const [track, listener] of listeners) track.removeEventListener('ended', listener);
      endedListeners.delete(current);
    }
    emit('stream-released', reason, current.getTracks().length);
    for (const track of current.getTracks()) {
      if (track.readyState !== 'ended') track.stop();
    }
    return true;
  };

  const getStream = (requestedSessionId) => {
    if (!sameSession(sessionId, requestedSessionId) || !stream) return null;
    if (stream.getTracks().length === 0 || stream.getTracks().every((track) => track.readyState === 'ended')) {
      release('track-ended', requestedSessionId);
      return null;
    }
    return stream;
  };

  return {
    updateContext(next) {
      if (disposed) return;
      const nextSessionId = next?.sessionId == null ? null : String(next.sessionId);
      const nextHearingActive = next?.hearingActive === true;
      const nextHearingCompleted = next?.hearingCompleted === true;
      if (sessionId !== null && nextSessionId !== sessionId) {
        release(nextSessionId === null ? 'courtroom-left' : 'session-changed');
      } else if (stream && ((hearingActive && !nextHearingActive) || nextHearingCompleted)) {
        release('hearing-ended');
      }
      sessionId = nextSessionId;
      hearingActive = nextHearingActive;
      hearingCompleted = nextHearingCompleted;
    },
    getStream,
    getLastReleaseReason(requestedSessionId) {
      return sameSession(lastReleaseSessionId, requestedSessionId) ? lastReleaseReason : null;
    },
    attach(requestedSessionId, candidateStream) {
      if (disposed || !hearingActive || hearingCompleted || !sameSession(sessionId, requestedSessionId) || !candidateStream) {
        return { attached: false, stream: null, reason: disposed ? 'courtroom-left' : 'hearing-ended' };
      }
      const existing = getStream(requestedSessionId);
      if (existing) return { attached: false, stream: existing, reason: 'existing-stream' };
      stream = candidateStream;
      lastReleaseReason = null;
      lastReleaseSessionId = null;
      const listeners = new Map();
      for (const track of candidateStream.getTracks()) {
        const onEnded = () => release('track-ended', requestedSessionId);
        track.addEventListener('ended', onEnded, { once: true });
        listeners.set(track, onEnded);
      }
      endedListeners.set(candidateStream, listeners);
      emit('stream-attached', 'camera-enabled', candidateStream.getTracks().length);
      return { attached: true, stream: candidateStream, reason: 'camera-enabled' };
    },
    async acquire(requestedSessionId, createStream) {
      const existing = getStream(requestedSessionId);
      if (existing) return { stream: existing, reason: 'existing-stream' };
      if (disposed || !hearingActive || hearingCompleted || !sameSession(sessionId, requestedSessionId)) {
        return { stream: null, reason: 'hearing-ended' };
      }
      if (acquisition) return acquisition;
      const generation = ++acquisitionGeneration;
      const pending = (async () => {
        const candidate = await createStream();
        if (generation !== acquisitionGeneration || disposed || !hearingActive || hearingCompleted || !sameSession(sessionId, requestedSessionId)) {
          for (const track of candidate.getTracks()) if (track.readyState !== 'ended') track.stop();
          return { stream: null, reason: 'cancelled-start' };
        }
        const result = this.attach(requestedSessionId, candidate);
        if (!result.attached && result.stream !== candidate) {
          for (const track of candidate.getTracks()) if (track.readyState !== 'ended') track.stop();
        }
        return { stream: result.stream, reason: result.reason };
      })();
      acquisition = pending;
      try {
        return await pending;
      } finally {
        if (acquisition === pending) acquisition = null;
      }
    },
    release(reason, expectedSessionId) {
      return release(reason, expectedSessionId);
    },
    dispose(reason = 'courtroom-left') {
      if (disposed) return false;
      release(reason);
      disposed = true;
      sessionId = null;
      hearingActive = false;
      hearingCompleted = false;
      return true;
    },
    isEnabled(requestedSessionId) {
      return Boolean(getStream(requestedSessionId));
    },
  };
}
