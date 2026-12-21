export function classifySessionRestoration({ session, userId, activeMarker = false, transcriptLength = 0 }) {
  if (!session) return 'invalid';
  if (String(session.userId) !== String(userId)) return 'invalid';
  if (session.status === 'completed') return 'completed';
  return activeMarker || Number(session.currentStageIndex || 0) > 0 || transcriptLength > 0
    ? 'resume'
    : 'docket';
}

export function shouldBeginInitialHearing({ session, activeMarker = false, transcriptLength = 0 }) {
  return Boolean(
    session &&
    session.status !== 'completed' &&
    Number(session.currentStageIndex || 0) === 0 &&
    transcriptLength === 0 &&
    activeMarker
  );
}

export function hasInitialJudgeInstruction(result) {
  return Boolean(result?.turns_generated?.some(
    (turn) => turn?.speaker_type === 'judge' && typeof turn.text === 'string' && turn.text.trim().length > 0,
  ));
}

export function isActiveSessionId(expectedId, activeSessionId, guestSessionId) {
  if (!expectedId) return false;
  return String(expectedId) === String(activeSessionId || '')
    || String(expectedId) === String(guestSessionId || '');
}

/** Keep a persisted session candidate only when it belongs to the backend-validated user.
 * The candidate is still verified by the owner-protected session endpoint before use.
 */
export function retainOwnedSession({ user, validatedSession, activeSession, guestSession }) {
  const candidates = [validatedSession, activeSession, guestSession];
  return candidates.find((candidate) =>
    candidate && user && String(candidate.userId) === String(user.id)
  ) || null;
}

export function uniqueTranscriptInOrder(entries) {
  const seen = new Set();
  return entries.filter((entry) => {
    const id = String(entry.id);
    if (seen.has(id)) return false;
    seen.add(id);
    return true;
  });
}
