export function createCameraStartGate() {
  let held = false;
  return {
    acquire() {
      if (held) return false;
      held = true;
      return true;
    },
    release() {
      held = false;
    },
  };
}

export function isVideoFrameEligible(video, now, lastAnalysisAt, lastVideoTime, intervalMs) {
  return Boolean(
    video && video.readyState >= 2 && video.videoWidth > 0 && video.videoHeight > 0 &&
    now - lastAnalysisAt >= intervalMs && video.currentTime !== lastVideoTime,
  );
}

export function isInferenceFresh(lastSuccessAt, now, maximumAgeMs = 2_500) {
  return Number.isFinite(lastSuccessAt) && lastSuccessAt > 0 &&
    Number.isFinite(now) && now >= lastSuccessAt && now - lastSuccessAt <= maximumAgeMs;
}

export function getCoverTransform(sourceWidth, sourceHeight, targetWidth, targetHeight) {
  if (![sourceWidth, sourceHeight, targetWidth, targetHeight].every((value) => Number.isFinite(value) && value > 0)) {
    return null;
  }
  const scale = Math.max(targetWidth / sourceWidth, targetHeight / sourceHeight);
  return {
    scale,
    offsetX: (targetWidth - sourceWidth * scale) / 2,
    offsetY: (targetHeight - sourceHeight * scale) / 2,
  };
}

/** Coordinates match an object-cover preview. The preview and canvas are mirrored together in CSS. */
export function mapLandmarkToCover(point, transform, sourceWidth, sourceHeight) {
  if (!point || !transform || !Number.isFinite(point.x) || !Number.isFinite(point.y)) return null;
  return {
    x: transform.offsetX + point.x * sourceWidth * transform.scale,
    y: transform.offsetY + point.y * sourceHeight * transform.scale,
  };
}

export function isLandmarkVisible(point, threshold = 0.5) {
  const confidence = point?.visibility ?? point?.presence ?? 1;
  return Boolean(point && Number.isFinite(point.x) && Number.isFinite(point.y) && confidence >= threshold);
}

/** Select the face mesh nearest the detected pose nose to reject background false positives. */
export function selectAlignedFaceLandmarks(faceCandidates, poseLandmarks, maximumDistance = 0.28) {
  const candidates = Array.isArray(faceCandidates)
    ? faceCandidates.filter((points) => Array.isArray(points) && points.length > 454 &&
      Number.isFinite(points[1]?.x) && Number.isFinite(points[1]?.y))
    : [];
  if (!candidates.length) return undefined;
  const poseNose = Array.isArray(poseLandmarks) ? poseLandmarks[0] : undefined;
  if (!isLandmarkVisible(poseNose, 0.35)) return candidates[0];
  let nearest = candidates[0];
  let nearestDistance = Number.POSITIVE_INFINITY;
  for (const candidate of candidates) {
    const distance = Math.hypot(candidate[1].x - poseNose.x, candidate[1].y - poseNose.y);
    if (distance < nearestDistance) {
      nearest = candidate;
      nearestDistance = distance;
    }
  }
  return nearestDistance <= maximumDistance ? nearest : undefined;
}

export function summarizeTrackingAvailability({ cameraEnabled, sampleCount, faceSamples, poseSamples, handSamples }) {
  if (!cameraEnabled) return 'camera-disabled';
  if (sampleCount < 15) return 'insufficient-evidence';
  if (faceSamples || poseSamples || handSamples) return 'observed';
  return 'not-available';
}
