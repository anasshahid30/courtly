import test from 'node:test';
import assert from 'node:assert/strict';
import {
  getSpeechRecognitionConstructor,
  recognitionUpdateFromEvent,
  appendRecognizedUtterance,
  stopMediaStream,
} from '../speech-input.mjs';

test('speech recognition feature detection supports standard and WebKit APIs', () => {
  class StandardRecognition {}
  class WebkitRecognition {}
  assert.equal(getSpeechRecognitionConstructor({ SpeechRecognition: StandardRecognition }), StandardRecognition);
  assert.equal(getSpeechRecognitionConstructor({ webkitSpeechRecognition: WebkitRecognition }), WebkitRecognition);
  assert.equal(getSpeechRecognitionConstructor({}), null);
});

test('recognition update separates final and interim speech without rewriting either', () => {
  const event = {
    resultIndex: 0,
    results: [
      Object.assign([{ transcript: '  May it please, ' }], { isFinal: true }),
      Object.assign([{ transcript: 'the court  ' }], { isFinal: false }),
    ],
  };
  assert.deepEqual(recognitionUpdateFromEvent(event), {
    finalized: '  May it please, ',
    interim: 'the court  ',
  });
  assert.deepEqual(recognitionUpdateFromEvent({ results: [] }), { finalized: '', interim: '' });
});

test('recognition update honors resultIndex so unchanged earlier results are not submitted twice', () => {
  const event = {
    resultIndex: 1,
    results: [
      Object.assign([{ transcript: 'earlier phrase' }], { isFinal: true }),
      Object.assign([{ transcript: 'second phrase.' }], { isFinal: true }),
    ],
  };
  assert.deepEqual(recognitionUpdateFromEvent(event), { finalized: 'second phrase.', interim: '' });
});

test('separate finalized speech chunks are combined without editing recognized text', () => {
  assert.equal(appendRecognizedUtterance('I would like to ', 'thank you'), 'I would like to thank you');
  assert.equal(appendRecognizedUtterance('', '  May it please, '), '  May it please, ');
});

test('continuous speech updates the shared editable draft without automatic submission', async () => {
  const { readFileSync } = await import('node:fs');
  const { fileURLToPath } = await import('node:url');
  const page = readFileSync(fileURLToPath(new URL('../page.tsx', import.meta.url)), 'utf8');
  assert.match(page, /value=\{inputText\}/);
  assert.match(page, /data-testid=\"typed-submission\"/);
  assert.match(page, /Recording continuously/);
  assert.match(page, /Stop & transcribe/);
  assert.match(page, /Append recognized words/);
  assert.match(page, /type=\"submit\"/);
  assert.doesNotMatch(page, /Submit Reviewed Speech/);
  assert.match(page, /AUDIO_SEGMENT_DURATION_MS/);
  assert.match(page, /shouldTakeTranscriptionSnapshot/);
  assert.match(page, /httpCourtroomService\.transcribeAudio/);
  const retryHandler = page.slice(page.indexOf('const handleRetryAiResponse'), page.indexOf('const handleFinishProceeding'));
  assert.match(retryHandler, /httpCourtroomService\.orchestrate/);
  assert.doesNotMatch(retryHandler, /httpCourtroomService\.postTurn/);
});

test('speaker animation follows the turn currently speaking, not the last active-speaker state', async () => {
  const { readFileSync } = await import('node:fs');
  const { fileURLToPath } = await import('node:url');
  const page = readFileSync(fileURLToPath(new URL('../page.tsx', import.meta.url)), 'utf8');
  assert.match(page, /const currentlySpeakingSpeakerId = liveTranscript\.find\(\(entry\) => entry\.id === speakingTurnId\)\?\.speakerId/);
  assert.match(page, /const judgeIsSpeaking = currentlySpeakingSpeakerId === 'part-judge'/);
  assert.match(page, /const counselIsSpeaking = currentlySpeakingSpeakerId === 'part-opp-counsel'/);
  assert.match(page, /judgeIsSpeaking && \(/);
  assert.doesNotMatch(page, /speakingTurnId && activeSpeakerId === 'part-judge'/);
});

test('all media tracks are stopped after recording cleanup', () => {
  const stopped = [];
  const stream = { getTracks: () => [
    { stop: () => stopped.push('audio-1') },
    { stop: () => stopped.push('audio-2') },
  ] };
  stopMediaStream(stream);
  assert.deepEqual(stopped, ['audio-1', 'audio-2']);
  assert.doesNotThrow(() => stopMediaStream(null));
});
