import test from 'node:test';
import assert from 'node:assert/strict';
import {
  buildMicrophoneConstraints,
  combineCalibrationAudio,
  hasVerifiedMicrophoneCapture,
  microphonePermissionStatus,
  ONBOARDING_AUDIO_STATUSES,
} from '../onboarding-calibration.mjs';

test('requests only microphone audio and targets the selected input when provided', () => {
  assert.deepEqual(buildMicrophoneConstraints(), {
    audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
    video: false,
  });
  assert.deepEqual(buildMicrophoneConstraints('mic-2').audio.deviceId, { exact: 'mic-2' });
});

test('calibration audio is built from captured nonempty recorder chunks', () => {
  assert.equal(combineCalibrationAudio([]), null);
  const blob = combineCalibrationAudio([new Blob([]), new Blob(['actual capture'])], 'audio/webm');
  assert.ok(blob instanceof Blob);
  assert.equal(blob.size, 14);
  assert.equal(blob.type, 'audio/webm');
});

test('verified capture requires both recorded bytes and measured microphone input', () => {
  const recording = new Blob(['x'.repeat(300)], { type: 'audio/webm' });
  assert.equal(hasVerifiedMicrophoneCapture(recording, 0), false);
  assert.equal(hasVerifiedMicrophoneCapture(new Blob(['small']), 50), false);
  assert.equal(hasVerifiedMicrophoneCapture(recording, 2), true);
});

test('maps browser permission and device failures to explicit states', () => {
  assert.equal(microphonePermissionStatus({ name: 'NotAllowedError' }), ONBOARDING_AUDIO_STATUSES.PERMISSION_DENIED);
  assert.equal(microphonePermissionStatus({ name: 'NotFoundError' }), ONBOARDING_AUDIO_STATUSES.NO_DEVICE);
  assert.equal(microphonePermissionStatus(new Error('unknown')), ONBOARDING_AUDIO_STATUSES.FAILED);
});
