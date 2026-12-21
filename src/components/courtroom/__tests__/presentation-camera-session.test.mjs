import test from 'node:test';
import assert from 'node:assert/strict';
import { createPresentationCameraSessionOwner } from '../presentation-camera-session.mjs';
import { addPresentationSample, createPresentationAggregate } from '../presentation-analysis.mjs';

class FakeTrack extends EventTarget {
  readyState = 'live';
  stopCount = 0;

  stop() {
    this.stopCount += 1;
    this.readyState = 'ended';
    this.dispatchEvent(new Event('ended'));
  }
}

function fakeStream(...tracks) {
  return {
    getTracks: () => tracks,
    getVideoTracks: () => tracks.slice(0, 1),
  };
}

function startOwner() {
  const events = [];
  const owner = createPresentationCameraSessionOwner((event) => events.push(event));
  owner.updateContext({ sessionId: 'hearing-7', hearingActive: true, hearingCompleted: false });
  return { owner, events };
}

test('ordinary hearing interactions retain one stream and do not stop tracks', async () => {
  const { owner } = startOwner();
  const video = new FakeTrack();
  const audio = new FakeTrack();
  const stream = fakeStream(video, audio);
  let acquisitionCount = 0;
  const createStream = async () => {
    acquisitionCount += 1;
    await Promise.resolve();
    return stream;
  };

  const firstAcquire = owner.acquire('hearing-7', createStream);
  const duplicateAcquire = owner.acquire('hearing-7', createStream);
  const [first, duplicate] = await Promise.all([firstAcquire, duplicateAcquire]);
  assert.equal(acquisitionCount, 1, 'concurrent starts must share the same camera acquisition');
  assert.equal(first.stream, stream);
  assert.equal(duplicate.stream, stream);

  const interactions = [
    'student argument submitted', 'judge response', 'opposing counsel response',
    'open exhibits', 'close exhibits', 'present first exhibit', 'present next exhibit',
    'witness examination', 'objection', 'advance stage', 'open case brief',
    'client consultation', 'switch courtroom tab', 'microphone transcription',
    'open notes', 'temporary document visibility change',
  ];
  for (const interaction of interactions) {
    owner.updateContext({
      sessionId: 'hearing-7', hearingActive: true, hearingCompleted: false,
      lastOrdinaryInteraction: interaction,
    });
    assert.equal(owner.getStream('hearing-7'), stream, `${interaction} must preserve stream identity`);
    assert.equal(video.stopCount, 0, `${interaction} must not stop video`);
    assert.equal(audio.stopCount, 0, `${interaction} must not stop other stream tracks`);
  }

  let aggregate = createPresentationAggregate();
  const observation = {
    faceTrackingAvailable: true, poseTrackingAvailable: true, handTrackingAvailable: true,
    faceVisible: true, poseVisible: true, handVisible: false, handCount: 0,
    handMovementObserved: false, headOrientation: 'forward', headMoved: false,
    headMovementObserved: true, mouthMovementObserved: false, cameraFramed: true,
    shouldersAligned: true, headShoulderAligned: true, upright: true, stable: true,
  };
  aggregate = addPresentationSample(aggregate, observation, 1000, true, 8, 1);
  aggregate = addPresentationSample(aggregate, observation, 1200, true, 7, 1);
  assert.equal(aggregate.sampleCount, 2, 'presentation observations can continue after ordinary interactions');
  assert.equal(owner.getStream('hearing-7'), stream);
});

test('manual camera disable stops all stream tracks exactly once and can be enabled again', async () => {
  const { owner } = startOwner();
  const video = new FakeTrack();
  const audio = new FakeTrack();
  const stream = fakeStream(video, audio);
  await owner.acquire('hearing-7', async () => stream);

  assert.equal(owner.release('user-disabled', 'hearing-7'), true);
  assert.equal(owner.release('user-disabled', 'hearing-7'), false);
  assert.equal(video.stopCount, 1);
  assert.equal(audio.stopCount, 1);
  assert.equal(owner.getStream('hearing-7'), null);

  const replacement = fakeStream(new FakeTrack());
  const acquiredAgain = await owner.acquire('hearing-7', async () => replacement);
  assert.equal(acquiredAgain.stream, replacement);
});

test('leaving or concluding a hearing releases the stream; temporary session activity keeps it', async () => {
  const { owner } = startOwner();
  const track = new FakeTrack();
  const stream = fakeStream(track);
  await owner.acquire('hearing-7', async () => stream);

  owner.updateContext({ sessionId: 'hearing-7', hearingActive: true, hearingCompleted: false });
  owner.updateContext({ sessionId: 'hearing-7', hearingActive: true, hearingCompleted: false, transcriptRevision: 4 });
  assert.equal(owner.getStream('hearing-7'), stream);
  assert.equal(track.stopCount, 0);

  owner.updateContext({ sessionId: 'hearing-7', hearingActive: false, hearingCompleted: true });
  assert.equal(track.stopCount, 1);
  assert.equal(owner.getLastReleaseReason('hearing-7'), 'hearing-ended');

  const next = new FakeTrack();
  owner.updateContext({ sessionId: 'hearing-8', hearingActive: true, hearingCompleted: false });
  await owner.acquire('hearing-8', async () => fakeStream(next));
  owner.release('courtroom-left');
  assert.equal(next.stopCount, 1);
});

test('unexpected track loss is reported and preserved observations remain available for recovery', async () => {
  const { owner, events } = startOwner();
  const track = new FakeTrack();
  const stream = fakeStream(track);
  await owner.acquire('hearing-7', async () => stream);
  const savedSamples = 9;

  track.readyState = 'ended';
  track.dispatchEvent(new Event('ended'));

  assert.equal(owner.getStream('hearing-7'), null);
  assert.equal(owner.getLastReleaseReason('hearing-7'), 'track-ended');
  assert.equal(savedSamples, 9, 'camera stream loss must not clear previously saved presentation observations');
  assert.ok(events.some((event) => event.event === 'stream-released' && event.reason === 'track-ended'));
});

test('a previous hearing camera failure cannot become the next hearing recovery error', async () => {
  const { owner } = startOwner();
  const track = new FakeTrack();
  await owner.acquire('hearing-7', async () => fakeStream(track));
  track.readyState = 'ended';
  track.dispatchEvent(new Event('ended'));
  assert.equal(owner.getLastReleaseReason('hearing-7'), 'track-ended');

  owner.updateContext({ sessionId: 'hearing-8', hearingActive: true, hearingCompleted: false });
  assert.equal(owner.getLastReleaseReason('hearing-8'), null);
});

test('a late camera permission result after hearing end is stopped and never attached', async () => {
  const { owner } = startOwner();
  let finishAcquisition;
  const pendingStream = new Promise((resolve) => { finishAcquisition = resolve; });
  const acquisition = owner.acquire('hearing-7', () => pendingStream);
  owner.updateContext({ sessionId: 'hearing-7', hearingActive: false, hearingCompleted: true });
  const track = new FakeTrack();
  finishAcquisition(fakeStream(track));

  const result = await acquisition;
  assert.equal(result.stream, null);
  assert.equal(track.stopCount, 1);
  assert.equal(owner.getStream('hearing-7'), null);
});
