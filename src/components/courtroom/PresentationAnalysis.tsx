'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { Camera, CameraOff, ChevronDown, ChevronUp, Loader2, Video } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { withTFLiteInfoFiltered, withTFLiteInfoFilteredAsync } from './mediapipe-logging.mjs';
import { createCameraStartGate, getCoverTransform, isInferenceFresh, isLandmarkVisible, isVideoFrameEligible, mapLandmarkToCover, selectAlignedFaceLandmarks } from './presentation-camera.mjs';
import {
  addPresentationSample,
  buildPresentationSummary,
  createPresentationAggregate,
  derivePresentationObservation,
  parsePresentationAggregate,
  presentationStorageKey,
  smoothPresentationObservation,
  type PresentationAggregate,
  type PresentationObservation,
  type PresentationSummary,
} from './presentation-analysis.mjs';
import { isEligibleDeliveryObservation } from '@/app/courtroom/delivery-analysis.mjs';
import type { PresentationCameraSessionOwner } from './presentation-camera-session.mjs';
import type { FaceLandmarker, HandLandmarker, PoseLandmarker } from '@mediapipe/tasks-vision';

type CameraState = 'off' | 'requesting' | 'loading' | 'active' | 'error';
type LandmarkState = 'waiting' | 'none' | 'face' | 'pose' | 'both' | 'hand' | 'error';
type Point = { x: number; y: number; z?: number; visibility?: number; presence?: number };
type Connection = { start: number; end: number };

const SAMPLE_INTERVAL_MS = 200;
const UI_UPDATE_INTERVAL_MS = 200;
const VISIBILITY_THRESHOLD = 0.5;
const EMPTY_SUMMARY_TEXT = 'Insufficient evidence: keep analysis enabled for at least five seconds to create a session summary.';

function storedAggregate(aggregate: PresentationAggregate): Omit<PresentationAggregate, 'lastSampleAt' | 'previousCenter'> {
  const counts = { ...aggregate } as Partial<PresentationAggregate>;
  delete counts.lastSampleAt;
  delete counts.lastDeliverySampleAt;
  delete counts.previousCenter;
  return counts as Omit<PresentationAggregate, 'lastSampleAt' | 'previousCenter'>;
}

function readAggregate(sessionId: string): PresentationAggregate {
  try {
    const raw = window.localStorage.getItem(presentationStorageKey(sessionId));
    return raw ? parsePresentationAggregate(raw) : createPresentationAggregate();
  } catch {
    return createPresentationAggregate();
  }
}

function observationLabel(value: boolean | null, yes: string, no: string): string {
  return value === null ? 'Insufficient evidence' : value ? yes : no;
}

function percentage(value: number | null): string {
  return value === null ? 'Not available' : `${value}%`;
}

function drawConnections(
  context: CanvasRenderingContext2D,
  points: Point[],
  connections: Connection[],
  project: (point: Point) => { x: number; y: number } | null,
  color: string,
  width: number,
  visibilityThreshold = 0,
) {
  context.strokeStyle = color;
  context.lineWidth = width;
  context.beginPath();
  for (const { start, end } of connections) {
    const from = points[start];
    const to = points[end];
    if (!isLandmarkVisible(from, visibilityThreshold) || !isLandmarkVisible(to, visibilityThreshold)) continue;
    const a = project(from);
    const b = project(to);
    if (!a || !b) continue;
    context.moveTo(a.x, a.y);
    context.lineTo(b.x, b.y);
  }
  context.stroke();
}

function drawPoints(
  context: CanvasRenderingContext2D,
  points: Point[],
  project: (point: Point) => { x: number; y: number } | null,
  color: string,
  radius: number,
  visibilityThreshold = 0,
) {
  context.fillStyle = color;
  for (const point of points) {
    if (!isLandmarkVisible(point, visibilityThreshold)) continue;
    const location = project(point);
    if (!location) continue;
    context.beginPath();
    context.arc(location.x, location.y, radius, 0, Math.PI * 2);
    context.fill();
  }
}

export function PresentationAnalysis({ sessionId, stage = null, studentSpeaking = false, aiSpeechActive = false, cameraSessionOwner, cameraAllowed = true }: {
  sessionId: string;
  stage?: number | null;
  studentSpeaking?: boolean;
  aiSpeechActive?: boolean;
  cameraSessionOwner: PresentationCameraSessionOwner;
  cameraAllowed?: boolean;
}) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const stageRef = useRef(stage);
  const inferenceCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const trackEndedRef = useRef<(() => void) | null>(null);
  const frameRef = useRef<number | null>(null);
  const frameKindRef = useRef<'video' | 'animation' | null>(null);
  const processFrameRef = useRef<((now: number) => void) | null>(null);
  const faceRef = useRef<FaceLandmarker | null>(null);
  const poseRef = useRef<PoseLandmarker | null>(null);
  const handRef = useRef<HandLandmarker | null>(null);
  const faceConnectionsRef = useRef<Connection[]>([]);
  const poseConnectionsRef = useRef<Connection[]>([]);
  const handConnectionsRef = useRef<Connection[]>([]);
  const loadRef = useRef<Promise<void> | null>(null);
  const mountedRef = useRef(true);
  const activeRef = useRef(false);
  const startGateRef = useRef(createCameraStartGate());
  const inferenceGateRef = useRef(createCameraStartGate());

  useEffect(() => { stageRef.current = stage; }, [stage]);
  const aggregateRef = useRef<PresentationAggregate>(createPresentationAggregate());
  const smoothRef = useRef<PresentationObservation[]>([]);
  const trackingRef = useRef({ face: true, pose: true, hands: true });
  const studentSpeakingRef = useRef(studentSpeaking);
  const aiSpeechActiveRef = useRef(aiSpeechActive);
  const previousYawRef = useRef<number | null>(null);
  const previousHandsRef = useRef<Record<string, { x: number; y: number }>>({});
  const previousUiUpdateRef = useRef(0);
  const lastSuccessfulFrameAtRef = useRef(0);
  const staleInferenceRef = useRef(false);
  const lastDiagnosticAtRef = useRef(0);
  const [cameraState, setCameraState] = useState<CameraState>('off');
  const [cameraError, setCameraError] = useState<string | null>(null);
  const [handModelError, setHandModelError] = useState<string | null>(null);
  const [landmarkState, setLandmarkState] = useState<LandmarkState>('waiting');
  const [isExpanded, setIsExpanded] = useState(false);
  const [showOverlay, setShowOverlay] = useState(true);
  const [showFaceOverlay, setShowFaceOverlay] = useState(true);
  const [showPoseOverlay, setShowPoseOverlay] = useState(true);
  const [showHandOverlay, setShowHandOverlay] = useState(true);
  const [trackFace, setTrackFace] = useState(true);
  const [trackPose, setTrackPose] = useState(true);
  const [trackHands, setTrackHands] = useState(true);
  const [summary, setSummary] = useState<PresentationSummary | null>(null);
  const [live, setLive] = useState<ReturnType<typeof smoothPresentationObservation> | null>(null);

  useEffect(() => {
    aggregateRef.current = readAggregate(sessionId);
    smoothRef.current = [];
    previousYawRef.current = null;
    previousHandsRef.current = {};
    const hydrationFrame = requestAnimationFrame(() => {
      if (mountedRef.current) setSummary(buildPresentationSummary(aggregateRef.current, sessionId));
    });
    return () => cancelAnimationFrame(hydrationFrame);
  }, [sessionId]);

  useEffect(() => {
    trackingRef.current = { face: trackFace, pose: trackPose, hands: trackHands };
  }, [trackFace, trackPose, trackHands]);

  useEffect(() => {
    studentSpeakingRef.current = studentSpeaking;
    aiSpeechActiveRef.current = aiSpeechActive;
  }, [studentSpeaking, aiSpeechActive]);

  const persistAggregate = useCallback(() => {
    const nextSummary = buildPresentationSummary(aggregateRef.current, sessionId);
    try {
      window.localStorage.setItem(presentationStorageKey(sessionId), JSON.stringify(storedAggregate(aggregateRef.current)));
    } catch {
      // Analysis stays in memory if browser storage is disabled or full.
    }
    if (mountedRef.current) setSummary(nextSummary);
  }, [sessionId]);

  const clearScheduledFrame = useCallback(() => {
    const video = videoRef.current as (HTMLVideoElement & { cancelVideoFrameCallback?: (handle: number) => void }) | null;
    if (frameRef.current !== null) {
      if (frameKindRef.current === 'video' && video?.cancelVideoFrameCallback) video.cancelVideoFrameCallback(frameRef.current);
      else cancelAnimationFrame(frameRef.current);
    }
    frameRef.current = null;
    frameKindRef.current = null;
  }, []);

  const closeLandmarkers = useCallback(() => {
    faceRef.current?.close();
    poseRef.current?.close();
    handRef.current?.close();
    faceRef.current = null;
    poseRef.current = null;
    handRef.current = null;
    faceConnectionsRef.current = [];
    poseConnectionsRef.current = [];
    handConnectionsRef.current = [];
    loadRef.current = null;
  }, []);

  const stopCamera = useCallback((reason: 'user-disabled' | 'track-ended' | 'startup-failure' | 'unrecoverable-error' = 'user-disabled', save = true) => {
    activeRef.current = false;
    clearScheduledFrame();
    processFrameRef.current = null;
    const videoTrack = streamRef.current?.getVideoTracks()[0];
    if (videoTrack && trackEndedRef.current) videoTrack.removeEventListener('ended', trackEndedRef.current);
    trackEndedRef.current = null;
    cameraSessionOwner.release(reason, sessionId);
    streamRef.current = null;
    if (videoRef.current) videoRef.current.srcObject = null;
    closeLandmarkers();
    setLive(null);
    setLandmarkState('waiting');
    lastSuccessfulFrameAtRef.current = 0;
    staleInferenceRef.current = false;
    const canvas = canvasRef.current;
    if (canvas) canvas.getContext('2d')?.clearRect(0, 0, canvas.width, canvas.height);
    aggregateRef.current = { ...aggregateRef.current, lastSampleAt: null, previousCenter: null };
    smoothRef.current = [];
    previousYawRef.current = null;
    previousHandsRef.current = {};
    setCameraState((current) => current === 'error' ? 'error' : 'off');
    if (save) persistAggregate();
  }, [cameraSessionOwner, clearScheduledFrame, closeLandmarkers, persistAggregate, sessionId]);

  const loadLandmarkers = useCallback(async () => {
    if (faceRef.current && poseRef.current) return;
    if (!loadRef.current) {
      loadRef.current = (async () => {
        await withTFLiteInfoFilteredAsync(async () => {
          const visionTasks = await import('@mediapipe/tasks-vision');
          const vision = await visionTasks.FilesetResolver.forVisionTasks('/mediapipe/wasm');
          const face = await visionTasks.FaceLandmarker.createFromOptions(vision, {
            baseOptions: { modelAssetPath: '/mediapipe/models/face_landmarker.task' },
            runningMode: 'VIDEO', numFaces: 2, minFaceDetectionConfidence: 0.55, minFacePresenceConfidence: 0.55, outputFaceBlendshapes: true, outputFacialTransformationMatrixes: false,
          });
          try {
            const pose = await visionTasks.PoseLandmarker.createFromOptions(vision, {
              baseOptions: { modelAssetPath: '/mediapipe/models/pose_landmarker_lite.task' },
              runningMode: 'VIDEO', numPoses: 1, minPoseDetectionConfidence: 0.5, minPosePresenceConfidence: 0.5,
            });
            faceRef.current = face;
            poseRef.current = pose;
            handRef.current = null;
            faceConnectionsRef.current = visionTasks.FaceLandmarker.FACE_LANDMARKS_TESSELATION;
            poseConnectionsRef.current = visionTasks.PoseLandmarker.POSE_CONNECTIONS;
            handConnectionsRef.current = visionTasks.HandLandmarker.HAND_CONNECTIONS;
            try {
              handRef.current = await visionTasks.HandLandmarker.createFromOptions(vision, {
                baseOptions: { modelAssetPath: '/mediapipe/models/hand_landmarker.task' },
                runningMode: 'VIDEO', numHands: 2,
                minHandDetectionConfidence: 0.5, minHandPresenceConfidence: 0.5, minTrackingConfidence: 0.5,
              });
              setHandModelError(null);
            } catch (error) {
              setHandModelError(error instanceof Error ? `Hand tracking is unavailable: ${error.message}` : 'Hand tracking is unavailable. Face and pose tracking remain active.');
            }
          } catch (error) {
            face.close();
            throw error;
          }
        });
      })();
    }
    try {
      await loadRef.current;
    } catch (error) {
      loadRef.current = null;
      throw error;
    }
  }, []);

  const drawOverlay = useCallback((
    facePoints: Point[] | undefined,
    posePoints: Point[] | undefined,
    handPoints: Point[][],
  ) => {
    const canvas = canvasRef.current;
    const video = videoRef.current;
    if (!canvas || !video || video.videoWidth === 0 || video.videoHeight === 0) return;
    const box = canvas.getBoundingClientRect();
    if (!box.width || !box.height) return;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const width = Math.round(box.width * dpr);
    const height = Math.round(box.height * dpr);
    if (canvas.width !== width || canvas.height !== height) {
      canvas.width = width;
      canvas.height = height;
    }
    const context = canvas.getContext('2d');
    if (!context) return;
    context.setTransform(dpr, 0, 0, dpr, 0, 0);
    context.clearRect(0, 0, box.width, box.height);
    if (!showOverlay) return;
    const transform = getCoverTransform(video.videoWidth, video.videoHeight, box.width, box.height);
    if (!transform) return;
    const project = (point: Point) => mapLandmarkToCover(point, transform, video.videoWidth, video.videoHeight);
    context.save();
    if (showFaceOverlay && facePoints?.length) {
      context.globalAlpha = 0.56;
      drawConnections(context, facePoints, faceConnectionsRef.current, project, '#8dcfff', Math.max(0.55, box.width / 600));
      context.globalAlpha = 0.95;
      drawPoints(context, facePoints, project, '#d1edff', Math.max(0.8, box.width / 500));
    }
    if (showPoseOverlay && posePoints?.length) {
      drawConnections(context, posePoints, poseConnectionsRef.current, project, '#e3b653', Math.max(1.5, box.width / 260), VISIBILITY_THRESHOLD);
      drawPoints(context, posePoints, project, '#fff0bf', Math.max(2, box.width / 220), VISIBILITY_THRESHOLD);
    }
    if (showHandOverlay && handPoints.length) {
      for (const points of handPoints) {
        drawConnections(context, points, handConnectionsRef.current, project, '#46d7b0', Math.max(1.5, box.width / 260), 0.35);
        drawPoints(context, points, project, '#b4ffe9', Math.max(2, box.width / 220), 0.35);
      }
    }
    context.restore();
  }, [showFaceOverlay, showHandOverlay, showOverlay, showPoseOverlay]);

  const startCamera = useCallback(async () => {
    if (!startGateRef.current.acquire()) return;
    if (activeRef.current || cameraState === 'requesting' || cameraState === 'loading') {
      startGateRef.current.release();
      return;
    }
    setCameraError(null);
    setLive(null);
    setLandmarkState('waiting');
    if (!cameraAllowed) {
      setCameraState('error');
      setCameraError('Camera analysis is unavailable because this hearing is no longer active.');
      startGateRef.current.release();
      return;
    }
    setCameraState('requesting');
    try {
      const acquired = await cameraSessionOwner.acquire(sessionId, () => {
        if (!navigator.mediaDevices?.getUserMedia) {
          throw new Error('This browser does not support camera access.');
        }
        return navigator.mediaDevices.getUserMedia({
          audio: false,
          video: { facingMode: 'user', width: { ideal: 1280 }, height: { ideal: 720 }, frameRate: { ideal: 24, max: 30 } },
        });
      });
      const stream = acquired.stream;
      if (!stream) throw new Error('Camera acquisition was cancelled because the hearing ended.');
      if (!mountedRef.current) return;
      streamRef.current = stream;
      const video = videoRef.current;
      if (!video) throw new Error('The camera preview is unavailable.');
      video.srcObject = stream;
      await video.play();
      setCameraState('loading');
      await loadLandmarkers();
      if (!mountedRef.current) {
        closeLandmarkers();
        return;
      }
      if (cameraSessionOwner.getStream(sessionId) !== stream || stream.getVideoTracks()[0]?.readyState === 'ended') {
        throw new Error('The camera stream ended before landmark analysis could start. Re-enable the camera to recover.');
      }
      const videoTrack = stream.getVideoTracks()[0];
      if (videoTrack) {
        const onEnded = () => {
          if (!activeRef.current) return;
          stopCamera('track-ended', false);
          setCameraState('error');
          setCameraError('The camera stream ended. Re-enable the camera to resume on-device analysis.');
          persistAggregate();
        };
        trackEndedRef.current = onEnded;
        videoTrack.addEventListener('ended', onEnded, { once: true });
      }
      activeRef.current = true;
      setCameraState('active');
      let lastAnalysisAt = 0;
      let lastTimestamp = 0;
      let lastVideoTime = -1;
      let consecutiveErrors = 0;
      let hasLoggedFrameError = false;

      const processFrame = (now: number) => {
        if (!activeRef.current || document.visibilityState === 'hidden') return;
        const currentVideo = videoRef.current;
        if (currentVideo && isVideoFrameEligible(currentVideo, now, lastAnalysisAt, lastVideoTime, SAMPLE_INTERVAL_MS) && inferenceGateRef.current.acquire()) {
          lastAnalysisAt = now;
          lastVideoTime = currentVideo.currentTime;
          try {
            const faceLandmarker = faceRef.current;
            const poseLandmarker = poseRef.current;
            if (!faceLandmarker || !poseLandmarker) throw new Error('Face or pose model is unavailable.');
            const timestamp = Math.max(now, lastTimestamp + 1);
            lastTimestamp = timestamp;
            const tracking = trackingRef.current;
            const frameCanvas = inferenceCanvasRef.current ?? document.createElement('canvas');
            inferenceCanvasRef.current = frameCanvas;
            if (frameCanvas.width !== currentVideo.videoWidth || frameCanvas.height !== currentVideo.videoHeight) {
              frameCanvas.width = currentVideo.videoWidth;
              frameCanvas.height = currentVideo.videoHeight;
            }
            const frameContext = frameCanvas.getContext('2d');
            if (!frameContext) throw new Error('The local inference frame is unavailable.');
            frameContext.drawImage(currentVideo, 0, 0, frameCanvas.width, frameCanvas.height);
            const inferenceStartedAt = performance.now();
            const { faceResult, poseResult, handResult } = withTFLiteInfoFiltered(() => {
              const faceResult = tracking.face ? faceLandmarker.detectForVideo(frameCanvas, timestamp) : undefined;
              const poseResult = tracking.pose ? poseLandmarker.detectForVideo(frameCanvas, timestamp) : undefined;
              const handResult = tracking.hands ? handRef.current?.detectForVideo(frameCanvas, timestamp) : undefined;
              return { faceResult, poseResult, handResult };
            });
            const inferenceMilliseconds = performance.now() - inferenceStartedAt;
            const posePoints = poseResult?.landmarks?.[0] as Point[] | undefined;
            const rawFaceLandmarks = faceResult?.faceLandmarks as Point[][] | undefined;
            const rawFaceDetected = Boolean(rawFaceLandmarks?.length);
            const rawPoseDetected = Boolean(poseResult?.landmarks?.length);
            const facePoints = selectAlignedFaceLandmarks(rawFaceLandmarks, posePoints);
            const faceBlendshapes = faceResult?.faceBlendshapes?.[0]?.categories ?? [];
            const hands = (handResult?.landmarks ?? []) as Point[][];
            const handedness = (handResult?.handedness ?? []).map((categories) => String(categories[0]?.categoryName ?? 'unknown').toLowerCase());
            lastSuccessfulFrameAtRef.current = now;
            staleInferenceRef.current = false;
            const observation = derivePresentationObservation(
              facePoints, posePoints, aggregateRef.current.previousCenter, previousYawRef.current,
              previousHandsRef.current, hands, handedness, tracking.hands && Boolean(handRef.current),
              tracking.face, tracking.pose, faceBlendshapes, rawFaceDetected, rawPoseDetected,
            );
            const hasFace = observation.faceDetected === true;
            const hasPose = observation.poseDetected === true;
            const hasHands = observation.handVisible === true;
            setLandmarkState(hasFace && hasPose ? 'both' : hasFace ? 'face' : hasPose ? 'pose' : hasHands ? 'hand' : 'none');
            const deliveryActive = isEligibleDeliveryObservation({
              pageVisible: document.visibilityState === 'visible',
              micActive: studentSpeakingRef.current,
              paused: false,
              voiceActive: studentSpeakingRef.current,
              aiSpeechActive: aiSpeechActiveRef.current,
            });
            aggregateRef.current = addPresentationSample(aggregateRef.current, observation, now, deliveryActive, inferenceMilliseconds, stageRef.current);
            previousYawRef.current = observation.yawProxy;
            previousHandsRef.current = observation.handCenters;
            const smoothed = smoothPresentationObservation(smoothRef.current, observation);
            smoothRef.current = smoothed.window;
            setCameraError(null);
            consecutiveErrors = 0;
            hasLoggedFrameError = false;
            const diagnosticReasons = new Set(observation.diagnosticReasons);
            if (rawFaceDetected && !facePoints) diagnosticReasons.add('face-pose-alignment-rejected');
            if (process.env.NODE_ENV !== 'production' && diagnosticReasons.size > 0 && now - lastDiagnosticAtRef.current >= 5_000) {
              lastDiagnosticAtRef.current = now;
              console.debug('Courtly MediaPipe frame diagnostics', {
                timestamp,
                reasons: [...diagnosticReasons],
              });
            }
            if (now - previousUiUpdateRef.current >= UI_UPDATE_INTERVAL_MS) {
              previousUiUpdateRef.current = now;
              drawOverlay(facePoints, posePoints, hands);
              const canvas = canvasRef.current;
              if (canvas) canvas.dataset.observationTimestamp = String(timestamp);
              setLive({ ...smoothed, observedAt: timestamp });
              setSummary(buildPresentationSummary(aggregateRef.current, sessionId));
            }
          } catch (error) {
            consecutiveErrors += 1;
            setLandmarkState('error');
            setLive(null);
            const canvas = canvasRef.current;
            if (canvas) {
              const context = canvas.getContext('2d');
              context?.setTransform(1, 0, 0, 1, 0, 0);
              context?.clearRect(0, 0, canvas.width, canvas.height);
            }
            setCameraError(consecutiveErrors >= 3
              ? 'Landmark inference is retrying after repeated frame errors. The camera is still connected; disable and re-enable it if tracking does not recover.'
              : 'A camera frame could not be analyzed. Tracking will retry on the next frame.');
            if (!hasLoggedFrameError) {
              console.error('Courtly on-device landmark inference failed for a video frame.', error);
              hasLoggedFrameError = true;
            }
          } finally {
            inferenceGateRef.current.release();
          }
        }
        if (!activeRef.current || !currentVideo || document.hidden) return;
        const videoWithCallback = currentVideo as HTMLVideoElement & {
          requestVideoFrameCallback?: (callback: (now: number) => void) => number;
        };
        if (videoWithCallback.requestVideoFrameCallback) {
          frameKindRef.current = 'video';
          frameRef.current = videoWithCallback.requestVideoFrameCallback(processFrame);
        } else {
          frameKindRef.current = 'animation';
          frameRef.current = requestAnimationFrame(processFrame);
        }
      };
      processFrameRef.current = processFrame;
      processFrame(performance.now());
    } catch (error) {
      if (!mountedRef.current) {
        closeLandmarkers();
        return;
      }
      if (streamRef.current) cameraSessionOwner.release('startup-failure', sessionId);
      streamRef.current = null;
      if (videoRef.current) videoRef.current.srcObject = null;
      closeLandmarkers();
      setLandmarkState('waiting');
      const name = error instanceof DOMException ? error.name : '';
      setCameraError(
        name === 'NotAllowedError' || name === 'PermissionDeniedError'
          ? 'Camera permission was denied. Allow camera access in browser settings, or continue without webcam analysis.'
          : name === 'NotFoundError' || name === 'DevicesNotFoundError'
            ? 'No camera is available. The courtroom remains usable without webcam analysis.'
            : error instanceof Error
              ? `Webcam analysis could not start: ${error.message}`
              : 'Webcam analysis could not start. The courtroom remains usable.',
      );
      setCameraState('error');
    } finally {
      startGateRef.current.release();
    }
  }, [cameraAllowed, cameraSessionOwner, cameraState, closeLandmarkers, drawOverlay, loadLandmarkers, persistAggregate, sessionId, stopCamera]);

  const restoreCameraAnalysis = useCallback(() => {
    if (!cameraSessionOwner.getStream(sessionId)) {
      if (cameraSessionOwner.getLastReleaseReason(sessionId) === 'track-ended') {
        setCameraState('error');
        setCameraError('The camera stream ended while this panel was unavailable. Your saved observations remain available. Re-enable the camera to resume analysis.');
      }
      return;
    }
    void startCamera();
  }, [cameraSessionOwner, sessionId, startCamera]);

  useEffect(() => {
    const restoreTimer = window.setTimeout(() => restoreCameraAnalysis(), 0);
    return () => window.clearTimeout(restoreTimer);
  }, [restoreCameraAnalysis]);

  useEffect(() => {
    const handleVisibility = () => {
      if (document.visibilityState === 'hidden') {
        clearScheduledFrame();
        aggregateRef.current = { ...aggregateRef.current, lastSampleAt: null, lastDeliverySampleAt: null };
        setLive(null);
        setLandmarkState('waiting');
        const canvas = canvasRef.current;
        if (canvas) canvas.getContext('2d')?.clearRect(0, 0, canvas.width, canvas.height);
        persistAggregate();
        return;
      }
      staleInferenceRef.current = false;
      lastSuccessfulFrameAtRef.current = 0;
      setCameraError(null);
      if (activeRef.current) processFrameRef.current?.(performance.now());
    };
    document.addEventListener('visibilitychange', handleVisibility);
    return () => document.removeEventListener('visibilitychange', handleVisibility);
  }, [clearScheduledFrame, persistAggregate]);

  useEffect(() => {
    mountedRef.current = true;
    const videoElement = videoRef.current;
    if (process.env.NODE_ENV === 'development') console.info('[Courtly camera lifecycle]', { event: 'panel-mounted', reason: 'courtroom-render' });
    return () => {
      mountedRef.current = false;
      activeRef.current = false;
      clearScheduledFrame();
      processFrameRef.current = null;
      const videoTrack = streamRef.current?.getVideoTracks()[0];
      if (videoTrack && trackEndedRef.current) videoTrack.removeEventListener('ended', trackEndedRef.current);
      trackEndedRef.current = null;
      if (process.env.NODE_ENV === 'development') console.info('[Courtly camera lifecycle]', { event: 'panel-unmounted', reason: 'component-cleanup', streamRetained: Boolean(cameraSessionOwner.getStream(sessionId)) });
      streamRef.current = null;
      if (videoElement) videoElement.srcObject = null;
      persistAggregate();
      closeLandmarkers();
    };
  }, [cameraSessionOwner, clearScheduledFrame, closeLandmarkers, persistAggregate, sessionId]);

  useEffect(() => {
    if (cameraState !== 'active') return undefined;
    const freshnessTimer = window.setInterval(() => {
      if (document.visibilityState === 'hidden') return;
      const lastSuccessAt = lastSuccessfulFrameAtRef.current;
      if (lastSuccessAt && !isInferenceFresh(lastSuccessAt, performance.now()) && !staleInferenceRef.current) {
        staleInferenceRef.current = true;
        setLive(null);
        setLandmarkState('error');
        const canvas = canvasRef.current;
        if (canvas) {
          const context = canvas.getContext('2d');
          context?.setTransform(1, 0, 0, 1, 0, 0);
          context?.clearRect(0, 0, canvas.width, canvas.height);
        }
        setCameraError('No recent valid camera frames were analyzed. Tracking will resume when fresh frames return.');
      }
    }, 1000);
    return () => window.clearInterval(freshnessTimer);
  }, [cameraState]);

  const isBusy = cameraState === 'requesting' || cameraState === 'loading';
  const trackingLabel = cameraState === 'off' ? 'Camera disabled'
    : cameraState === 'error' ? 'Not available'
      : cameraState === 'requesting' ? 'Requesting permission'
        : cameraState === 'loading' ? 'Loading local models'
          : landmarkState === 'waiting' ? 'Waiting for video frames'
            : landmarkState === 'none' ? 'Insufficient landmark evidence'
              : landmarkState === 'error' ? 'Frame retrying'
                : landmarkState === 'both' ? 'Face and upper body observed'
                  : landmarkState === 'hand' ? 'Hands observed'
                  : landmarkState === 'face' ? 'Face observed; upper body unavailable' : 'Upper body observed; face unavailable';

  return (
    <section className="court-camera-live-panel" aria-label="Live camera and presentation analysis" data-testid="presentation-analysis">
      <div className={`court-camera-viewport relative overflow-hidden ${cameraState === 'active' ? 'is-live' : 'is-off'}`}>
        <video ref={videoRef} muted playsInline autoPlay className={`absolute inset-0 h-full w-full scale-x-[-1] object-cover ${cameraState === 'active' ? '' : 'invisible'}`} aria-label="Your live camera preview" />
        <canvas ref={canvasRef} className={`pointer-events-none absolute inset-0 h-full w-full scale-x-[-1] ${cameraState === 'active' && showOverlay ? '' : 'hidden'}`} aria-hidden="true" />
        {cameraState !== 'active' && (
          <div className="court-camera-off-state">
            <span className="court-camera-off-icon"><Camera className="h-5 w-5" /></span>
            <Button type="button" size="sm" onClick={() => void startCamera()} disabled={isBusy} className="court-camera-enable">
              {isBusy ? <Loader2 className="mr-1.5 h-3.5 w-3.5 animate-spin" /> : <Camera className="mr-1.5 h-3.5 w-3.5" />}
              {cameraState === 'error' ? 'Try camera again' : isBusy ? 'Starting…' : 'Enable camera'}
            </Button>
          </div>
        )}
        <span className="court-camera-you">You · Advocate</span>
        {cameraState === 'active' && <span className="court-camera-state-badge" aria-live="polite">{trackingLabel}</span>}
      </div>

      <div className="court-camera-controls">
        <span className="court-camera-caption"><Video className="h-3.5 w-3.5" />Live camera</span>
        <div className="court-camera-control-actions">
          {cameraState === 'active' && <Button type="button" size="sm" variant="outline" onClick={() => stopCamera()} className="court-camera-toggle-button h-9 text-[11px]"><CameraOff className="mr-1.5 h-3.5 w-3.5" />Turn off</Button>}
          <Button type="button" size="sm" variant="ghost" onClick={() => setIsExpanded((value) => !value)} aria-expanded={isExpanded} aria-controls={`presentation-analysis-content-${sessionId}`} className="court-camera-toggle-button h-9 text-[11px]">
            {isExpanded ? <ChevronUp className="mr-1.5 h-3.5 w-3.5" /> : <ChevronDown className="mr-1.5 h-3.5 w-3.5" />}
            {isExpanded ? 'Hide details' : 'Delivery & settings'}
          </Button>
        </div>
      </div>

      <div id={`presentation-analysis-content-${sessionId}`} hidden={!isExpanded} className="court-camera-details grid min-w-0 gap-3">
        <p className="text-[10px] text-muted-foreground">Face, upper-body and hand landmarks run locally in this browser. Only session aggregates are kept in local browser storage; no webcam frames or full landmark history are uploaded or saved. Overlays are optional so you can keep a clean preview.</p>
        <fieldset className="flex flex-wrap gap-x-4 gap-y-2 text-[11px] text-muted-foreground">
          <legend className="sr-only">Independent landmark overlay and tracking controls</legend>
          <label className="flex items-center gap-2"><input type="checkbox" checked={showOverlay} onChange={(event) => setShowOverlay(event.target.checked)} />Show overlays</label>
          <label className="flex items-center gap-2"><input type="checkbox" checked={showFaceOverlay} onChange={(event) => setShowFaceOverlay(event.target.checked)} />Face mesh</label>
          <label className="flex items-center gap-2"><input type="checkbox" checked={showPoseOverlay} onChange={(event) => setShowPoseOverlay(event.target.checked)} />Pose skeleton</label>
          <label className="flex items-center gap-2"><input type="checkbox" checked={showHandOverlay} onChange={(event) => setShowHandOverlay(event.target.checked)} />Hand skeleton</label>
          <label className="flex items-center gap-2"><input type="checkbox" checked={trackFace} onChange={(event) => setTrackFace(event.target.checked)} />Track face</label>
          <label className="flex items-center gap-2"><input type="checkbox" checked={trackPose} onChange={(event) => setTrackPose(event.target.checked)} />Track body</label>
          <label className="flex items-center gap-2"><input type="checkbox" checked={trackHands} onChange={(event) => setTrackHands(event.target.checked)} />Track hands</label>
        </fieldset>
        <div className="grid grid-cols-1 gap-1.5 text-[11px] sm:grid-cols-2" data-observation-timestamp={live?.observedAt ?? ''}>
          <p><span className="font-medium">Face detection:</span> {!trackFace ? 'Tracking disabled' : observationLabel(live?.faceDetected ?? null, 'Detected', 'Not detected')}</p>
          <p><span className="font-medium">Face measurement anchors:</span> {!trackFace ? 'Tracking disabled' : observationLabel(live?.faceGeometryAvailable ?? null, 'Available', 'Insufficient landmarks')}</p>
          <p><span className="font-medium">Upper-body detector:</span> {!trackPose ? 'Tracking disabled' : observationLabel(live?.poseDetected ?? null, 'Detected', 'Not detected')}</p>
          <p><span className="font-medium">Upper-body landmarks:</span> {!trackPose ? 'Tracking disabled' : observationLabel(live?.poseVisible ?? null, 'Complete', 'Insufficient visibility')}</p>
          <p><span className="font-medium">Head orientation proxy:</span> {observationLabel(live?.approximatelyForwardFacing ?? null, 'Approximately forward', 'Turned to the side')}</p>
          <p><span className="font-medium">Camera framing:</span> {observationLabel(live?.cameraFramed ?? null, 'Face and shoulders in frame', 'Adjust framing')}</p>
          <p><span className="font-medium">Shoulders:</span> {observationLabel(live?.shoulderAligned ?? null, 'Approximately level', 'Different vertical positions')}</p>
          <p><span className="font-medium">Head and shoulder alignment:</span> {observationLabel(live?.headShoulderAligned ?? null, 'Approximately centered', 'Offset in this camera view')}</p>
          <p><span className="font-medium">Upper-body movement:</span> {observationLabel(live?.movementStable ?? null, 'Position steady', 'Position changed')}</p>
          <p><span className="font-medium">Facial movement:</span> {percentage(summary?.mouthMovementPercent ?? null)} of eligible face observations with detectable jaw movement</p>
          <p><span className="font-medium">Hands:</span> {!trackHands ? 'Tracking disabled' : handModelError ? 'Not available' : observationLabel(live?.handVisible ?? null, 'Observed', 'Not visible in frame')}</p>
          <p><span className="font-medium">Hand movement:</span> {!trackHands ? 'Tracking disabled' : handModelError ? 'Not available' : live?.handVisible !== true ? live?.handVisible === false ? 'No hand detected' : 'Waiting for inference' : !live.handMovementObserved ? 'Insufficient evidence' : live.handMovementCount > 0 ? 'Movement observed' : 'No movement observed'}</p>
        </div>
        <p className="text-[10px] text-muted-foreground" aria-live="polite">
          Session-wide observation quality: {summary?.available
            ? `${summary.sampleCount} valid frames over ${summary.trackingDurationSeconds}s; ${summary.trackingCoveragePercent ?? 'unavailable'}% had visible landmarks${summary.averageInferenceMilliseconds === null ? '' : `; average local inference ${summary.averageInferenceMilliseconds} ms`}.`
            : 'Insufficient observations so far.'}
          {summary?.deliveryAvailable ? ` During detected student speech (${summary.deliverySampleCount} frame samples): camera framing ${summary.deliveryCameraFramingPercent ?? 'unavailable'}%, face visibility ${summary.deliveryFaceVisibilityPercent ?? 'unavailable'}%.` : ''}
        </p>
        <p className="text-[10px] text-muted-foreground">Orientation is a geometric head-direction proxy, not eye contact. Shoulder and torso measurements are camera-relative observations, not medical posture assessments. Hands outside the frame are recorded as unavailable, never as poor presentation.</p>
        {landmarkState === 'none' && <p role="status" className="text-[10px] text-amber-700 dark:text-amber-300">No face or upper-body landmarks are visible in this frame. Improve lighting or framing; detection continues automatically.</p>}
        {trackHands && handModelError && <p role="status" className="text-[10px] text-amber-700 dark:text-amber-300">{handModelError}</p>}
        {summary?.available ? (
        <section className="mt-3 rounded-lg border border-border/70 bg-background/50 p-3" aria-label="Session presentation observations" data-testid="presentation-session-summary">
          <h3 className="text-xs font-semibold">Session-wide observation summary</h3>
          <p className="mt-1 text-[10px] text-muted-foreground">{summary.trackingDurationSeconds}s observed across {summary.sampleCount} valid inference frames · {percentage(summary.trackingCoveragePercent)} frames had visible landmarks.</p>
          <p className="mt-1 text-[10px] text-muted-foreground">Each percentage needs at least 15 valid observations. Available evidence: face {summary.observationCounts.face}, upper body {summary.observationCounts.upperBody}, hands {summary.observationCounts.hands}, orientation {summary.observationCounts.orientation} frames.</p>
          <dl className="mt-2 grid grid-cols-2 gap-x-3 gap-y-1.5 text-[10px] sm:grid-cols-3">
            <div><dt className="text-muted-foreground">Session-wide face detection</dt><dd>{percentage(summary.faceVisibilityPercent)}</dd></div>
            <div><dt className="text-muted-foreground">Session-wide complete upper-body landmarks</dt><dd>{percentage(summary.upperBodyVisibilityPercent)}</dd></div>
            <div><dt className="text-muted-foreground">Hands visible</dt><dd>{percentage(summary.handVisibilityPercent)}</dd></div>
            <div><dt className="text-muted-foreground">Head forward / left / right</dt><dd>{percentage(summary.forwardFacingPercent)} / {percentage(summary.leftFacingPercent)} / {percentage(summary.rightFacingPercent)}</dd></div>
            <div><dt className="text-muted-foreground">Shoulder alignment</dt><dd>{percentage(summary.shoulderAlignmentPercent)}</dd></div>
            <div><dt className="text-muted-foreground">Head / shoulder alignment</dt><dd>{percentage(summary.headShoulderAlignmentPercent)}</dd></div>
            <div><dt className="text-muted-foreground">Observable head movement</dt><dd>{percentage(summary.headMovementPercent)}</dd></div>
            <div><dt className="text-muted-foreground">Camera framing</dt><dd>{percentage(summary.cameraFramingPercent)}</dd></div>
            <div><dt className="text-muted-foreground">Observable hand movement frames</dt><dd>{percentage(summary.handMovementPercent)}</dd></div>
            <div><dt className="text-muted-foreground">Upper-body position stability</dt><dd>{percentage(summary.movementStabilityPercent)}</dd></div>
          </dl>
          <ul className="mt-2 list-inside list-disc space-y-1 text-[10px] text-muted-foreground">{summary.suggestions.map((suggestion) => <li key={suggestion}>{suggestion}</li>)}</ul>
          <p className="mt-2 text-[9px] text-muted-foreground">These observations are separate from the eight legal advocacy rubric scores and do not affect evaluation.</p>
        </section>
      ) : cameraState === 'off' && (summary?.sampleCount ?? 0) > 0 ? (
        <p className="mt-2 text-[10px] text-muted-foreground" data-testid="presentation-capture-summary">{EMPTY_SUMMARY_TEXT}</p>
      ) : null}
      </div>

      {cameraError && <p role="status" className="mt-2 text-[11px] text-amber-700 dark:text-amber-300">{cameraError}</p>}
    </section>
  );
}
