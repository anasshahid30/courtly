const MIN_REPORT_SAMPLES = 15;
const MIN_REPORT_SECONDS = 5;

const visible = (point, threshold = 0.5) => {
  const confidence = point?.visibility ?? point?.presence ?? 1;
  return Boolean(point && Number.isFinite(point.x) && Number.isFinite(point.y) && confidence >= threshold);
};

export function derivePresentationObservation(
  faceLandmarks,
  poseLandmarks,
  previousCenter = null,
  previousYawProxy = null,
  previousHandCenters = {},
  handLandmarks = [],
  handedness = [],
  handTrackingAvailable = true,
  faceTrackingAvailable = true,
  poseTrackingAvailable = true,
  faceBlendshapes = [],
  faceDetectorPresent = undefined,
  poseDetectorPresent = undefined,
) {
  const faceGeometryAvailable = Array.isArray(faceLandmarks) && faceLandmarks.length > 454 &&
    visible(faceLandmarks[1]) && visible(faceLandmarks[234]) && visible(faceLandmarks[454]);
  const faceDetected = faceDetectorPresent ?? (Array.isArray(faceLandmarks) && faceLandmarks.length > 0);
  const poseDetected = poseDetectorPresent ?? (Array.isArray(poseLandmarks) && poseLandmarks.length > 0);
  let yawProxy = null;
  if (faceGeometryAvailable) {
    const nose = faceLandmarks[1];
    const faceLeft = faceLandmarks[234];
    const faceRight = faceLandmarks[454];
    const width = Math.abs(faceRight.x - faceLeft.x);
    if (Number.isFinite(width) && width > 0.04) {
      const mid = (faceLeft.x + faceRight.x) / 2;
      yawProxy = (nose.x - mid) / (width / 2);
    }
  }

  const pose = Array.isArray(poseLandmarks) ? poseLandmarks : [];
  const leftShoulder = pose[11];
  const rightShoulder = pose[12];
  const leftElbow = pose[13];
  const rightElbow = pose[14];
  const leftHip = pose[23];
  const rightHip = pose[24];
  const shouldersVisible = visible(leftShoulder) && visible(rightShoulder);
  const upperBodyVisible = shouldersVisible && (visible(leftElbow) || visible(rightElbow));
  const hipsVisible = visible(leftHip) && visible(rightHip);
  let cameraFramed = null;
  let shoulderAligned = null;
  let headShoulderAligned = null;
  let upright = null;
  let torsoLeanRatio = null;
  let movementStable = null;
  let center = null;

  if (shouldersVisible) {
    const shoulderWidth = Math.abs(rightShoulder.x - leftShoulder.x);
    const shoulderMid = {
      x: (leftShoulder.x + rightShoulder.x) / 2,
      y: (leftShoulder.y + rightShoulder.y) / 2,
    };
    center = shoulderMid;
    if (shoulderWidth > 0.04) {
      shoulderAligned = Math.abs(rightShoulder.y - leftShoulder.y) / shoulderWidth <= 0.12;
      const poseNose = pose[0];
      if (visible(poseNose)) {
        const shoulderCenterX = (leftShoulder.x + rightShoulder.x) / 2;
        headShoulderAligned = Math.abs(poseNose.x - shoulderCenterX) / shoulderWidth <= 0.4;
      }
      if (hipsVisible) {
        const hipMid = { x: (leftHip.x + rightHip.x) / 2, y: (leftHip.y + rightHip.y) / 2 };
        const torsoHeight = Math.abs(hipMid.y - shoulderMid.y);
        if (torsoHeight > 0.06) {
          torsoLeanRatio = Math.abs(hipMid.x - shoulderMid.x) / torsoHeight;
          upright = torsoLeanRatio <= 0.28;
        }
      }
      if (faceGeometryAvailable) {
        cameraFramed = faceLandmarks[1].x >= 0.2 && faceLandmarks[1].x <= 0.8 &&
          faceLandmarks[1].y >= 0.08 && faceLandmarks[1].y <= 0.55 &&
          shoulderMid.x >= 0.2 && shoulderMid.x <= 0.8 && Math.max(leftShoulder.y, rightShoulder.y) <= 0.9;
      }
    }
    if (previousCenter && center) {
      const delta = Math.hypot(center.x - previousCenter.x, center.y - previousCenter.y);
      movementStable = delta <= 0.035;
    }
  }

  const headOrientation = yawProxy === null ? null : yawProxy < -0.22 ? 'left' : yawProxy > 0.22 ? 'right' : 'forward';
  const headMoved = yawProxy !== null && previousYawProxy !== null && Math.abs(yawProxy - previousYawProxy) >= 0.18;
  const jawOpenScore = Array.isArray(faceBlendshapes)
    ? faceBlendshapes.find((item) => item?.categoryName === 'jawOpen')?.score
    : undefined;
  const mouthMovementObserved = faceGeometryAvailable && Number.isFinite(jawOpenScore);
  const handCenters = {};
  let movingHands = 0;
  for (let index = 0; index < handLandmarks.length; index += 1) {
    const points = handLandmarks[index];
    const wrist = points?.[0];
    if (!visible(wrist, 0.35)) continue;
    const side = handedness[index] ?? String(index);
    const center = points.reduce((sum, point) => ({ x: sum.x + point.x / points.length, y: sum.y + point.y / points.length }), { x: 0, y: 0 });
    handCenters[side] = center;
    const previous = previousHandCenters[side];
    if (previous && Math.hypot(center.x - previous.x, center.y - previous.y) >= 0.035) movingHands += 1;
  }
  const handMovementObserved = Object.keys(handCenters).some((side) => Boolean(previousHandCenters[side]));
  const diagnosticReasons = [];
  if (faceTrackingAvailable && !faceDetected) diagnosticReasons.push('no-face-output');
  if (faceTrackingAvailable && faceDetected && !faceGeometryAvailable) diagnosticReasons.push('face-anchor-quality-unavailable');
  if (poseTrackingAvailable && !poseDetected) diagnosticReasons.push('no-pose-output');
  if (poseTrackingAvailable && poseDetected && !upperBodyVisible) diagnosticReasons.push('partial-upper-body-keypoints');

  return {
    faceVisible: faceTrackingAvailable ? Boolean(faceDetected) : null,
    faceDetected: faceTrackingAvailable ? Boolean(faceDetected) : null,
    faceGeometryAvailable: faceTrackingAvailable ? faceGeometryAvailable : null,
    faceTrackingAvailable,
    poseDetected: poseTrackingAvailable ? Boolean(poseDetected) : null,
    poseVisible: poseTrackingAvailable ? upperBodyVisible : null,
    poseTrackingAvailable,
    headOrientation,
    headMoved,
    headMovementObserved: yawProxy !== null && previousYawProxy !== null,
    yawProxy,
    approximatelyForwardFacing: headOrientation === null ? null : headOrientation === 'forward',
    mouthMovementObserved: mouthMovementObserved === true,
    mouthMoving: mouthMovementObserved ? jawOpenScore >= 0.28 : null,
    cameraFramed,
    shoulderAligned,
    headShoulderAligned,
    upright,
    torsoLeanRatio,
    movementStable,
    center,
    handCount: handCenters ? Object.keys(handCenters).length : 0,
    handVisible: handTrackingAvailable ? Object.keys(handCenters).length > 0 : null,
    handMovementCount: movingHands,
    handMovementObserved,
    handCenters,
    handTrackingAvailable,
    diagnosticReasons,
  };
}

export function smoothPresentationObservation(observations, next, windowSize = 5) {
  const window = [...observations, next].slice(-windowSize);
  const averageBoolean = (key) => {
    const measured = window.map((item) => item[key]).filter((value) => typeof value === 'boolean');
    if (!measured.length) return null;
    return measured.filter(Boolean).length / measured.length >= 0.5;
  };
  return {
    window,
    // Presence is displayed beside an overlay from the same newest inference frame.
    // Smoothing it independently made a visible mesh coexist with "Not detected".
    faceVisible: next.faceVisible,
    faceDetected: next.faceDetected,
    faceGeometryAvailable: next.faceGeometryAvailable,
    poseVisible: next.poseVisible,
    poseDetected: next.poseDetected,
    approximatelyForwardFacing: averageBoolean('approximatelyForwardFacing'),
    cameraFramed: averageBoolean('cameraFramed'),
    shoulderAligned: averageBoolean('shoulderAligned'),
    headShoulderAligned: averageBoolean('headShoulderAligned'),
    upright: averageBoolean('upright'),
    movementStable: averageBoolean('movementStable'),
    handVisible: next.handVisible,
    handMovementObserved: next.handMovementObserved,
    handMovementCount: next.handMovementCount,
  };
}

export function createPresentationAggregate() {
  return {
    sampleCount: 0,
    trackingMilliseconds: 0,
    anyLandmarkCount: 0,
    faceVisibleCount: 0,
    faceSamples: 0,
    poseVisibleCount: 0,
    poseSamples: 0,
    handVisibleCount: 0,
    handSamples: 0,
    handDetectedCount: 0,
    handMovementCount: 0,
    handMovementSamples: 0,
    forwardFacingCount: 0,
    leftFacingCount: 0,
    rightFacingCount: 0,
    headMovementCount: 0,
    headMovementSamples: 0,
    mouthMovementCount: 0,
    mouthMovementSamples: 0,
    headOrientationSamples: 0,
    forwardFacingSamples: 0,
    framedCount: 0,
    framedSamples: 0,
    alignedCount: 0,
    alignedSamples: 0,
    headShoulderAlignedCount: 0,
    headShoulderSamples: 0,
    uprightCount: 0,
    uprightSamples: 0,
    stableCount: 0,
    stableSamples: 0,
    deliverySampleCount: 0,
    deliveryStageMask: 0,
    deliveryTrackingMilliseconds: 0,
    deliveryFaceVisibleCount: 0,
    deliveryFaceSamples: 0,
    deliveryUpperBodyVisibleCount: 0,
    deliveryUpperBodySamples: 0,
    deliveryFramedCount: 0,
    deliveryFramedSamples: 0,
    deliveryShoulderAlignedCount: 0,
    deliveryShoulderSamples: 0,
    deliveryHandMovementCount: 0,
    deliveryHandMovementSamples: 0,
    deliveryMouthMovementCount: 0,
    deliveryMouthMovementSamples: 0,
    lastDeliverySampleAt: null,
    inferenceMillisecondsTotal: 0,
    inferenceMillisecondsCount: 0,
    slowInferenceCount: 0,
    lastSampleAt: null,
    previousCenter: null,
  };
}

export function parsePresentationAggregate(raw) {
  const empty = createPresentationAggregate();
  try {
    const parsed = JSON.parse(raw);
    const value = parsed && typeof parsed === 'object'
      ? { ...empty, ...parsed, handMovementSamples: parsed.handMovementSamples ?? 0 }
      : parsed;
    const numericKeys = Object.keys(empty).filter((key) => !['lastSampleAt', 'lastDeliverySampleAt', 'previousCenter'].includes(key));
    if (!value || numericKeys.some((key) => typeof value[key] !== 'number' || !Number.isFinite(value[key]) || value[key] < 0)) return empty;
    return { ...empty, ...value, lastSampleAt: null, lastDeliverySampleAt: null, previousCenter: null };
  } catch {
    return empty;
  }
}

export function addPresentationSample(aggregate, observation, timestampMs, deliveryActive = false, inferenceMilliseconds = null, stage = null) {
  if (!observation.faceTrackingAvailable && !observation.poseTrackingAvailable && !observation.handTrackingAvailable) {
    return aggregate.lastDeliverySampleAt === null ? aggregate : { ...aggregate, lastDeliverySampleAt: null };
  }
  const next = { ...aggregate };
  if (next.lastSampleAt !== null && timestampMs > next.lastSampleAt) next.trackingMilliseconds += Math.min(timestampMs - next.lastSampleAt, 500);
  next.lastSampleAt = timestampMs;
  next.sampleCount += 1;
  if (observation.faceTrackingAvailable) {
    next.faceSamples += 1;
    if (observation.faceVisible) next.faceVisibleCount += 1;
  }
  if (observation.poseTrackingAvailable) {
    next.poseSamples += 1;
    if (observation.poseVisible) next.poseVisibleCount += 1;
  }
  if (observation.handVisible === true) next.handVisibleCount += 1;
  if (observation.faceVisible === true || observation.poseVisible === true || observation.handVisible === true) next.anyLandmarkCount += 1;
  if (observation.handTrackingAvailable) next.handSamples += 1;
  next.handDetectedCount += observation.handCount ?? 0;
  if (observation.handMovementObserved) {
    next.handMovementSamples += 1;
    if ((observation.handMovementCount ?? 0) > 0) next.handMovementCount += 1;
  }
  if (observation.headOrientation !== null && observation.headOrientation !== undefined) {
    next.headOrientationSamples += 1;
    if (observation.headOrientation === 'forward') next.forwardFacingCount += 1;
    else if (observation.headOrientation === 'left') next.leftFacingCount += 1;
    else next.rightFacingCount += 1;
    next.forwardFacingSamples += 1;
  }
  if (observation.headMoved) next.headMovementCount += 1;
  if (observation.headMovementObserved) next.headMovementSamples += 1;
  if (observation.mouthMovementObserved) {
    next.mouthMovementSamples += 1;
    if (observation.mouthMoving) next.mouthMovementCount += 1;
  }
  if (observation.cameraFramed !== null && observation.cameraFramed !== undefined) {
    next.framedSamples += 1;
    if (observation.cameraFramed) next.framedCount += 1;
  }
  if (observation.shoulderAligned !== null && observation.shoulderAligned !== undefined) {
    next.alignedSamples += 1;
    if (observation.shoulderAligned) next.alignedCount += 1;
  }
  if (observation.headShoulderAligned !== null && observation.headShoulderAligned !== undefined) {
    next.headShoulderSamples += 1;
    if (observation.headShoulderAligned) next.headShoulderAlignedCount += 1;
  }
  if (observation.upright !== null && observation.upright !== undefined) {
    next.uprightSamples += 1;
    if (observation.upright) next.uprightCount += 1;
  }
  if (observation.movementStable !== null && observation.movementStable !== undefined) {
    next.stableSamples += 1;
    if (observation.movementStable) next.stableCount += 1;
  }
  if (Number.isFinite(inferenceMilliseconds) && inferenceMilliseconds >= 0) {
    next.inferenceMillisecondsTotal += inferenceMilliseconds;
    next.inferenceMillisecondsCount += 1;
    if (inferenceMilliseconds >= 100) next.slowInferenceCount += 1;
  }
  if (deliveryActive) {
    next.deliverySampleCount += 1;
    if (Number.isInteger(stage) && stage >= 0 && stage <= 5) next.deliveryStageMask |= (1 << stage);
    if (next.lastDeliverySampleAt !== null && timestampMs > next.lastDeliverySampleAt) {
      next.deliveryTrackingMilliseconds += Math.min(timestampMs - next.lastDeliverySampleAt, 500);
    }
    next.lastDeliverySampleAt = timestampMs;
    if (observation.faceTrackingAvailable) {
      next.deliveryFaceSamples += 1;
      if (observation.faceVisible) next.deliveryFaceVisibleCount += 1;
    }
    if (observation.poseTrackingAvailable) {
      next.deliveryUpperBodySamples += 1;
      if (observation.poseVisible) next.deliveryUpperBodyVisibleCount += 1;
    }
    if (observation.cameraFramed !== null && observation.cameraFramed !== undefined) {
      next.deliveryFramedSamples += 1;
      if (observation.cameraFramed) next.deliveryFramedCount += 1;
    }
    if (observation.shoulderAligned !== null && observation.shoulderAligned !== undefined) {
      next.deliveryShoulderSamples += 1;
      if (observation.shoulderAligned) next.deliveryShoulderAlignedCount += 1;
    }
    if (observation.handMovementObserved) {
      next.deliveryHandMovementSamples += 1;
      if (observation.handMovementCount > 0) next.deliveryHandMovementCount += 1;
    }
    if (observation.mouthMovementObserved) {
      next.deliveryMouthMovementSamples += 1;
      if (observation.mouthMoving) next.deliveryMouthMovementCount += 1;
    }
  } else {
    next.lastDeliverySampleAt = null;
  }
  next.previousCenter = observation.center ?? aggregate.previousCenter;
  return next;
}

export function buildPresentationSummary(aggregate, sessionId) {
  const trackingDurationSeconds = Math.round(aggregate.trackingMilliseconds / 1000);
  const available = aggregate.sampleCount >= MIN_REPORT_SAMPLES && trackingDurationSeconds >= MIN_REPORT_SECONDS;
  const percent = (count, total) => total ? Math.round((count / total) * 100) : null;
  const measuredPercent = (count, total) => total >= MIN_REPORT_SAMPLES ? percent(count, total) : null;
  const deliveryDurationSeconds = Math.round(aggregate.deliveryTrackingMilliseconds / 1000);
  const deliveryAvailable = aggregate.deliverySampleCount >= MIN_REPORT_SAMPLES && deliveryDurationSeconds >= MIN_REPORT_SECONDS;
  const deliveryPercent = (count, total) => total >= MIN_REPORT_SAMPLES ? percent(count, total) : null;
  const suggestions = [];
  if (available) {
    const faceVisibility = measuredPercent(aggregate.faceVisibleCount, aggregate.faceSamples);
    if (faceVisibility !== null && faceVisibility < 80) suggestions.push('Check lighting and keep your face visible to the camera.');
    if (percent(aggregate.framedCount, aggregate.framedSamples) < 75 && aggregate.framedSamples) suggestions.push('Adjust the camera so your face and shoulders remain within the frame.');
    if (percent(aggregate.alignedCount, aggregate.alignedSamples) < 65 && aggregate.alignedSamples) suggestions.push('Check camera placement and shoulder alignment during your presentation.');
    if (percent(aggregate.stableCount, aggregate.stableSamples) < 65 && aggregate.stableSamples) suggestions.push('If comfortable, keep a steady position so the camera can follow your upper body.');
    if (!suggestions.length) suggestions.push('Your face and upper-body framing were consistently visible in the captured observations.');
  }
  return {
    version: 2,
    sessionId: String(sessionId),
    available,
    sampleCount: aggregate.sampleCount,
    trackingDurationSeconds,
    trackingCoveragePercent: available ? percent(aggregate.anyLandmarkCount, aggregate.sampleCount) : null,
    faceVisibilityPercent: available ? measuredPercent(aggregate.faceVisibleCount, aggregate.faceSamples) : null,
    upperBodyVisibilityPercent: available ? measuredPercent(aggregate.poseVisibleCount, aggregate.poseSamples) : null,
    handVisibilityPercent: available ? measuredPercent(aggregate.handVisibleCount, aggregate.handSamples) : null,
    averageHandsDetected: available && aggregate.handSamples >= MIN_REPORT_SAMPLES ? Number((aggregate.handDetectedCount / aggregate.handSamples).toFixed(2)) : null,
    handMovementPercent: available ? measuredPercent(aggregate.handMovementCount, aggregate.handMovementSamples) : null,
    forwardFacingPercent: available ? measuredPercent(aggregate.forwardFacingCount, aggregate.headOrientationSamples) : null,
    approximateForwardFacingPercent: available ? measuredPercent(aggregate.forwardFacingCount, aggregate.headOrientationSamples) : null,
    leftFacingPercent: available ? measuredPercent(aggregate.leftFacingCount, aggregate.headOrientationSamples) : null,
    rightFacingPercent: available ? measuredPercent(aggregate.rightFacingCount, aggregate.headOrientationSamples) : null,
    headMovementPercent: available ? measuredPercent(aggregate.headMovementCount, aggregate.headMovementSamples) : null,
    cameraFramingPercent: available ? measuredPercent(aggregate.framedCount, aggregate.framedSamples) : null,
    shoulderAlignmentPercent: available ? measuredPercent(aggregate.alignedCount, aggregate.alignedSamples) : null,
    headShoulderAlignmentPercent: available ? measuredPercent(aggregate.headShoulderAlignedCount, aggregate.headShoulderSamples) : null,
    uprightPosturePercent: available ? measuredPercent(aggregate.uprightCount, aggregate.uprightSamples) : null,
    movementStabilityPercent: available ? measuredPercent(aggregate.stableCount, aggregate.stableSamples) : null,
    observationCounts: {
      face: aggregate.faceSamples,
      upperBody: aggregate.poseSamples,
      hands: aggregate.handSamples,
      orientation: aggregate.headOrientationSamples,
    },
    deliveryAvailable,
    deliverySampleCount: aggregate.deliverySampleCount,
    deliveryObservedStages: Array.from({ length: 6 }, (_, stage) => stage).filter((stage) => (aggregate.deliveryStageMask & (1 << stage)) !== 0),
    deliveryDurationSeconds,
    deliveryFaceVisibilityPercent: deliveryAvailable ? deliveryPercent(aggregate.deliveryFaceVisibleCount, aggregate.deliveryFaceSamples) : null,
    deliveryUpperBodyVisibilityPercent: deliveryAvailable ? deliveryPercent(aggregate.deliveryUpperBodyVisibleCount, aggregate.deliveryUpperBodySamples) : null,
    deliveryCameraFramingPercent: deliveryAvailable ? deliveryPercent(aggregate.deliveryFramedCount, aggregate.deliveryFramedSamples) : null,
    deliveryShoulderAlignmentPercent: deliveryAvailable ? deliveryPercent(aggregate.deliveryShoulderAlignedCount, aggregate.deliveryShoulderSamples) : null,
    deliveryHandMovementPercent: deliveryAvailable ? deliveryPercent(aggregate.deliveryHandMovementCount, aggregate.deliveryHandMovementSamples) : null,
    deliveryMouthMovementPercent: deliveryAvailable ? deliveryPercent(aggregate.deliveryMouthMovementCount, aggregate.deliveryMouthMovementSamples) : null,
    mouthMovementPercent: available ? measuredPercent(aggregate.mouthMovementCount, aggregate.mouthMovementSamples) : null,
    averageInferenceMilliseconds: aggregate.inferenceMillisecondsCount >= 5
      ? Number((aggregate.inferenceMillisecondsTotal / aggregate.inferenceMillisecondsCount).toFixed(1)) : null,
    slowInferencePercent: aggregate.inferenceMillisecondsCount >= 5
      ? percent(aggregate.slowInferenceCount, aggregate.inferenceMillisecondsCount) : null,
    suggestions: available ? suggestions : [],
  };
}

export function presentationStorageKey(sessionId) {
  return `courtly.presentation.analysis.v2:${sessionId}`;
}
