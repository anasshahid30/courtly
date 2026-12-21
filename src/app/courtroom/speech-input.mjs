/** @param {{SpeechRecognition?: unknown, webkitSpeechRecognition?: unknown}} [scope] */
export function getSpeechRecognitionConstructor(scope = globalThis) {
  return scope.SpeechRecognition || scope.webkitSpeechRecognition || null;
}

export function recognitionUpdateFromEvent(event) {
  const results = event?.results;
  if (!results) return { finalized: '', interim: '' };
  let finalized = '';
  let interim = '';
  const startIndex = Number.isInteger(event.resultIndex) ? event.resultIndex : 0;
  for (let index = startIndex; index < results.length; index += 1) {
    const result = results[index];
    const transcript = result?.[0]?.transcript ?? '';
    if (result?.isFinal) finalized += transcript;
    else interim += transcript;
  }
  // Keep the browser's transcript byte-for-byte at the JavaScript string level.
  // In particular, do not trim, normalize whitespace, or rewrite punctuation.
  return { finalized, interim };
}

export function appendRecognizedUtterance(current, finalized) {
  return `${current || ''}${finalized || ''}`;
}

export function stopMediaStream(stream) {
  stream?.getTracks?.().forEach((track) => track.stop());
}
