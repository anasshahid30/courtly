import test from 'node:test';
import assert from 'node:assert/strict';
import { CourtlySpeechPlayback, chooseEnglishVoice } from '../courtly-speech.mjs';

function fakeEngine() {
  const played = [];
  return {
    played,
    synth: {
      getVoices: () => [],
      speak: (utterance) => played.push(utterance),
      cancel: () => {},
    },
    makeUtterance: (text) => ({ text, pitch: 1, rate: 1, volume: 1, onstart: null, onend: null, onerror: null }),
  };
}

test('AI responses play in order and the speaking status begins only on actual playback start', () => {
  const engine = fakeEngine();
  const playback = new CourtlySpeechPlayback(engine);
  const events = [];
  playback.speak('Judge turn', 'judge', () => events.push('judge-start'), () => events.push('judge-end'));
  playback.speak('Counsel turn', 'opposing_counsel', () => events.push('counsel-start'));
  assert.equal(engine.played.length, 1);
  assert.equal(playback.status, 'queued');
  engine.played[0].onstart();
  assert.equal(playback.status, 'speaking');
  engine.played[0].onend();
  assert.equal(engine.played.length, 2);
  engine.played[1].onstart();
  engine.played[1].onend();
  assert.deepEqual(events, ['judge-start', 'judge-end', 'counsel-start']);
  assert.equal(playback.status, 'idle');
});

test('voice errors advance the queue and report playback unavailability', () => {
  const engine = fakeEngine();
  const playback = new CourtlySpeechPlayback(engine);
  let unavailable = 0;
  playback.speak('First', 'witness', undefined, undefined, () => unavailable += 1);
  playback.speak('Second', 'client');
  engine.played[0].onerror();
  assert.equal(unavailable, 1);
  assert.equal(engine.played.length, 2);
  engine.played[1].onend();
  assert.equal(playback.status, 'idle');
});

test('mute and stop cancel active playback and queued speech without fake completion', () => {
  const engine = fakeEngine();
  let canceled = 0;
  engine.synth.cancel = () => canceled += 1;
  const playback = new CourtlySpeechPlayback(engine);
  playback.speak('Active', 'judge');
  playback.speak('Queued', 'witness');
  playback.setMuted(true);
  assert.equal(canceled, 1);
  assert.equal(playback.status, 'muted');
  assert.equal(playback.isBusy(), false);
  playback.setMuted(false);
  assert.equal(playback.status, 'idle');
});

test('role selection chooses distinct available English voices and tolerates no English voice', () => {
  const voices = [
    { name: 'UK one', lang: 'en-GB' }, { name: 'US two', lang: 'en-US' },
    { name: 'AU three', lang: 'en-AU' },
  ];
  assert.equal(chooseEnglishVoice(voices, 'judge').name, 'UK one');
  assert.equal(chooseEnglishVoice(voices, 'opposing_counsel').name, 'US two');
  assert.equal(chooseEnglishVoice(voices, 'witness').name, 'AU three');
  assert.equal(chooseEnglishVoice([{ name: 'Other', lang: 'fr-FR' }], 'judge'), null);
});

test('microphone coordination can check queued and current playback', () => {
  const engine = fakeEngine();
  const playback = new CourtlySpeechPlayback(engine);
  assert.equal(playback.isBusy(), false);
  playback.speak('Queued response', 'client');
  assert.equal(playback.isBusy(), true);
  playback.cancel();
  assert.equal(playback.isBusy(), false);
});
