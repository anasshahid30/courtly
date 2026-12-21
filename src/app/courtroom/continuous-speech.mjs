export const AUDIO_SEGMENT_DURATION_MS = 30_000;
export const TRANSCRIPTION_SNAPSHOT_INTERVAL_MS = 10_000;
export const MAX_CONTINUOUS_RECORDING_MS = 10 * 60_000;
export const MAX_AUDIO_SEGMENT_BYTES = 10 * 1024 * 1024;

export function combineRecorderChunks(chunks, mimeType = 'audio/webm') {
  const nonEmptyChunks = chunks.filter((chunk) => chunk && chunk.size > 0);
  return nonEmptyChunks.length ? new Blob(nonEmptyChunks, { type: mimeType }) : null;
}

function wordTokens(text) {
  return [...text.matchAll(/\S+/gu)].map((match) => ({ text: match[0], index: match.index ?? 0 }));
}

function comparableWord(word) {
  return word.toLocaleLowerCase().replace(/[^\p{L}\p{N}']/gu, '');
}

export function appendTranscriptWithoutOverlap(existing, next) {
  const left = String(existing ?? '').trimEnd();
  const right = String(next ?? '').trim();
  if (!left) return right;
  if (!right) return left;
  const leftWords = wordTokens(left);
  const rightWords = wordTokens(right);
  const maximum = Math.min(12, leftWords.length, rightWords.length);
  let overlap = 0;
  for (let count = maximum; count > 0; count -= 1) {
    const suffix = leftWords.slice(-count).map((word) => comparableWord(word.text));
    const prefix = rightWords.slice(0, count).map((word) => comparableWord(word.text));
    if (suffix.every((word, index) => word && word === prefix[index])) {
      overlap = count;
      break;
    }
  }
  const remaining = overlap ? right.slice(rightWords[overlap - 1].index + rightWords[overlap - 1].text.length).trimStart() : right;
  if (!remaining) return left;
  const needsSpace = !/\s$/u.test(left) && !/^[,.;:!?%)\]}]/u.test(remaining);
  return `${left}${needsSpace ? ' ' : ''}${remaining}`;
}

/** Keep only the newest cumulative transcription for each independently recorded segment. */
export function mergeTranscriptSegments(segments) {
  const newest = new Map();
  for (const segment of segments) {
    if (!segment || !Number.isInteger(segment.segmentIndex) || !Number.isInteger(segment.revision)) continue;
    const current = newest.get(segment.segmentIndex);
    if (!current || segment.revision >= current.revision) newest.set(segment.segmentIndex, segment);
  }
  return [...newest.values()]
    .sort((a, b) => a.segmentIndex - b.segmentIndex)
    .reduce((text, segment) => appendTranscriptWithoutOverlap(text, segment.text), '');
}

export function appendSpeechToDraft(baseDraft, speech) {
  return appendTranscriptWithoutOverlap(baseDraft, speech);
}

export function applyProgressiveTranscript({ baseDraft, speech, currentDraft, lastAutoDraft }) {
  const generatedDraft = appendSpeechToDraft(baseDraft, speech);
  if (currentDraft === lastAutoDraft) {
    return { draft: generatedDraft, lastAutoDraft: generatedDraft, pendingSpeech: '' };
  }
  return { draft: currentDraft, lastAutoDraft: generatedDraft, pendingSpeech: speech };
}

export function isExpectedNoSpeechError(error) {
  if (error?.status !== 422) return false;
  const messages = [error.message, error.responseBody].filter(Boolean).join(' ');
  return /no english speech was detected/iu.test(messages);
}

export function shouldTakeTranscriptionSnapshot(segmentElapsedMs, lastSnapshotAtMs) {
  return segmentElapsedMs - lastSnapshotAtMs >= TRANSCRIPTION_SNAPSHOT_INTERVAL_MS;
}
