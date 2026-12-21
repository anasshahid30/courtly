import test from 'node:test';
import assert from 'node:assert/strict';
import { createCameraStartGate, getCoverTransform, isInferenceFresh, isVideoFrameEligible, mapLandmarkToCover, selectAlignedFaceLandmarks } from '../presentation-camera.mjs';

function faceAt(x, y) {
  const face = Array.from({ length: 478 }, () => ({ x, y, z: 0 }));
  face[1] = { x, y, z: 0 };
  return face;
}

test('object-cover projection uses intrinsic video coordinates and centers the crop', () => {
  const transform = getCoverTransform(1280, 720, 400, 400);
  assert.equal(transform.scale, 400 / 720);
  assert.equal(transform.offsetX, (400 - (1280 * 400 / 720)) / 2);
  assert.equal(transform.offsetY, 0);
  assert.deepEqual(mapLandmarkToCover({ x: 0.5, y: 0.5 }, transform, 1280, 720), { x: 200, y: 200 });
});

test('selects the face aligned to the pose nose when a background face candidate is present', () => {
  const backgroundFace = faceAt(0.84, 0.36);
  const studentFace = faceAt(0.51, 0.34);
  const selected = selectAlignedFaceLandmarks([backgroundFace, studentFace], [{ x: 0.5, y: 0.35, visibility: 0.9 }]);
  assert.equal(selected, studentFace);
});

test('rejects face candidates that do not align with the visible pose', () => {
  assert.equal(selectAlignedFaceLandmarks([faceAt(0.82, 0.32)], [{ x: 0.5, y: 0.35, visibility: 0.9 }]), undefined);
});

test('tracking status becomes stale when inference stops returning recent frames', () => {
  assert.equal(isInferenceFresh(1000, 2200), true);
  assert.equal(isInferenceFresh(1000, 3600), false);
  assert.equal(isInferenceFresh(0, 1000), false);
});

test('camera start gate prevents duplicate initialization and releases for recovery', () => {
  const gate = createCameraStartGate();
  assert.equal(gate.acquire(), true);
  assert.equal(gate.acquire(), false);
  gate.release();
  assert.equal(gate.acquire(), true);
  gate.release();
});

test('video inference waits for a ready frame and a new timestamp', () => {
  const video = { readyState: 1, videoWidth: 640, videoHeight: 480, currentTime: 1 };
  assert.equal(isVideoFrameEligible(video, 500, 0, -1, 200), false);
  video.readyState = 2;
  video.videoWidth = 0;
  assert.equal(isVideoFrameEligible(video, 500, 0, -1, 200), false);
  video.videoWidth = 640;
  assert.equal(isVideoFrameEligible(video, 199, 0, -1, 200), false);
  assert.equal(isVideoFrameEligible(video, 200, 0, 1, 200), false);
  assert.equal(isVideoFrameEligible(video, 200, 0, 0.9, 200), true);
});
