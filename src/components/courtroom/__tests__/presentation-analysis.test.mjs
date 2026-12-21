import test from 'node:test';
import assert from 'node:assert/strict';
import {
  addPresentationSample,
  buildPresentationSummary,
  createPresentationAggregate,
  derivePresentationObservation,
  parsePresentationAggregate,
  presentationStorageKey,
  smoothPresentationObservation,
} from '../presentation-analysis.mjs';

function visibleFace({ noseX = 0.5, noseY = 0.3 } = {}) {
  const points = Array.from({ length: 478 }, () => ({ x: 0.5, y: 0.5, z: 0 }));
  points[1] = { x: noseX, y: noseY, z: 0 };
  points[234] = { x: 0.4, y: 0.3, z: 0 };
  points[454] = { x: 0.6, y: 0.3, z: 0 };
  return points;
}

function visiblePose({ centerX = 0.5, shoulderTilt = 0, torsoLean = 0 } = {}) {
  const points = Array.from({ length: 33 }, () => ({ x: 0.5, y: 0.5, z: 0, visibility: 0.9 }));
  points[11] = { x: centerX - 0.1, y: 0.4, z: 0, visibility: 0.9 };
  points[12] = { x: centerX + 0.1, y: 0.4 + shoulderTilt, z: 0, visibility: 0.9 };
  points[23] = { x: centerX - 0.08 + torsoLean, y: 0.7, z: 0, visibility: 0.9 };
  points[24] = { x: centerX + 0.08 + torsoLean, y: 0.7, z: 0, visibility: 0.9 };
  return points;
}

test('derives approximate visible face, framing, shoulder, posture and movement observations', () => {
  const face = visibleFace();
  const pose = visiblePose();
  const first = derivePresentationObservation(face, pose);
  const next = derivePresentationObservation(face, pose, first.center);

  assert.equal(first.faceVisible, true);
  assert.equal(first.approximatelyForwardFacing, true);
  assert.equal(first.cameraFramed, true);
  assert.equal(first.shoulderAligned, true);
  assert.equal(first.upright, true);
  assert.equal(first.movementStable, null);
  assert.equal(next.movementStable, true);
});

test('reports unavailable measurements when face or body landmarks are unreliable', () => {
  const observation = derivePresentationObservation(undefined, undefined);

  assert.equal(observation.faceVisible, false);
  assert.equal(observation.approximatelyForwardFacing, null);
  assert.equal(observation.cameraFramed, null);
  assert.equal(observation.shoulderAligned, null);
  assert.equal(observation.upright, null);
  assert.equal(observation.movementStable, null);
});

test('keeps detector presence separate from low-confidence face anchors and incomplete pose geometry', () => {
  const face = visibleFace();
  face[234] = { ...face[234], visibility: 0.1 };
  const pose = visiblePose();
  pose[13] = { ...pose[13], visibility: 0.1 };
  pose[14] = { ...pose[14], visibility: 0.1 };
  const observation = derivePresentationObservation(face, pose, null, null, {}, [], [], true, true, true, [], true, true);

  assert.equal(observation.faceDetected, true);
  assert.equal(observation.faceVisible, true);
  assert.equal(observation.faceGeometryAvailable, false);
  assert.equal(observation.approximatelyForwardFacing, null);
  assert.equal(observation.poseDetected, true);
  assert.equal(observation.poseVisible, false);
  assert.deepEqual(observation.diagnosticReasons, ['face-anchor-quality-unavailable', 'partial-upper-body-keypoints']);
});

test('session-wide face detection coverage uses raw detector presence, not orientation-anchor quality', () => {
  const face = visibleFace();
  face[1] = { ...face[1], visibility: 0.1 };
  let aggregate = createPresentationAggregate();
  for (let index = 0; index < 30; index += 1) {
    const observation = derivePresentationObservation(face, undefined, null, null, {}, [], [], true, true, false, [], true, false);
    aggregate = addPresentationSample(aggregate, observation, index * 200);
  }
  const summary = buildPresentationSummary(aggregate, 'raw-face-presence');
  assert.equal(summary.faceVisibilityPercent, 100);
  assert.equal(summary.approximateForwardFacingPercent, null);
  assert.equal(summary.observationCounts.face, 30);
});

test('disabled tracking categories are unavailable rather than zero-percent detections', () => {
  const observation = derivePresentationObservation(visibleFace(), visiblePose(), null, null, {}, [], [], false, false, false);
  let aggregate = createPresentationAggregate();
  for (let index = 0; index < 30; index += 1) aggregate = addPresentationSample(aggregate, observation, index * 200);
  const summary = buildPresentationSummary(aggregate, 'disabled-categories');
  assert.equal(observation.faceVisible, null);
  assert.equal(observation.poseVisible, null);
  assert.equal(observation.handVisible, null);
  assert.equal(aggregate.sampleCount, 0);
  assert.equal(summary.faceVisibilityPercent, null);
  assert.equal(summary.upperBodyVisibilityPercent, null);
  assert.equal(summary.handVisibilityPercent, null);
});

test('temporal smoothing prevents a single noisy frame from flipping a repeated status', () => {
  const observations = Array.from({ length: 4 }, () => ({
    faceVisible: true,
    approximatelyForwardFacing: true,
    cameraFramed: true,
    shoulderAligned: true,
    upright: true,
    movementStable: true,
  }));
  const noisy = { ...observations[0], approximatelyForwardFacing: false };
  const smooth = smoothPresentationObservation(observations, noisy);
  assert.equal(smooth.approximatelyForwardFacing, true);
  assert.equal(smooth.faceVisible, true);
});

test('live detection presence always follows the same newest frame as its overlay', () => {
  const earlier = Array.from({ length: 4 }, () => ({
    faceVisible: true,
    poseVisible: true,
    handVisible: true,
    approximatelyForwardFacing: true,
    handMovementObserved: true,
    handMovementCount: 1,
  }));
  const latest = { ...earlier[0], faceVisible: false, poseVisible: false, handVisible: false, handMovementObserved: false, handMovementCount: 0 };
  const live = smoothPresentationObservation(earlier, latest);
  assert.equal(live.faceVisible, false);
  assert.equal(live.poseVisible, false);
  assert.equal(live.handVisible, false);
  assert.equal(live.approximatelyForwardFacing, true);
});

test('aggregates only observed measurements and requires enough real tracking time', () => {
  let aggregate = createPresentationAggregate();
  for (let index = 0; index < 30; index += 1) {
    const observation = derivePresentationObservation(
      index < 24 ? visibleFace() : undefined,
      visiblePose({ shoulderTilt: index % 3 === 0 ? 0.01 : 0 }),
      aggregate.previousCenter,
    );
    aggregate = addPresentationSample(aggregate, observation, index * 200);
  }
  const summary = buildPresentationSummary(aggregate, 'session-17');

  assert.equal(summary.available, true);
  assert.equal(summary.sampleCount, 30);
  assert.equal(summary.trackingDurationSeconds, 6);
  assert.equal(summary.faceVisibilityPercent, 80);
  assert.equal(summary.approximateForwardFacingPercent, 100);
  assert.equal(summary.shoulderAlignmentPercent, 100);
  assert.equal(summary.sessionId, 'session-17');
  assert.ok(summary.suggestions.length > 0);
});

test('insufficient tracking has no fabricated percentages and aggregate storage excludes landmark position', () => {
  let aggregate = createPresentationAggregate();
  aggregate = addPresentationSample(aggregate, derivePresentationObservation(visibleFace(), visiblePose()), 0);
  const summary = buildPresentationSummary(aggregate, 8);
  const stored = parsePresentationAggregate(JSON.stringify({
    ...aggregate,
    lastSampleAt: undefined,
    previousCenter: undefined,
  }));

  assert.equal(summary.available, false);
  assert.equal(summary.faceVisibilityPercent, null);
  assert.equal(summary.suggestions.length, 0);
  assert.equal(stored.previousCenter, null);
  assert.equal(presentationStorageKey(8), 'courtly.presentation.analysis.v2:8');
});

test('measures neutral hand visibility and movement without assigning a gesture meaning', () => {
  const hand = Array.from({ length: 21 }, (_, index) => ({ x: 0.35 + index * 0.002, y: 0.5, z: 0 }));
  const first = derivePresentationObservation(undefined, undefined, null, null, {}, [hand], ['left'], true);
  const moved = hand.map((point) => ({ ...point, x: point.x + 0.08 }));
  const next = derivePresentationObservation(undefined, undefined, null, null, first.handCenters, [moved], ['left'], true);
  const unavailable = derivePresentationObservation(undefined, undefined, null, null, {}, [], [], false);
  assert.equal(first.handVisible, true);
  assert.equal(first.handCount, 1);
  assert.equal(first.handMovementObserved, false);
  assert.equal(next.handMovementObserved, true);
  assert.equal(next.handMovementCount, 1);
  assert.equal(unavailable.handTrackingAvailable, false);
  assert.equal(unavailable.handVisible, null);
  let aggregate = addPresentationSample(createPresentationAggregate(), first, 1000);
  aggregate = addPresentationSample(aggregate, next, 1200);
  assert.equal(aggregate.handMovementSamples, 1);
  assert.equal(aggregate.handMovementCount, 1);
});

test('does not count unavailable landmarks as poor observations and reports coverage from actual output', () => {
  let aggregate = createPresentationAggregate();
  const faceAndPose = derivePresentationObservation(visibleFace(), visiblePose());
  const noHands = derivePresentationObservation(undefined, undefined, null, null, {}, [], [], false);
  for (let index = 0; index < 30; index += 1) {
    aggregate = addPresentationSample(aggregate, index < 15 ? faceAndPose : noHands, index * 200);
  }
  const summary = buildPresentationSummary(aggregate, 'coverage');
  assert.equal(summary.trackingCoveragePercent, 50);
  assert.equal(summary.faceVisibilityPercent, 50);
  assert.equal(summary.handVisibilityPercent, 0);
});

test('face and pose measurements recover after a temporary landmark-loss sample', () => {
  const valid = derivePresentationObservation(visibleFace(), visiblePose());
  const lost = derivePresentationObservation(undefined, undefined, valid.center, valid.yawProxy);
  const recovered = derivePresentationObservation(visibleFace({ noseX: 0.51 }), visiblePose(), lost.center, lost.yawProxy);
  assert.equal(valid.faceVisible, true);
  assert.equal(lost.faceVisible, false);
  assert.equal(lost.cameraFramed, null);
  assert.equal(recovered.faceVisible, true);
  assert.notEqual(recovered.cameraFramed, null);
});

test('legacy session aggregates migrate without discarding observations when movement samples are added', () => {
  const legacy = createPresentationAggregate();
  delete legacy.handMovementSamples;
  legacy.sampleCount = 24;
  legacy.handSamples = 20;
  legacy.handMovementCount = 3;
  const restored = parsePresentationAggregate(JSON.stringify(legacy));
  assert.equal(restored.sampleCount, 24);
  assert.equal(restored.handMovementCount, 3);
  assert.equal(restored.handMovementSamples, 0);
});

test('session aggregate contains counts and duration but no landmark coordinates or frame data', () => {
  const hand = Array.from({ length: 21 }, (_, index) => ({ x: 0.123 + index / 100, y: 0.456, z: 0 }));
  const observation = derivePresentationObservation(visibleFace(), visiblePose(), null, null, {}, [hand], ['left']);
  const aggregate = addPresentationSample(createPresentationAggregate(), observation, 1000);
  const persisted = JSON.stringify({ ...aggregate, lastSampleAt: undefined, previousCenter: undefined });
  assert.equal(persisted.includes('handCenters'), false);
  assert.equal(persisted.includes('0.123'), false);
  assert.equal(persisted.includes('faceLandmarks'), false);
  assert.match(persisted, /"handDetectedCount":1/);
});

test('does not present per-metric percentages from fewer than fifteen valid observations', () => {
  let aggregate = createPresentationAggregate();
  const faceAndPose = derivePresentationObservation(visibleFace(), visiblePose());
  const poseOnly = derivePresentationObservation(undefined, visiblePose(), null, null, {}, [], [], false, false, true);
  for (let index = 0; index < 30; index += 1) {
    aggregate = addPresentationSample(aggregate, index === 0 ? faceAndPose : poseOnly, index * 200);
  }
  const summary = buildPresentationSummary(aggregate, 'sparse-face');
  assert.equal(summary.available, true);
  assert.equal(summary.observationCounts.face, 1);
  assert.equal(summary.faceVisibilityPercent, null);
  assert.equal(summary.upperBodyVisibilityPercent, 100);
  assert.equal(summary.suggestions.some((item) => item.includes('face visible')), false);
});

test('measures jaw movement descriptively without inferring facial emotion', () => {
  const closed = derivePresentationObservation(visibleFace(), visiblePose(), null, null, {}, [], [], true, true, true, [
    { categoryName: 'jawOpen', score: 0.05 },
  ]);
  const open = derivePresentationObservation(visibleFace(), visiblePose(), null, null, {}, [], [], true, true, true, [
    { categoryName: 'jawOpen', score: 0.6 },
  ]);
  assert.equal(closed.mouthMovementObserved, true);
  assert.equal(closed.mouthMoving, false);
  assert.equal(open.mouthMoving, true);
  assert.equal(derivePresentationObservation(visibleFace(), visiblePose()).mouthMovementObserved, false);
});

test('delivery-specific visual observations are duration weighted and isolated from session-wide camera data', () => {
  let aggregate = createPresentationAggregate();
  const visible = derivePresentationObservation(visibleFace(), visiblePose());
  for (let index = 0; index < 40; index += 1) {
    aggregate = addPresentationSample(aggregate, visible, index * 200, index < 30, 40, index < 15 ? 2 : 3);
  }
  const summary = buildPresentationSummary(aggregate, 'delivery-visual');
  assert.equal(summary.sampleCount, 40);
  assert.equal(summary.averageInferenceMilliseconds, 40);
  assert.equal(summary.slowInferencePercent, 0);
  assert.equal(summary.deliverySampleCount, 30);
  assert.equal(summary.deliveryAvailable, true);
  assert.equal(summary.deliveryCameraFramingPercent, 100);
  assert.equal(summary.deliveryFaceVisibilityPercent, 100);
  assert.equal(summary.deliveryUpperBodyVisibilityPercent, 100);
  assert.deepEqual(summary.deliveryObservedStages, [2, 3]);
});

test('hidden intervals break visual delivery timing and clear stale delivery timestamps on restore', () => {
  let aggregate = createPresentationAggregate();
  const visible = derivePresentationObservation(visibleFace(), visiblePose());
  for (let index = 0; index < 20; index += 1) aggregate = addPresentationSample(aggregate, visible, index * 200, true);
  aggregate = { ...aggregate, lastSampleAt: null, lastDeliverySampleAt: null };
  for (let index = 20; index < 40; index += 1) aggregate = addPresentationSample(aggregate, visible, index * 200 + 60_000, true);
  const summary = buildPresentationSummary(aggregate, 'hidden-gap');
  assert.equal(summary.deliveryDurationSeconds, 8);
  const restored = parsePresentationAggregate(JSON.stringify(aggregate));
  assert.equal(restored.lastDeliverySampleAt, null);
});
