'use client';

import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useAppStore } from '@/lib/store';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { Button } from '@/components/ui/button';
import { Label } from '@/components/ui/label';
import { Badge } from '@/components/ui/badge';
import {
  Sparkles, CheckCircle2, Mic, Camera, CameraOff, Volume2, Square,
  ChevronRight, ChevronLeft
} from 'lucide-react';
import { toast } from 'sonner';
import { httpCourtroomService, getAuthToken } from '@/services/http';
import { selectAudioRecordingMimeType } from '@/app/courtroom/audio-recording.mjs';
import {
  buildMicrophoneConstraints,
  combineCalibrationAudio,
  hasVerifiedMicrophoneCapture,
  microphonePermissionStatus,
  ONBOARDING_AUDIO_STATUSES,
  ONBOARDING_RECORDING_LIMIT_MS,
} from './onboarding-calibration.mjs';
import {
  COURTLY_LEGAL_SCOPE_NOTICE,
  COURTLY_PRODUCT_JURISDICTION,
  COURTLY_PRACTICE_DOMAIN,
  COURTLY_STUDENT_EXPERIENCE_LEVELS,
  normalizeStudentExperienceLevel,
} from '@/data/product-profile.mjs';

export function OnboardingModal() {
  const { isOnboardingOpen, closeOnboarding, currentUser, updateUserPreferences } = useAppStore();
  const [step, setStep] = useState(1);

  const [studyLevel, setStudyLevel] = useState(normalizeStudentExperienceLevel(currentUser.studyLevel));
  const [selectedInterests, setSelectedInterests] = useState<string[]>(currentUser.legalInterests || ['Commercial Law', 'Contract Law']);
  const [selectedGoals, setSelectedGoals] = useState<string[]>(currentUser.learningGoals || ['Improve cross-examination', 'Master oral advocacy']);
  const [microphoneStatus, setMicrophoneStatus] = useState<string>(ONBOARDING_AUDIO_STATUSES.NOT_TESTED);
  const [transcriptionStatus, setTranscriptionStatus] = useState<string>(ONBOARDING_AUDIO_STATUSES.NOT_TESTED);
  const [microphoneDevices, setMicrophoneDevices] = useState<MediaDeviceInfo[]>([]);
  const [selectedMicrophoneId, setSelectedMicrophoneId] = useState('');
  const [microphoneInputLevel, setMicrophoneInputLevel] = useState(0);
  const [recordedAudio, setRecordedAudio] = useState<Blob | null>(null);
  const [recordedAudioUrl, setRecordedAudioUrl] = useState<string | null>(null);
  const [recognizedText, setRecognizedText] = useState('');
  const [calibrationMessage, setCalibrationMessage] = useState('');
  const [cameraPreviewActive, setCameraPreviewActive] = useState(false);
  const [cameraMessage, setCameraMessage] = useState('');
  const [voiceTestStatus, setVoiceTestStatus] = useState<'idle' | 'speaking' | 'played' | 'unavailable'>('idle');
  const microphoneStreamRef = useRef<MediaStream | null>(null);
  const microphoneRecorderRef = useRef<MediaRecorder | null>(null);
  const microphoneChunksRef = useRef<Blob[]>([]);
  const audioContextRef = useRef<AudioContext | null>(null);
  const audioFrameRef = useRef<number | null>(null);
  const recordingTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const peakInputLevelRef = useRef(0);
  const cameraStreamRef = useRef<MediaStream | null>(null);
  const cameraPreviewRef = useRef<HTMLVideoElement | null>(null);
  const audioUrlRef = useRef<string | null>(null);
  const voiceUtteranceRef = useRef<SpeechSynthesisUtterance | null>(null);
  const microphoneAttemptRef = useRef(0);
  const cameraAttemptRef = useRef(0);

  const allInterests = [
    'Commercial Law', 'Contract Law', 'Business Disputes', 'Corporate Governance',
    'Evidence Review', 'Witness Examination', 'Mooting & Oral Advocacy'
  ];

  const allGoals = [
    'Improve cross-examination skills',
    'Handle rapid judicial questions under pressure',
    'Separate established facts from disputed claims',
    'Structure concise opening and closing submissions',
    'Present exhibits clearly and accurately'
  ];

  const toggleInterest = (interest: string) => {
    setSelectedInterests(prev =>
      prev.includes(interest) ? prev.filter(i => i !== interest) : [...prev, interest]
    );
  };

  const toggleGoal = (goal: string) => {
    setSelectedGoals(prev =>
      prev.includes(goal) ? prev.filter(g => g !== goal) : [...prev, goal]
    );
  };

  const stopMeter = useCallback(() => {
    if (audioFrameRef.current !== null) cancelAnimationFrame(audioFrameRef.current);
    audioFrameRef.current = null;
    if (audioContextRef.current) {
      void audioContextRef.current.close().catch(() => undefined);
      audioContextRef.current = null;
    }
    setMicrophoneInputLevel(0);
  }, []);

  const stopVoiceTest = useCallback(() => {
    const utterance = voiceUtteranceRef.current;
    voiceUtteranceRef.current = null;
    if (typeof window !== 'undefined' && 'speechSynthesis' in window) window.speechSynthesis.cancel();
    if (utterance) {
      utterance.onstart = null;
      utterance.onend = null;
      utterance.onerror = null;
    }
    setVoiceTestStatus('idle');
  }, []);

  const releaseMicrophoneResources = useCallback(() => {
    microphoneAttemptRef.current += 1;
    if (recordingTimerRef.current) clearTimeout(recordingTimerRef.current);
    recordingTimerRef.current = null;
    const recorder = microphoneRecorderRef.current;
    microphoneRecorderRef.current = null;
    if (recorder) {
      recorder.ondataavailable = null;
      recorder.onstop = null;
      recorder.onerror = null;
      try { if (recorder.state !== 'inactive') recorder.stop(); } catch { /* Recorder may already have stopped. */ }
    }
    for (const track of microphoneStreamRef.current?.getTracks() ?? []) track.stop();
    microphoneStreamRef.current = null;
    microphoneChunksRef.current = [];
    stopMeter();
  }, [stopMeter]);

  const releaseCameraResources = useCallback(() => {
    cameraAttemptRef.current += 1;
    for (const track of cameraStreamRef.current?.getTracks() ?? []) track.stop();
    cameraStreamRef.current = null;
    if (cameraPreviewRef.current) cameraPreviewRef.current.srcObject = null;
    setCameraPreviewActive(false);
  }, []);

  const releaseCalibrationResources = useCallback(() => {
    releaseMicrophoneResources();
    releaseCameraResources();
    stopVoiceTest();
    if (audioUrlRef.current) URL.revokeObjectURL(audioUrlRef.current);
    audioUrlRef.current = null;
    setRecordedAudioUrl(null);
  }, [releaseCameraResources, releaseMicrophoneResources, stopVoiceTest]);

  useEffect(() => {
    if (!isOnboardingOpen || step !== 3) return undefined;
    return () => releaseCalibrationResources();
  }, [isOnboardingOpen, releaseCalibrationResources, step]);

  const refreshMicrophoneDevices = async () => {
    if (!navigator.mediaDevices?.enumerateDevices) return [];
    const devices = (await navigator.mediaDevices.enumerateDevices()).filter((device) => device.kind === 'audioinput');
    setMicrophoneDevices(devices);
    return devices;
  };

  const stopMicrophoneTest = () => {
    if (recordingTimerRef.current) clearTimeout(recordingTimerRef.current);
    recordingTimerRef.current = null;
    const recorder = microphoneRecorderRef.current;
    if (!recorder) return;
    if (recorder.state === 'recording' || recorder.state === 'paused') {
      setCalibrationMessage('Finishing the test recording…');
      try { recorder.stop(); } catch { setMicrophoneStatus(ONBOARDING_AUDIO_STATUSES.FAILED); }
    }
  };

  const startMicrophoneTest = async () => {
    if (typeof navigator === 'undefined' || !navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
      setMicrophoneStatus(ONBOARDING_AUDIO_STATUSES.FAILED);
      setCalibrationMessage('This browser cannot record microphone audio. You can continue in text-only mode.');
      return;
    }
    releaseMicrophoneResources();
    if (audioUrlRef.current) URL.revokeObjectURL(audioUrlRef.current);
    audioUrlRef.current = null;
    setRecordedAudioUrl(null);
    setRecordedAudio(null);
    setRecognizedText('');
    setTranscriptionStatus(ONBOARDING_AUDIO_STATUSES.NOT_TESTED);
    setCalibrationMessage('Speak the test sentence below. The recording stays in this page until you leave onboarding.');
    setMicrophoneStatus(ONBOARDING_AUDIO_STATUSES.REQUESTING_PERMISSION);
    stopVoiceTest();
    const attempt = ++microphoneAttemptRef.current;
    try {
      const stream = await navigator.mediaDevices.getUserMedia(buildMicrophoneConstraints(selectedMicrophoneId));
      if (attempt !== microphoneAttemptRef.current) {
        for (const track of stream.getTracks()) track.stop();
        return;
      }
      microphoneStreamRef.current = stream;
      const audioTrack = stream.getAudioTracks()[0];
      if (!audioTrack) {
        releaseCalibrationResources();
        setMicrophoneStatus(ONBOARDING_AUDIO_STATUSES.NO_DEVICE);
        setCalibrationMessage('The browser did not provide an audio input track. Choose another microphone and retry.');
        return;
      }
      const devices = await refreshMicrophoneDevices();
      const activeDeviceId = audioTrack.getSettings().deviceId;
      if (activeDeviceId) setSelectedMicrophoneId(activeDeviceId);
      if (!devices.length) {
        releaseCalibrationResources();
        setMicrophoneStatus(ONBOARDING_AUDIO_STATUSES.NO_DEVICE);
        setCalibrationMessage('No microphone input device was found. Connect a microphone or continue with text.');
        return;
      }

      peakInputLevelRef.current = 0;
      try {
        const audioContext = new AudioContext();
        const analyser = audioContext.createAnalyser();
        analyser.fftSize = 512;
        audioContext.createMediaStreamSource(stream).connect(analyser);
        audioContextRef.current = audioContext;
        const samples = new Uint8Array(analyser.fftSize);
        const updateMeter = () => {
          analyser.getByteTimeDomainData(samples);
          let energy = 0;
          for (const sample of samples) {
            const value = (sample - 128) / 128;
            energy += value * value;
          }
          const level = Math.min(100, Math.round(Math.sqrt(energy / samples.length) * 350));
          peakInputLevelRef.current = Math.max(peakInputLevelRef.current, level);
          setMicrophoneInputLevel(level);
          audioFrameRef.current = requestAnimationFrame(updateMeter);
        };
        updateMeter();
      } catch {
        setCalibrationMessage('Audio recording is available, but this browser cannot show a live input meter.');
      }

      const mimeType = selectAudioRecordingMimeType(MediaRecorder);
      const recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
      microphoneRecorderRef.current = recorder;
      microphoneChunksRef.current = [];
      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) microphoneChunksRef.current.push(event.data);
      };
      recorder.onerror = () => {
        setMicrophoneStatus(ONBOARDING_AUDIO_STATUSES.FAILED);
        setCalibrationMessage('The browser stopped the microphone recording unexpectedly. Check the device and retry.');
        releaseCalibrationResources();
      };
      recorder.onstop = () => {
        microphoneRecorderRef.current = null;
        const blob = combineCalibrationAudio(microphoneChunksRef.current, recorder.mimeType || 'audio/webm');
        microphoneChunksRef.current = [];
        for (const track of microphoneStreamRef.current?.getTracks() ?? []) track.stop();
        microphoneStreamRef.current = null;
        stopMeter();
        if (!blob) {
          setMicrophoneStatus(ONBOARDING_AUDIO_STATUSES.NO_SPEECH);
          setCalibrationMessage('No audio was captured. Check the selected device and retry.');
          return;
        }
        if (audioUrlRef.current) URL.revokeObjectURL(audioUrlRef.current);
        const objectUrl = URL.createObjectURL(blob);
        audioUrlRef.current = objectUrl;
        setRecordedAudio(blob);
        setRecordedAudioUrl(objectUrl);
        if (hasVerifiedMicrophoneCapture(blob, peakInputLevelRef.current)) {
          setMicrophoneStatus(ONBOARDING_AUDIO_STATUSES.VERIFIED);
          setCalibrationMessage('Microphone capture verified. Play the recording or verify its words with Faster-Whisper.');
        } else {
          setMicrophoneStatus(ONBOARDING_AUDIO_STATUSES.NO_SPEECH);
          setCalibrationMessage('The recording contained little or no microphone input. Check the device and retry.');
        }
      };
      recorder.start(250);
      setMicrophoneStatus(ONBOARDING_AUDIO_STATUSES.RECORDING);
      setCalibrationMessage('Recording. Say: “I am testing Courtly’s microphone.”');
      recordingTimerRef.current = setTimeout(() => stopMicrophoneTest(), ONBOARDING_RECORDING_LIMIT_MS);
    } catch (error) {
      const status = microphonePermissionStatus(error);
      releaseCalibrationResources();
      setMicrophoneStatus(status);
      setCalibrationMessage(status === ONBOARDING_AUDIO_STATUSES.PERMISSION_DENIED
        ? 'Microphone permission was denied. Allow access in browser settings and retry, or continue with text.'
        : status === ONBOARDING_AUDIO_STATUSES.NO_DEVICE
          ? 'No microphone input is available. Connect a microphone or continue with text.'
          : 'Microphone test failed. Check the selected device and browser permissions, then retry.');
    }
  };

  const transcribeCalibration = async () => {
    if (!recordedAudio) return;
    if (!getAuthToken()) {
      setTranscriptionStatus(ONBOARDING_AUDIO_STATUSES.TRANSCRIPTION_UNAVAILABLE);
      setCalibrationMessage('Microphone capture is verified. Sign in to verify recognized text with Faster-Whisper.');
      return;
    }
    setTranscriptionStatus(ONBOARDING_AUDIO_STATUSES.PROCESSING);
    setCalibrationMessage('Sending this short recording to the authenticated Faster-Whisper calibration route. It will not create a hearing or progress record.');
    try {
      const result = await httpCourtroomService.transcribeCalibrationAudio(recordedAudio);
      const text = result.text.trim();
      if (!text) {
        setTranscriptionStatus(ONBOARDING_AUDIO_STATUSES.NO_SPEECH);
        setCalibrationMessage('No speech was recognized. Speak clearly and record another test sentence.');
        return;
      }
      setRecognizedText(text);
      setTranscriptionStatus(ONBOARDING_AUDIO_STATUSES.VERIFIED);
      setCalibrationMessage('Microphone capture and speech recognition are verified for this test sentence.');
    } catch (error) {
      const status = (error as { status?: number })?.status;
      const message = error instanceof Error ? error.message : '';
      if (status === 503 || /faster-whisper|transcription is unavailable/iu.test(message)) {
        setTranscriptionStatus(ONBOARDING_AUDIO_STATUSES.TRANSCRIPTION_UNAVAILABLE);
        setCalibrationMessage('Microphone capture is verified, but Faster-Whisper is unavailable. You can still use typed submissions.');
      } else if (status === 422 || /no english speech/iu.test(message)) {
        setTranscriptionStatus(ONBOARDING_AUDIO_STATUSES.NO_SPEECH);
        setCalibrationMessage('No speech was recognized. Speak clearly and record another test sentence.');
      } else {
        setTranscriptionStatus(ONBOARDING_AUDIO_STATUSES.FAILED);
        setCalibrationMessage('Speech verification failed. Retry the transcription or continue with text.');
      }
    }
  };

  const testAiVoice = () => {
    if (!('speechSynthesis' in window) || typeof SpeechSynthesisUtterance === 'undefined') {
      setVoiceTestStatus('unavailable');
      return;
    }
    stopVoiceTest();
    const utterance = new SpeechSynthesisUtterance('This is Courtly voice playback. You may stop this message at any time.');
    voiceUtteranceRef.current = utterance;
    utterance.onstart = () => { if (voiceUtteranceRef.current === utterance) setVoiceTestStatus('speaking'); };
    utterance.onend = () => { if (voiceUtteranceRef.current === utterance) { voiceUtteranceRef.current = null; setVoiceTestStatus('played'); } };
    utterance.onerror = () => { if (voiceUtteranceRef.current === utterance) { voiceUtteranceRef.current = null; setVoiceTestStatus('unavailable'); } };
    try {
      window.speechSynthesis.speak(utterance);
      setVoiceTestStatus('speaking');
    } catch {
      voiceUtteranceRef.current = null;
      setVoiceTestStatus('unavailable');
    }
  };

  const startCameraTest = async () => {
    setCameraMessage('');
    const attempt = ++cameraAttemptRef.current;
    try {
      for (const track of cameraStreamRef.current?.getTracks() ?? []) track.stop();
      cameraStreamRef.current = null;
      const stream = await navigator.mediaDevices.getUserMedia({ audio: false, video: { facingMode: 'user' } });
      if (attempt !== cameraAttemptRef.current) {
        for (const track of stream.getTracks()) track.stop();
        return;
      }
      cameraStreamRef.current = stream;
      if (cameraPreviewRef.current) {
        cameraPreviewRef.current.srcObject = stream;
        await cameraPreviewRef.current.play();
      }
      setCameraPreviewActive(true);
      setCameraMessage('Camera preview is live. Frames are not uploaded.');
    } catch (error) {
      const status = microphonePermissionStatus(error);
      setCameraPreviewActive(false);
      setCameraMessage(status === ONBOARDING_AUDIO_STATUSES.PERMISSION_DENIED
        ? 'Camera permission was denied. You can continue without camera analysis.'
        : 'Camera test is unavailable. You can continue without camera analysis.');
    }
  };

  const stopCameraTest = () => {
    for (const track of cameraStreamRef.current?.getTracks() ?? []) track.stop();
    cameraStreamRef.current = null;
    if (cameraPreviewRef.current) cameraPreviewRef.current.srcObject = null;
    setCameraPreviewActive(false);
    setCameraMessage('Camera is off.');
  };

  const handleFinish = () => {
    updateUserPreferences({
      preferredJurisdiction: COURTLY_PRODUCT_JURISDICTION,
      studyLevel,
      legalInterests: selectedInterests,
      learningGoals: selectedGoals,
    });
    toast.success('Advocate profile personalized!');
    closeOnboarding();
  };

  return (
    <Dialog open={isOnboardingOpen} onOpenChange={(open) => !open && closeOnboarding()}>
      <DialogContent className="sm:max-w-[540px] max-h-[90vh] overflow-y-auto p-6 border-border">
        <DialogHeader className="space-y-1">
          <div className="flex items-center justify-between">
            <Badge variant="outline" className="text-[10px] font-mono">
              Step {step} of 3
            </Badge>
            <span className="text-xs text-muted-foreground">Advocate Onboarding</span>
          </div>
          <DialogTitle className="text-lg font-serif font-bold pt-1">
            {step === 1 && 'Student Profile and Product Focus'}
            {step === 2 && 'Practice Focus and Learning Goals'}
            {step === 3 && 'Microphone and Voice Test'}
          </DialogTitle>
          <DialogDescription className="text-xs text-muted-foreground">
            {step === 1 && COURTLY_LEGAL_SCOPE_NOTICE}
            {step === 2 && 'Customize your simulation recommendations and AI judicial evaluation criteria.'}
            {step === 3 && 'Test a real microphone recording, play it back, and optionally verify recognized text. Camera testing is optional.'}
          </DialogDescription>
        </DialogHeader>

        {/* Step 1: Pakistan product focus and student experience */}
        {step === 1 && (
          <div className="space-y-4 py-3">
            <div className="grid gap-2 sm:grid-cols-2">
              <div className="rounded-lg border border-primary/30 bg-primary/5 p-3">
                <div className="text-[10px] font-semibold uppercase tracking-wide text-muted-foreground">Product jurisdiction</div>
                <div className="mt-1 text-sm font-semibold text-foreground">{COURTLY_PRODUCT_JURISDICTION}</div>
              </div>
              <div className="rounded-lg border border-border bg-background p-3">
                <div className="text-[10px] font-semibold uppercase tracking-wide text-muted-foreground">Practice domain</div>
                <div className="mt-1 text-sm font-semibold text-foreground">{COURTLY_PRACTICE_DOMAIN}</div>
              </div>
            </div>

            <div className="space-y-2">
              <Label className="text-xs font-semibold">Your study or practice experience</Label>
              <div className="grid grid-cols-2 gap-2">
                {COURTLY_STUDENT_EXPERIENCE_LEVELS.map((lvl) => (
                  <button
                    key={lvl}
                    type="button"
                    onClick={() => setStudyLevel(lvl)}
                    className={`py-2 px-3 rounded-md text-center text-xs font-medium border transition-all ${
                      studyLevel === lvl
                        ? 'border-primary bg-primary/10 text-primary font-semibold'
                        : 'border-border text-muted-foreground hover:bg-muted'
                    }`}
                  >
                    {lvl}
                  </button>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* Step 2: Legal Interests & Goals */}
        {step === 2 && (
          <div className="space-y-4 py-3">
            <div className="space-y-2">
              <Label className="text-xs font-semibold">Areas of Legal Practice (Select up to 4)</Label>
              <div className="flex flex-wrap gap-1.5">
                {allInterests.map((interest) => {
                  const isSelected = selectedInterests.includes(interest);
                  return (
                    <button
                      key={interest}
                      type="button"
                      onClick={() => toggleInterest(interest)}
                      className={`text-xs px-2.5 py-1 rounded-full border transition-all ${
                        isSelected
                          ? 'bg-primary text-primary-foreground border-primary font-medium shadow-xs'
                          : 'bg-background border-border text-muted-foreground hover:border-primary/50'
                      }`}
                    >
                      {interest}
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="space-y-2 pt-2">
              <Label className="text-xs font-semibold">Advocacy Development Goals</Label>
              <div className="space-y-2">
                {allGoals.map((goal) => {
                  const isChecked = selectedGoals.includes(goal);
                  return (
                    <div
                      key={goal}
                      onClick={() => toggleGoal(goal)}
                      className={`flex items-center gap-2.5 p-2 rounded-md border text-xs cursor-pointer transition-all ${
                        isChecked ? 'border-primary/50 bg-primary/5 text-foreground' : 'border-border text-muted-foreground hover:bg-muted/40'
                      }`}
                    >
                      <CheckCircle2 className={`w-3.5 h-3.5 ${isChecked ? 'text-primary' : 'text-muted-foreground/40'}`} />
                      <span>{goal}</span>
                    </div>
                  );
                })}
              </div>
            </div>
          </div>
        )}

        {/* Step 3: Device calibration */}
        {step === 3 && (
          <div className="max-h-[60vh] space-y-4 overflow-y-auto py-3 pr-1">
            <section className="space-y-3 rounded-xl border border-border bg-muted/20 p-4" aria-label="Microphone calibration">
              <div>
                <h3 className="text-sm font-semibold text-foreground">Test your microphone</h3>
                <p className="mt-1 text-xs text-muted-foreground">Courtly will request microphone permission only when you start the test. Say the sentence shown below, stop the recording, then play it back.</p>
              </div>
              <label className="grid gap-1 text-xs font-medium">
                Audio input device
                <select value={selectedMicrophoneId} onChange={(event) => setSelectedMicrophoneId(event.target.value)} disabled={microphoneStatus === ONBOARDING_AUDIO_STATUSES.RECORDING} className="h-9 rounded-md border border-input bg-background px-2 text-sm text-foreground">
                  <option value="">Default microphone</option>
                  {microphoneDevices.map((device, index) => <option key={device.deviceId || `microphone-${index}`} value={device.deviceId}>{device.label || `Microphone ${index + 1}`}</option>)}
                </select>
              </label>
              <p className="rounded-md bg-background p-2 text-sm font-medium text-foreground">“I am testing Courtly’s microphone.”</p>
              <div className="flex flex-wrap gap-2">
                {microphoneStatus === ONBOARDING_AUDIO_STATUSES.RECORDING ? (
                  <Button type="button" variant="destructive" onClick={stopMicrophoneTest} className="gap-2"><Square className="h-3.5 w-3.5" />Stop recording</Button>
                ) : (
                  <Button type="button" onClick={() => void startMicrophoneTest()} disabled={microphoneStatus === ONBOARDING_AUDIO_STATUSES.REQUESTING_PERMISSION} className="gap-2">
                    <Mic className="h-3.5 w-3.5" />{microphoneStatus === ONBOARDING_AUDIO_STATUSES.REQUESTING_PERMISSION ? 'Requesting permission…' : microphoneStatus === ONBOARDING_AUDIO_STATUSES.VERIFIED ? 'Retry microphone test' : 'Start microphone test'}
                  </Button>
                )}
                {recordedAudio && <Button type="button" variant="outline" onClick={() => void transcribeCalibration()} disabled={transcriptionStatus === ONBOARDING_AUDIO_STATUSES.PROCESSING} className="gap-2">{transcriptionStatus === ONBOARDING_AUDIO_STATUSES.PROCESSING ? 'Checking speech…' : 'Verify recognized text'}</Button>}
              </div>
              {microphoneStatus === ONBOARDING_AUDIO_STATUSES.RECORDING && <div className="flex items-center gap-2" data-testid="onboarding-microphone-meter"><span className="text-xs text-muted-foreground">Live input</span><div role="meter" aria-label="Microphone input level" aria-valuemin={0} aria-valuemax={100} aria-valuenow={microphoneInputLevel} className="h-2 flex-1 overflow-hidden rounded bg-muted"><div className="h-full bg-emerald-500 transition-[width]" style={{ width: `${microphoneInputLevel}%` }} /></div><span className="w-8 text-right text-xs tabular-nums">{microphoneInputLevel}%</span></div>}
              <p className="text-xs text-muted-foreground" aria-live="polite" data-testid="onboarding-microphone-status">Microphone: {microphoneStatus.replaceAll('-', ' ')}. Speech recognition: {transcriptionStatus.replaceAll('-', ' ')}.</p>
              {calibrationMessage && <p className="text-xs text-foreground" role="status">{calibrationMessage}</p>}
              {recordedAudioUrl && <audio className="w-full" controls src={recordedAudioUrl} aria-label="Recorded microphone test playback" />}
              {recognizedText && <div className="rounded-md border border-emerald-600/30 bg-emerald-50 p-3 text-sm text-emerald-950 dark:bg-emerald-950/30 dark:text-emerald-100"><strong>Recognized text</strong><p className="mt-1">{recognizedText}</p></div>}
              <p className="text-[11px] leading-relaxed text-muted-foreground">Calibration audio is limited to 15 seconds and is held only in this page. Faster-Whisper checks the text through an authenticated route without creating a hearing or academic progress. If you are not signed in or transcription is unavailable, you can still review the recording and use text submissions.</p>
            </section>

            <section className="space-y-2 rounded-xl border border-border bg-background p-3" aria-label="AI voice playback test">
              <div className="flex items-center gap-2 text-sm font-semibold"><Volume2 className="h-4 w-4 text-primary" />Test AI voice playback</div>
              <div className="flex flex-wrap items-center gap-2">
                <Button type="button" size="sm" variant="outline" onClick={testAiVoice} disabled={voiceTestStatus === 'speaking'}>Play test voice</Button>
                <Button type="button" size="sm" variant="outline" onClick={stopVoiceTest} disabled={voiceTestStatus !== 'speaking'}>Stop AI speech</Button>
                <span className="text-xs text-muted-foreground" role="status">{voiceTestStatus === 'speaking' ? 'AI voice is speaking' : voiceTestStatus === 'played' ? 'Test voice finished' : voiceTestStatus === 'unavailable' ? 'Browser voice playback is unavailable' : 'Voice test not run'}</span>
              </div>
            </section>

            <section className="space-y-2 rounded-xl border border-border bg-background p-3" aria-label="Optional camera test">
              <div className="flex items-center gap-2 text-sm font-semibold"><Camera className="h-4 w-4 text-primary" />Optional camera test</div>
              <div className="flex flex-wrap items-center gap-2">
                <Button type="button" size="sm" variant="outline" onClick={() => void startCameraTest()} disabled={cameraPreviewActive}><Camera className="mr-1 h-3.5 w-3.5" />Test camera</Button>
                <Button type="button" size="sm" variant="outline" onClick={stopCameraTest} disabled={!cameraPreviewActive}><CameraOff className="mr-1 h-3.5 w-3.5" />Stop camera</Button>
                {cameraMessage && <span className="text-xs text-muted-foreground" role="status">{cameraMessage}</span>}
              </div>
              {cameraPreviewActive && <video ref={cameraPreviewRef} muted playsInline autoPlay className="aspect-video w-full rounded-md bg-slate-950 object-cover" aria-label="Temporary camera test preview" />}
              {!cameraPreviewActive && <video ref={cameraPreviewRef} muted playsInline autoPlay className="hidden" aria-hidden="true" />}
            </section>

            <section className="rounded-lg border border-border bg-muted/30 p-3 text-xs">
              <div className="font-semibold text-foreground">Text-only mode is always available</div>
              <p className="mt-1 text-muted-foreground">You can skip device testing and type every submission in the courtroom.</p>
            </section>
          </div>
        )}

        <DialogFooter className="flex items-center justify-between sm:justify-between border-t border-border pt-4">
          {step > 1 ? (
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => setStep(step - 1)}
              className="gap-1 text-xs"
            >
              <ChevronLeft className="w-3.5 h-3.5" />
              <span>Back</span>
            </Button>
          ) : (
            <div />
          )}

          {step < 3 ? (
            <Button
              type="button"
              size="sm"
              onClick={() => setStep(step + 1)}
              className="gap-1 text-xs"
            >
              <span>Continue</span>
              <ChevronRight className="w-3.5 h-3.5" />
            </Button>
          ) : (
            <Button
              type="button"
              size="sm"
              onClick={handleFinish}
              className="gap-1 text-xs bg-primary text-primary-foreground font-semibold"
            >
              <span>Continue to Dashboard</span>
              <Sparkles className="w-3.5 h-3.5" />
            </Button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
