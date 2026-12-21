module.exports = [
"[externals]/next/dist/server/app-render/module-loading/track-module-loading.external.js [external] (next/dist/server/app-render/module-loading/track-module-loading.external.js, cjs)", ((__turbopack_context__, module, exports) => {

var mod = __turbopack_context__.x("next/dist/server/app-render/module-loading/track-module-loading.external.js", () => require("next/dist/server/app-render/module-loading/track-module-loading.external.js"));

module.exports = mod;
}),
"[project]/src/app/courtroom/audio-recording.mjs [app-ssr] (ecmascript)", ((__turbopack_context__) => {
"use strict";

__turbopack_context__.s([
    "selectAudioRecordingMimeType",
    ()=>selectAudioRecordingMimeType,
    "supportsAudioRecording",
    ()=>supportsAudioRecording
]);
const PREFERRED_AUDIO_TYPES = [
    'audio/webm;codecs=opus',
    'audio/webm',
    'audio/mp4'
];
function selectAudioRecordingMimeType(MediaRecorderConstructor) {
    if (!MediaRecorderConstructor || typeof MediaRecorderConstructor.isTypeSupported !== 'function') return '';
    return PREFERRED_AUDIO_TYPES.find((type)=>MediaRecorderConstructor.isTypeSupported(type)) || '';
}
function supportsAudioRecording(scope = globalThis) {
    return Boolean(scope?.MediaRecorder && scope?.navigator?.mediaDevices?.getUserMedia);
}
}),
"[project]/src/app/courtroom/case-data.mjs [app-ssr] (ecmascript)", ((__turbopack_context__) => {
"use strict";

__turbopack_context__.s([
    "getCourtroomStageMetadata",
    ()=>getCourtroomStageMetadata,
    "selectCourtroomCaseData",
    ()=>selectCourtroomCaseData
]);
const NOVA_STAGE_METADATA = [
    {
        stageName: 'Preliminary Submissions',
        stageDescription: 'Formal appearance, procedural housekeeping, and identification of the key issues in dispute.'
    },
    {
        stageName: 'Claimant Opening Submissions',
        stageDescription: 'Setting out the legal theory, the material breach of the Master Freight Agreement, and the resulting damages.'
    },
    {
        stageName: 'Examination-in-Chief',
        stageDescription: 'Leading the first witness through their direct evidence regarding the damaged optical sensors.'
    },
    {
        stageName: 'Cross-Examination',
        stageDescription: 'Opposing counsel cross-examines the witness; opportunities to raise evidentiary objections.'
    },
    {
        stageName: 'Closing Submissions',
        stageDescription: 'Synthesising evidence, addressing force majeure and mitigation arguments, and concluding advocacy.'
    },
    {
        stageName: 'Judicial Determination',
        stageDescription: 'The presiding judge delivers oral reasons and enters judgment.'
    }
];
const GENERAL_STAGE_METADATA = [
    {
        stageName: 'Preliminary Submissions',
        stageDescription: 'Formal appearances, procedural housekeeping, and identification of the issues in dispute.'
    },
    {
        stageName: 'Claimant Submissions',
        stageDescription: 'The claimant presents its position, supporting facts, and requested relief.'
    },
    {
        stageName: 'Examination-in-Chief',
        stageDescription: 'The claimant examines a witness about matters within that witness’s knowledge.'
    },
    {
        stageName: 'Cross-Examination',
        stageDescription: 'Opposing counsel tests the witness evidence and may raise relevant objections.'
    },
    {
        stageName: 'Closing Submissions',
        stageDescription: 'The parties address how the hearing record supports their positions and requested outcomes.'
    },
    {
        stageName: 'Judicial Determination',
        stageDescription: 'The Judge gives a reasoned decision based on the case record.'
    }
];
function getCourtroomStageMetadata(caseFile, stageIndex) {
    const caseId = String(caseFile?.simulationId ?? caseFile?.slug ?? caseFile?.id ?? '').toLowerCase().replaceAll('-', '_');
    const isNovaCase = caseId === 'contract_breach_demo' || caseFile?.title === 'Nova Systems v. Solis Logistics';
    const stages = isNovaCase ? NOVA_STAGE_METADATA : GENERAL_STAGE_METADATA;
    const index = Number.isInteger(stageIndex) ? Math.max(0, Math.min(stageIndex, stages.length - 1)) : 0;
    return stages[index];
}
function selectCourtroomCaseData({ isRealSession, expectedSimulationId, fetchedDossier, activeCaseFile }) {
    if (!isRealSession) return activeCaseFile || null;
    const matchesSession = (caseFile)=>Boolean(caseFile && expectedSimulationId && (String(caseFile.simulationId) === String(expectedSimulationId) || String(caseFile.id) === String(expectedSimulationId)));
    if (matchesSession(fetchedDossier)) return fetchedDossier;
    if (matchesSession(activeCaseFile)) return activeCaseFile;
    return null;
}
}),
"[project]/src/app/courtroom/evaluation-eligibility.mjs [app-ssr] (ecmascript)", ((__turbopack_context__) => {
"use strict";

__turbopack_context__.s([
    "MIN_SUBSTANTIVE_TURN_WORDS",
    ()=>MIN_SUBSTANTIVE_TURN_WORDS,
    "calculateEvaluationEligibility",
    ()=>calculateEvaluationEligibility
]);
const MIN_SUBSTANTIVE_TURN_WORDS = 8;
const isSubstantive = (text)=>typeof text === 'string' && text.trim().split(/\s+/).filter(Boolean).length >= MIN_SUBSTANTIVE_TURN_WORDS;
function calculateEvaluationEligibility(transcript = []) {
    const judgeOpening = transcript.some((turn)=>turn?.speakerId === 'part-judge' && Number(turn.stage) === 0 && isSubstantive(turn.text));
    const studentSubmissions = transcript.filter((turn)=>turn?.speakerId === 'part-student' && isSubstantive(turn.text)).length;
    const counselResponses = transcript.filter((turn)=>turn?.speakerId === 'part-opp-counsel' && isSubstantive(turn.text)).length;
    const missing = [];
    if (!judgeOpening) missing.push('a saved Judge opening');
    if (studentSubmissions < 2) {
        missing.push(`${2 - studentSubmissions} more substantive Student Advocate submission${studentSubmissions === 1 ? '' : 's'}`);
    }
    if (counselResponses < 1) missing.push('one substantive Opposing Counsel response');
    return {
        judgeOpening,
        studentSubmissions,
        counselResponses,
        eligible: missing.length === 0,
        missing
    };
}
}),
"[project]/src/app/courtroom/page.tsx [app-ssr] (ecmascript)", ((__turbopack_context__) => {
"use strict";

__turbopack_context__.s([
    "default",
    ()=>CourtroomPage
]);
var __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[project]/node_modules/next/dist/server/route-modules/app-page/vendored/ssr/react-jsx-dev-runtime.js [app-ssr] (ecmascript)");
// ============================================================
// COURTLY — Live Courtroom Page
// Phase 7: Real-Time Courtroom Experience
//
// Key Phase 7 changes:
//   DEF-7B-01: AI transcript entries now use String(turn.id) as canonical ID,
//              matching adaptTurnToTranscriptEntry, eliminating duplicates on
//              page refresh. addTranscriptEntry in the store already deduplicates.
//   DEF-7B-02: Separate isAwaitingAI state from isSubmittingTurn so the UI
//              distinguishes "sending your argument" from "AI is responding".
//   Task 7C  : apiFetch now has a 90 s timeout; orchestration uses 120 s
//              because it may chain two sequential LLM calls.
//   Task 7E  : Participant-specific AI waiting messages derived from stage.
//   Task 7F  : speechService.speak() wired to real HTTP AI turns.
//   Task 7G  : Clear "re-submit to recover" hint when orchestration fails
//              after the student turn has been persisted.
//   Task 7H  : Global action lock prevents conflicting UI actions while any
//              async courtroom operation is in flight.
// ============================================================
var __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[project]/node_modules/next/dist/server/route-modules/app-page/vendored/ssr/react.js [app-ssr] (ecmascript)");
var __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$navigation$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[project]/node_modules/next/navigation.js [app-ssr] (ecmascript)");
var __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$scale$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__Scale$3e$__ = __turbopack_context__.i("[project]/node_modules/lucide-react/dist/esm/icons/scale.mjs [app-ssr] (ecmascript) <export default as Scale>");
var __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$mic$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__Mic$3e$__ = __turbopack_context__.i("[project]/node_modules/lucide-react/dist/esm/icons/mic.mjs [app-ssr] (ecmascript) <export default as Mic>");
var __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$volume$2d$2$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__Volume2$3e$__ = __turbopack_context__.i("[project]/node_modules/lucide-react/dist/esm/icons/volume-2.mjs [app-ssr] (ecmascript) <export default as Volume2>");
var __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$volume$2d$x$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__VolumeX$3e$__ = __turbopack_context__.i("[project]/node_modules/lucide-react/dist/esm/icons/volume-x.mjs [app-ssr] (ecmascript) <export default as VolumeX>");
var __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$play$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__Play$3e$__ = __turbopack_context__.i("[project]/node_modules/lucide-react/dist/esm/icons/play.mjs [app-ssr] (ecmascript) <export default as Play>");
var __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$pause$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__Pause$3e$__ = __turbopack_context__.i("[project]/node_modules/lucide-react/dist/esm/icons/pause.mjs [app-ssr] (ecmascript) <export default as Pause>");
var __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$square$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__Square$3e$__ = __turbopack_context__.i("[project]/node_modules/lucide-react/dist/esm/icons/square.mjs [app-ssr] (ecmascript) <export default as Square>");
var __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$gavel$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__Gavel$3e$__ = __turbopack_context__.i("[project]/node_modules/lucide-react/dist/esm/icons/gavel.mjs [app-ssr] (ecmascript) <export default as Gavel>");
var __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$file$2d$text$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__FileText$3e$__ = __turbopack_context__.i("[project]/node_modules/lucide-react/dist/esm/icons/file-text.mjs [app-ssr] (ecmascript) <export default as FileText>");
var __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$book$2d$open$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__BookOpen$3e$__ = __turbopack_context__.i("[project]/node_modules/lucide-react/dist/esm/icons/book-open.mjs [app-ssr] (ecmascript) <export default as BookOpen>");
var __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$send$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__Send$3e$__ = __turbopack_context__.i("[project]/node_modules/lucide-react/dist/esm/icons/send.mjs [app-ssr] (ecmascript) <export default as Send>");
var __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$clock$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__Clock$3e$__ = __turbopack_context__.i("[project]/node_modules/lucide-react/dist/esm/icons/clock.mjs [app-ssr] (ecmascript) <export default as Clock>");
var __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$arrow$2d$right$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__ArrowRight$3e$__ = __turbopack_context__.i("[project]/node_modules/lucide-react/dist/esm/icons/arrow-right.mjs [app-ssr] (ecmascript) <export default as ArrowRight>");
var __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$triangle$2d$alert$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__AlertTriangle$3e$__ = __turbopack_context__.i("[project]/node_modules/lucide-react/dist/esm/icons/triangle-alert.mjs [app-ssr] (ecmascript) <export default as AlertTriangle>");
var __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$loader$2d$circle$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__Loader2$3e$__ = __turbopack_context__.i("[project]/node_modules/lucide-react/dist/esm/icons/loader-circle.mjs [app-ssr] (ecmascript) <export default as Loader2>");
var __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$refresh$2d$cw$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__RefreshCw$3e$__ = __turbopack_context__.i("[project]/node_modules/lucide-react/dist/esm/icons/refresh-cw.mjs [app-ssr] (ecmascript) <export default as RefreshCw>");
var __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$zap$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__Zap$3e$__ = __turbopack_context__.i("[project]/node_modules/lucide-react/dist/esm/icons/zap.mjs [app-ssr] (ecmascript) <export default as Zap>");
var __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$lib$2f$store$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[project]/src/lib/store.ts [app-ssr] (ecmascript)");
var __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$lib$2f$runtime$2d$mode$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[project]/src/lib/runtime-mode.ts [app-ssr] (ecmascript)");
var __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$button$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[project]/src/components/ui/button.tsx [app-ssr] (ecmascript)");
var __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$badge$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[project]/src/components/ui/badge.tsx [app-ssr] (ecmascript)");
var __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$textarea$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[project]/src/components/ui/textarea.tsx [app-ssr] (ecmascript)");
var __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$tabs$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[project]/src/components/ui/tabs.tsx [app-ssr] (ecmascript)");
var __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$courtroom$2f$ObjectionModal$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[project]/src/components/courtroom/ObjectionModal.tsx [app-ssr] (ecmascript)");
var __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$legal$2f$EvidenceViewerModal$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[project]/src/components/legal/EvidenceViewerModal.tsx [app-ssr] (ecmascript)");
var __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$courtroom$2f$PresentationAnalysis$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[project]/src/components/courtroom/PresentationAnalysis.tsx [app-ssr] (ecmascript)");
var __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$legal$2f$CaseFileModal$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[project]/src/components/legal/CaseFileModal.tsx [app-ssr] (ecmascript)");
var __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$lib$2f$audio$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[project]/src/lib/audio.ts [app-ssr] (ecmascript)");
var __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$sonner$2f$dist$2f$index$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[project]/node_modules/sonner/dist/index.mjs [app-ssr] (ecmascript)");
var __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$index$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$locals$3e$__ = __turbopack_context__.i("[project]/src/services/http/index.ts [app-ssr] (ecmascript) <locals>");
var __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$simulation$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[project]/src/services/http/simulation.ts [app-ssr] (ecmascript)");
var __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$courtroom$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[project]/src/services/http/courtroom.ts [app-ssr] (ecmascript)");
var __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$client$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[project]/src/services/http/client.ts [app-ssr] (ecmascript)");
var __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$index$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$locals$3e$__ = __turbopack_context__.i("[project]/src/services/index.ts [app-ssr] (ecmascript) <locals>");
var __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$app$2f$courtroom$2f$session$2d$restoration$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[project]/src/app/courtroom/session-restoration.mjs [app-ssr] (ecmascript)");
var __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$app$2f$courtroom$2f$case$2d$data$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[project]/src/app/courtroom/case-data.mjs [app-ssr] (ecmascript)");
var __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$app$2f$courtroom$2f$speech$2d$input$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[project]/src/app/courtroom/speech-input.mjs [app-ssr] (ecmascript)");
var __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$app$2f$courtroom$2f$audio$2d$recording$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[project]/src/app/courtroom/audio-recording.mjs [app-ssr] (ecmascript)");
var __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$app$2f$courtroom$2f$evaluation$2d$eligibility$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[project]/src/app/courtroom/evaluation-eligibility.mjs [app-ssr] (ecmascript)");
var __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$data$2f$courtroom$2d$script$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[project]/src/data/courtroom-script.ts [app-ssr] (ecmascript)");
'use client';
;
;
;
;
;
;
;
;
;
;
;
;
;
;
;
;
;
;
;
;
;
;
;
;
const MAX_RECORDING_MS = 60_000;
const MAX_RECORDING_BYTES = 10 * 1024 * 1024;
/**
 * Returns a contextually accurate AI waiting message based on the current
 * courtroom stage. These messages describe what is actually happening
 * orchestration-side rather than a generic "please wait" spinner.
 */ function getAiWaitingMessage(stage) {
    switch(stage){
        case 0:
            return 'Opposing Counsel and the Presiding Judge are considering your submission…';
        case 1:
            return 'Opposing Counsel is preparing a responsive submission…';
        case 2:
            return 'The witness is formulating a response under oath…';
        case 3:
            return 'The witness is responding to cross-examination…';
        case 4:
            return 'Opposing Counsel is preparing closing arguments…';
        case 5:
            return 'The Presiding Judge is deliberating and preparing the final determination…';
        default:
            return 'The court is processing the proceeding…';
    }
}
const EVALUATION_LOADING_MESSAGE = 'Generating and retrieving an evaluation of the saved transcript…';
function CourtroomPage() {
    const activeBackendSessionId = (0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$lib$2f$store$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useAppStore"])((state)=>state.activeSession?.id || state.guestSession?.id || null);
    return /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(CourtroomSession, {}, activeBackendSessionId == null ? 'no-session' : String(activeBackendSessionId), false, {
        fileName: "[project]/src/app/courtroom/page.tsx",
        lineNumber: 84,
        columnNumber: 10
    }, this);
}
function CourtroomSession() {
    const router = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$navigation$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useRouter"])();
    const { activeSimulation, currentUser, isAuthInitialized, activeCaseFile, activeSession, guestSession, setActiveCaseFile, setActiveSimulation, setActiveSession, setGuestSession, setLiveTranscript, setAdmittedEvidenceIds, setRecordedObjections, addRecordedObjection, setRecentRuling, recordedObjections, isGuestMode, selectedRole, selectedDifficulty, speechSynthesisEnabled, courtroomStage, isCourtroomActive, isCourtroomPaused, activeSpeakerId, liveTranscript, admittedEvidenceIds, sessionTimerSeconds, setSelectedRole, setSelectedDifficulty, setVoiceMode, isVoiceMode, setSpeechSynthesisEnabled, startCourtroomSession, pauseCourtroomSession, resumeCourtroomSession, advanceStage, setCourtroomStage, setActiveSpeaker, addTranscriptEntry, openObjectionModal, openEvidenceViewer, openCaseFileModal, tickTimer, resetCourtroomSession } = (0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$lib$2f$store$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useAppStore"])();
    // ── Component state ──────────────────────────────────────────────────────
    const [inputText, setInputText] = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useState"])('');
    const [microphoneState, setMicrophoneState] = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useState"])('idle');
    const [microphoneError, setMicrophoneError] = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useState"])(null);
    const [speechFallbackActive, setSpeechFallbackActive] = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useState"])(false);
    const [recognizedPreview, setRecognizedPreview] = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useState"])('');
    const mediaRecorderRef = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useRef"])(null);
    const microphoneAudioChunksRef = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useRef"])([]);
    const microphoneRecordingTimeoutRef = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useRef"])(null);
    const microphoneStreamRef = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useRef"])(null);
    const microphoneRequestInFlight = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useRef"])(false);
    const microphoneRequestVersion = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useRef"])(0);
    const submissionInFlightRef = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useRef"])(false);
    const beginRequestedSessionIds = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useRef"])(new Set());
    const [speakingTurnId, setSpeakingTurnId] = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useState"])(null);
    /**
   * isSubmittingTurn: true while the student turn POST is in flight.
   * isAwaitingAI: true from the moment the student turn is confirmed by the
   *   backend until the orchestration response is fully applied. Provides
   *   a distinct visual phase ("Opposing Counsel is responding…").
   */ const [isSubmittingTurn, setIsSubmittingTurn] = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useState"])(false);
    const [isAwaitingAI, setIsAwaitingAI] = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useState"])(false);
    const [turnError, setTurnError] = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useState"])(null);
    /**
   * lastSavedTurnId: holds the backend turn ID of a successfully persisted
   * student turn when the subsequent orchestration call failed. This allows
   * the recovery path to inform the user their text was saved.
   */ const [lastSavedTurnId, setLastSavedTurnId] = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useState"])(null);
    const [lastSavedTurnText, setLastSavedTurnText] = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useState"])(null);
    const [isAdvancingStage, setIsAdvancingStage] = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useState"])(false);
    const [stageError, setStageError] = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useState"])(null);
    const [isSessionCompleted, setIsSessionCompleted] = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useState"])(false);
    const [isEarlyEvaluationPending, setIsEarlyEvaluationPending] = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useState"])(false);
    const [isFinishingProceeding, setIsFinishingProceeding] = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useState"])(false);
    const [evaluationReportUnavailable, setEvaluationReportUnavailable] = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useState"])(false);
    const [evaluationEligibilityBlocked, setEvaluationEligibilityBlocked] = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useState"])(false);
    const [evaluationFailureMessage, setEvaluationFailureMessage] = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useState"])('Your recorded hearing is preserved. No score is shown until a real report is available. Retry to check again.');
    const [rightPanelTab, setRightPanelTab] = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useState"])('case');
    /**
   * Ref to track which turn IDs have already been spoken aloud. Prevents
   * duplicate speech when the transcript is synchronized more than once.
   */ const spokenTurnIds = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useRef"])(new Set());
    const activeBackendSessionId = activeSession?.id || guestSession?.id || null;
    const latestJudgeTurn = [
        ...liveTranscript
    ].reverse().find((entry)=>entry.speakerId === 'part-judge');
    const judgeTurns = liveTranscript.filter((entry)=>entry.speakerId === 'part-judge');
    const counselTurns = liveTranscript.filter((entry)=>entry.speakerId === 'part-opp-counsel');
    const witnessTurns = liveTranscript.filter((entry)=>entry.speakerId === 'part-witness');
    const studentTurns = liveTranscript.filter((entry)=>entry.speakerId === 'part-student');
    const evaluationEligibility = (0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$app$2f$courtroom$2f$evaluation$2d$eligibility$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["calculateEvaluationEligibility"])(liveTranscript);
    const currentlySpeakingSpeakerId = liveTranscript.find((entry)=>entry.id === speakingTurnId)?.speakerId;
    const judgeIsSpeaking = currentlySpeakingSpeakerId === 'part-judge';
    const counselIsSpeaking = currentlySpeakingSpeakerId === 'part-opp-counsel';
    const witnessIsSpeaking = currentlySpeakingSpeakerId === 'part-witness';
    const isRealSession = isGuestMode || !__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$lib$2f$runtime$2d$mode$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["IS_MOCK_MODE"];
    const FOUNDATION_SLUG = 'contract_breach_demo';
    /**
   * Global action lock: true while any async courtroom operation is in flight
   * (turn submit, orchestrate, stage advance, final judgment delivery).
   * Used to disable mutually exclusive controls such as "Raise Objection"
   * and "Advance Stage" while another operation completes.
   */ const isCourtroomBusy = isSubmittingTurn || isAwaitingAI || isAdvancingStage || isFinishingProceeding;
    const isEvaluationEligible = evaluationEligibility.eligible;
    // ── Case Dossier Loading ─────────────────────────────────────────────────
    const [isDossierLoading, setIsDossierLoading] = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useState"])(isRealSession);
    const [dossierError, setDossierError] = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useState"])(null);
    const [fetchedDossier, setFetchedDossier] = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useState"])(null);
    const [restorationResult, setRestorationResult] = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useState"])(null);
    const restorationCandidateId = activeSession?.id || guestSession?.id || null;
    const restorationKey = restorationCandidateId == null ? null : `${restorationCandidateId}:${currentUser.id || activeSession?.userId || guestSession?.userId || 'guest'}`;
    const hasRestorationCandidate = restorationCandidateId !== null;
    const restorationError = restorationKey && restorationResult?.key === restorationKey ? restorationResult.error : null;
    const isRestorationPending = isRealSession && (!isAuthInitialized || hasRestorationCandidate && Boolean((0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$client$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["getAuthToken"])()) && restorationResult?.key !== restorationKey);
    const expectedSimulationId = activeSession?.simulationId || (activeSimulation?.id && !activeSimulation.id.startsWith('sim-') ? activeSimulation.id : FOUNDATION_SLUG);
    const loadDossierFromBackend = async ()=>{
        const slug = expectedSimulationId;
        const dossier = await __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$simulation$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["httpSimulationService"].getCaseFile(slug, activeSession?.id);
        if (!dossier) {
            throw new Error('The case dossier could not be retrieved from the server.');
        }
        if (String(dossier.simulationId) !== String(slug)) {
            throw new Error('The server returned a case dossier that does not match this session.');
        }
        return dossier;
    };
    const fetchDossier = async ()=>{
        setIsDossierLoading(true);
        setDossierError(null);
        try {
            const dossier = await loadDossierFromBackend();
            setFetchedDossier(dossier);
            setActiveCaseFile(dossier);
        } catch (err) {
            const msg = err instanceof Error ? err.message : 'Unknown error retrieving case dossier.';
            setDossierError(msg);
        } finally{
            setIsDossierLoading(false);
        }
    };
    (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useEffect"])(()=>{
        if (!isRealSession) return;
        let isCancelled = false;
        async function run() {
            try {
                const dossier = await loadDossierFromBackend();
                if (!isCancelled) {
                    setFetchedDossier(dossier);
                    setActiveCaseFile(dossier);
                    setDossierError(null);
                }
            } catch (err) {
                if (!isCancelled) {
                    const msg = err instanceof Error ? err.message : 'Unknown error retrieving case dossier.';
                    setDossierError(msg);
                }
            } finally{
                if (!isCancelled) {
                    setIsDossierLoading(false);
                }
            }
        }
        run();
        return ()=>{
            isCancelled = true;
        };
    // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [
        isRealSession,
        activeSimulation?.id
    ]);
    // ── Timer interval ───────────────────────────────────────────────────────
    (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useEffect"])(()=>{
        let interval = null;
        if (isCourtroomActive && !isCourtroomPaused) {
            interval = setInterval(()=>{
                tickTimer();
            }, 1000);
        }
        return ()=>{
            if (interval) clearInterval(interval);
        };
    }, [
        isCourtroomActive,
        isCourtroomPaused,
        tickTimer
    ]);
    // ── Determine active dossier ─────────────────────────────────────────────
    const caseData = (0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$app$2f$courtroom$2f$case$2d$data$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["selectCourtroomCaseData"])({
        isRealSession,
        expectedSimulationId,
        fetchedDossier,
        activeCaseFile
    });
    // Participant derivation from case data
    const claimantParty = caseData?.parties?.find((p)=>p.role === 'Claimant' || p.role.toLowerCase().includes('claimant'));
    const defendantParty = caseData?.parties?.find((p)=>p.role === 'Defendant' || p.role.toLowerCase().includes('defendant'));
    const witness1 = caseData?.witnesses?.[0] ?? null;
    const witness2 = caseData?.witnesses?.[1] ?? null;
    const activeWitness = courtroomStage === 3 && witness2 ? witness2 : witness1;
    // Keep the detailed Nova stage copy for that case; other case dossiers use
    // neutral shared stage labels so Level 2–5 hearings do not inherit Nova facts.
    const genericStageMetadata = (0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$app$2f$courtroom$2f$case$2d$data$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["getCourtroomStageMetadata"])(null, courtroomStage);
    const currentStageMetadata = isRealSession ? (0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$app$2f$courtroom$2f$case$2d$data$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["getCourtroomStageMetadata"])(caseData, courtroomStage) : {
        stageName: __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$data$2f$courtroom$2d$script$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["COURTROOM_SCRIPT"][courtroomStage]?.stageName || genericStageMetadata.stageName,
        stageDescription: __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$data$2f$courtroom$2d$script$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["COURTROOM_SCRIPT"][courtroomStage]?.stageDescription || genericStageMetadata.stageDescription
    };
    const currentStageName = currentStageMetadata.stageName;
    const currentStageDesc = currentStageMetadata.stageDescription;
    // ── Session synchronization ──────────────────────────────────────────────
    const syncSessionRecords = async (sessionIdToSync)=>{
        const targetSessionId = sessionIdToSync || activeBackendSessionId;
        if (!isRealSession || !targetSessionId || !(0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$client$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["getAuthToken"])()) return null;
        try {
            const [sessionInfo, persistedTurns, presentedIds, objections] = await Promise.all([
                __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$courtroom$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["httpCourtroomService"].getSession(targetSessionId),
                __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$courtroom$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["httpCourtroomService"].getTranscript(targetSessionId),
                __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$courtroom$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["httpCourtroomService"].getPresentedEvidence(targetSessionId),
                __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$courtroom$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["httpCourtroomService"].getObjections(targetSessionId)
            ]);
            if (sessionInfo && typeof sessionInfo.currentStageIndex === 'number') {
                setCourtroomStage(sessionInfo.currentStageIndex);
            }
            if (sessionInfo && (sessionInfo.status === 'completed' || sessionInfo.earlyEvaluationPending)) {
                setIsSessionCompleted(true);
            }
            setIsEarlyEvaluationPending(Boolean(sessionInfo?.earlyEvaluationPending));
            // Replace the full transcript from backend — adaptTurnToTranscriptEntry
            // uses String(turn.id) as the canonical ID, matching the IDs used in
            // applyOrchestrationResult. addTranscriptEntry deduplicates by ID so
            // calling setLiveTranscript here is safe and idempotent.
            setLiveTranscript(persistedTurns);
            setAdmittedEvidenceIds(presentedIds);
            setRecordedObjections(objections);
            return persistedTurns;
        } catch  {
            // Non-fatal on initial sync; action-level errors surface explicitly.
            return null;
        }
    };
    (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useEffect"])(()=>{
        if (!isRealSession) return;
        if (!isAuthInitialized) return;
        const candidate = activeSession || guestSession;
        const candidateId = candidate?.id;
        if (!candidateId || !(0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$client$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["getAuthToken"])()) return;
        let cancelled = false;
        const currentRestorationKey = `${candidateId}:${currentUser.id || candidate?.userId || 'guest'}`;
        const restore = async ()=>{
            try {
                // Read-only GETs restore state; this path never posts turns or calls
                // orchestration, so refresh cannot generate duplicate model replies.
                const sessionInfo = await __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$courtroom$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["httpCourtroomService"].getSession(candidateId);
                if (!sessionInfo) {
                    if (cancelled) return;
                    setActiveSession(null);
                    if (guestSession?.id === candidateId) setGuestSession(null);
                    resetCourtroomSession();
                    router.replace('/dashboard');
                    return;
                }
                const outcome = (0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$app$2f$courtroom$2f$session$2d$restoration$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["classifySessionRestoration"])({
                    session: sessionInfo,
                    // The session GET is owner-authorized. A just-created guest may not
                    // yet have completed the separate /auth/me bootstrap in this tab.
                    userId: currentUser.id || candidate?.userId,
                    activeMarker: isCourtroomActive,
                    transcriptLength: 0
                });
                if (outcome === 'invalid' || outcome === 'completed') {
                    if (cancelled) return;
                    setActiveSession(null);
                    if (guestSession?.id === candidateId) setGuestSession(null);
                    resetCourtroomSession();
                    router.replace('/dashboard');
                    return;
                }
                const [turns, presentedIds, objections] = await Promise.all([
                    __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$courtroom$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["httpCourtroomService"].getTranscript(candidateId),
                    __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$courtroom$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["httpCourtroomService"].getPresentedEvidence(candidateId),
                    __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$courtroom$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["httpCourtroomService"].getObjections(candidateId)
                ]);
                if (cancelled) return;
                const transcript = (0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$app$2f$courtroom$2f$session$2d$restoration$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["uniqueTranscriptInOrder"])(turns);
                const restoredSession = {
                    ...sessionInfo,
                    transcript,
                    isGuestSession: Boolean(candidate?.isGuestSession || isGuestMode)
                };
                if (outcome === 'docket') {
                    // Keep a fresh session at its setup screen; a saved hearing with any
                    // server turns is promoted to resume below.
                    if (transcript.length > 0) {
                    // Continue into the active restoration path.
                    } else {
                        setActiveSession(restoredSession);
                        setCourtroomStage(sessionInfo.currentStageIndex || 0);
                        setLiveTranscript([]);
                        setAdmittedEvidenceIds(presentedIds);
                        setRecordedObjections(objections);
                        return;
                    }
                }
                const restoredSimulation = await __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$index$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$locals$3e$__["simulationService"].getSimulationById(sessionInfo.simulationId);
                const dossier = await __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$simulation$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["httpSimulationService"].getCaseFile(sessionInfo.simulationId, candidateId);
                if (cancelled) return;
                if (!dossier) throw new Error('The saved session case could not be loaded.');
                setActiveSimulation(restoredSimulation);
                setFetchedDossier(dossier);
                setActiveCaseFile(dossier);
                setActiveSession(restoredSession);
                if (guestSession?.id === candidateId) setGuestSession(restoredSession);
                setIsSessionCompleted(Boolean(restoredSession.earlyEvaluationPending));
                setIsEarlyEvaluationPending(Boolean(restoredSession.earlyEvaluationPending));
                setCourtroomStage(sessionInfo.currentStageIndex || 0);
                setLiveTranscript(transcript);
                setAdmittedEvidenceIds(presentedIds);
                setRecordedObjections(objections);
                startCourtroomSession(sessionInfo.simulationId, restoredSession);
            } catch (error) {
                if (!cancelled) {
                    setRestorationResult({
                        key: currentRestorationKey,
                        error: error instanceof Error ? error.message : 'Unable to restore this hearing.'
                    });
                }
            } finally{
                if (!cancelled) {
                    setRestorationResult((current)=>current?.key === currentRestorationKey ? current : {
                            key: currentRestorationKey,
                            error: null
                        });
                }
            }
        };
        void restore();
        return ()=>{
            cancelled = true;
        };
    // Restoration is intentionally keyed to the persisted session/auth state.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [
        isRealSession,
        isAuthInitialized,
        activeBackendSessionId,
        currentUser.id
    ]);
    // ── Speech helper ────────────────────────────────────────────────────────
    /**
   * Speaks an AI turn aloud, guarded by:
   *  1. speechSynthesisEnabled toggle.
   *  2. spokenTurnIds set — prevents the same turn ID being spoken twice
   *     (e.g. after a transcript sync that re-adds an already-spoken entry).
   *  3. Only AI speaker types are spoken — student turns are never narrated.
   */ const speakAiTurn = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useCallback"])((turnId, text, speakerType)=>{
        if (!speechSynthesisEnabled) return;
        if (spokenTurnIds.current.has(turnId)) return;
        if (speakerType === 'learner') return;
        spokenTurnIds.current.add(turnId);
        const role = speakerType === 'judge' ? 'judge' : speakerType === 'opposing_counsel' ? 'opposing_counsel' : 'witness';
        __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$lib$2f$audio$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["speechService"].speak(text, role, ()=>setSpeakingTurnId(turnId), ()=>setSpeakingTurnId((current)=>current === turnId ? null : current));
    }, [
        speechSynthesisEnabled
    ]);
    const stopMicrophone = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useCallback"])((abort = false)=>{
        const recorder = mediaRecorderRef.current;
        if (microphoneRecordingTimeoutRef.current) {
            clearTimeout(microphoneRecordingTimeoutRef.current);
            microphoneRecordingTimeoutRef.current = null;
        }
        if (abort) {
            microphoneRequestVersion.current += 1;
            microphoneRequestInFlight.current = false;
            if (recorder) {
                recorder.ondataavailable = null;
                recorder.onerror = null;
                recorder.onstop = null;
                try {
                    if (recorder.state !== 'inactive') recorder.stop();
                } catch  {}
            }
            mediaRecorderRef.current = null;
            microphoneAudioChunksRef.current = [];
            (0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$app$2f$courtroom$2f$speech$2d$input$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["stopMediaStream"])(microphoneStreamRef.current);
            microphoneStreamRef.current = null;
            setMicrophoneState('idle');
            return;
        }
        if (recorder && recorder.state !== 'inactive') {
            setMicrophoneState('processing');
            try {
                recorder.stop();
            } catch  {}
            return;
        }
        (0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$app$2f$courtroom$2f$speech$2d$input$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["stopMediaStream"])(microphoneStreamRef.current);
        microphoneStreamRef.current = null;
    }, []);
    const startMicrophone = async ()=>{
        if (microphoneRequestInFlight.current || mediaRecorderRef.current || isCourtroomBusy || isSessionCompleted || isRealSession && courtroomStage >= 5) return;
        if (speakingTurnId || isAwaitingAI) {
            setMicrophoneError('Wait for the AI participant to finish speaking before recording.');
            setMicrophoneState('error');
            return;
        }
        if (recognizedPreview.trim()) {
            setMicrophoneError('Submit or clear the current transcription before recording another argument.');
            setMicrophoneState('error');
            return;
        }
        if (!isRealSession || !activeBackendSessionId || !(0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$client$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["getAuthToken"])()) {
            setSpeechFallbackActive(true);
            setMicrophoneState('error');
            setMicrophoneError('Whisper voice input requires an authenticated live courtroom session. Text-only fallback is active.');
            return;
        }
        if (typeof navigator === 'undefined' || !(0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$app$2f$courtroom$2f$audio$2d$recording$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["supportsAudioRecording"])(window)) {
            setMicrophoneState('error');
            setSpeechFallbackActive(true);
            setMicrophoneError('Microphone recording is unsupported in this browser. Text-only fallback is active.');
            return;
        }
        setMicrophoneError(null);
        microphoneRequestInFlight.current = true;
        const requestVersion = ++microphoneRequestVersion.current;
        setMicrophoneState('requesting');
        try {
            const stream = await navigator.mediaDevices.getUserMedia({
                audio: {
                    echoCancellation: true,
                    noiseSuppression: true,
                    autoGainControl: true
                }
            });
            if (requestVersion !== microphoneRequestVersion.current) {
                (0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$app$2f$courtroom$2f$speech$2d$input$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["stopMediaStream"])(stream);
                return;
            }
            microphoneRequestInFlight.current = false;
            if (isCourtroomBusy || isSessionCompleted || courtroomStage >= 5) {
                (0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$app$2f$courtroom$2f$speech$2d$input$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["stopMediaStream"])(stream);
                setMicrophoneState('idle');
                return;
            }
            microphoneStreamRef.current = stream;
            microphoneAudioChunksRef.current = [];
            const mimeType = (0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$app$2f$courtroom$2f$audio$2d$recording$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["selectAudioRecordingMimeType"])(MediaRecorder);
            const recorderOptions = mimeType ? {
                mimeType
            } : undefined;
            const recorder = recorderOptions ? new MediaRecorder(stream, recorderOptions) : new MediaRecorder(stream);
            mediaRecorderRef.current = recorder;
            setSpeechFallbackActive(false);
            recorder.ondataavailable = (event)=>{
                if (event.data.size > 0) microphoneAudioChunksRef.current.push(event.data);
                const capturedBytes = microphoneAudioChunksRef.current.reduce((total, chunk)=>total + chunk.size, 0);
                if (capturedBytes > MAX_RECORDING_BYTES) {
                    stopMicrophone(true);
                    setMicrophoneError('Recording exceeded 10 MB. Shorten it or type your submission instead.');
                    setSpeechFallbackActive(true);
                    setMicrophoneState('error');
                }
            };
            recorder.onerror = ()=>{
                stopMicrophone(true);
                setMicrophoneError('Microphone recording failed. Check permission and try again; typed input is still available.');
                setSpeechFallbackActive(true);
                setMicrophoneState('error');
            };
            recorder.onstop = ()=>{
                if (microphoneRecordingTimeoutRef.current) {
                    clearTimeout(microphoneRecordingTimeoutRef.current);
                    microphoneRecordingTimeoutRef.current = null;
                }
                (0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$app$2f$courtroom$2f$speech$2d$input$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["stopMediaStream"])(microphoneStreamRef.current);
                microphoneStreamRef.current = null;
                mediaRecorderRef.current = null;
                if (requestVersion !== microphoneRequestVersion.current) {
                    microphoneAudioChunksRef.current = [];
                    return;
                }
                const chunks = microphoneAudioChunksRef.current;
                microphoneAudioChunksRef.current = [];
                const blob = new Blob(chunks, {
                    type: recorder.mimeType || chunks[0]?.type || 'audio/webm'
                });
                if (blob.size === 0) {
                    setMicrophoneError('No audio was recorded. Try again or type your submission.');
                    setSpeechFallbackActive(true);
                    setMicrophoneState('error');
                    return;
                }
                if (blob.size > MAX_RECORDING_BYTES) {
                    setMicrophoneError('Recording exceeded 10 MB. Shorten it or type your submission instead.');
                    setSpeechFallbackActive(true);
                    setMicrophoneState('error');
                    return;
                }
                setMicrophoneState('processing');
                void __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$courtroom$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["httpCourtroomService"].transcribeAudio(activeBackendSessionId, blob).then((result)=>{
                    if (requestVersion !== microphoneRequestVersion.current) return;
                    if (!result.text || !result.text.trim()) throw new Error('No English speech was detected. Try again or type your submission.');
                    setRecognizedPreview(result.text);
                    setSpeechFallbackActive(false);
                    setMicrophoneState('idle');
                    __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$sonner$2f$dist$2f$index$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["toast"].success('Transcription ready. Review and submit it when you are ready.');
                }).catch((error)=>{
                    if (requestVersion !== microphoneRequestVersion.current) return;
                    setMicrophoneError(error instanceof Error ? error.message : 'Speech transcription failed. Typed input is still available.');
                    setSpeechFallbackActive(true);
                    setMicrophoneState('error');
                });
            };
            recorder.start(250);
            setMicrophoneState('listening');
            microphoneRecordingTimeoutRef.current = setTimeout(()=>stopMicrophone(), MAX_RECORDING_MS);
        } catch (error) {
            if (requestVersion !== microphoneRequestVersion.current) return;
            microphoneRequestInFlight.current = false;
            (0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$app$2f$courtroom$2f$speech$2d$input$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["stopMediaStream"])(microphoneStreamRef.current);
            microphoneStreamRef.current = null;
            const permissionDenied = error instanceof DOMException && (error.name === 'NotAllowedError' || error.name === 'PermissionDeniedError');
            setMicrophoneError(permissionDenied ? 'Microphone permission was denied. Allow microphone access in browser settings. Text-only fallback is active.' : 'Microphone could not be started. Check browser permission and try again. Text-only fallback is active.');
            setSpeechFallbackActive(true);
            setMicrophoneState('error');
        }
    };
    (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useEffect"])(()=>()=>{
            microphoneRequestVersion.current += 1;
            microphoneRequestInFlight.current = false;
            if (microphoneRecordingTimeoutRef.current) clearTimeout(microphoneRecordingTimeoutRef.current);
            const recorder = mediaRecorderRef.current;
            if (recorder) {
                recorder.onstop = null;
                recorder.onerror = null;
                recorder.ondataavailable = null;
                try {
                    if (recorder.state !== 'inactive') recorder.stop();
                } catch  {}
            }
            mediaRecorderRef.current = null;
            microphoneAudioChunksRef.current = [];
            (0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$app$2f$courtroom$2f$speech$2d$input$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["stopMediaStream"])(microphoneStreamRef.current);
            microphoneStreamRef.current = null;
            __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$lib$2f$audio$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["speechService"].cancel();
        }, []);
    // ── Orchestration result applier ─────────────────────────────────────────
    /**
   * Applies the OrchestrationResultOut returned from POST /orchestrate.
   *
   * Key Phase 7 fix (DEF-7B-01):
   *   AI turns are now identified by String(t.id) — the canonical backend ID —
   *   instead of the previous `orch-turn-${t.id}` prefix. This matches the ID
   *   produced by adaptTurnToTranscriptEntry, so after a page refresh and
   *   syncSessionRecords(), addTranscriptEntry's deduplication guard correctly
   *   prevents the same turn appearing twice.
   */ const defendantCounselName = defendantParty?.counsel || 'Opposing Counsel';
    const firstWitnessName = witness1?.name || 'Witness';
    const secondWitnessName = witness2?.name || 'Witness';
    const currentSpeakerNames = {
        counselName: defendantCounselName,
        firstWitnessName,
        secondWitnessName
    };
    const applyOrchestrationResult = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useCallback"])((orchResult, stageOverride, speakerNames)=>{
        const activeStage = stageOverride ?? orchResult.current_stage ?? courtroomStage;
        if (orchResult?.turns_generated && orchResult.turns_generated.length > 0) {
            setLastSavedTurnId(null);
            setLastSavedTurnText(null);
            setTurnError(null);
            for (const t of orchResult.turns_generated){
                const speakerId = t.speaker_type === 'judge' ? 'part-judge' : t.speaker_type === 'opposing_counsel' ? 'part-opp-counsel' : 'part-witness';
                const speakerName = t.speaker_type === 'judge' ? 'Presiding Judge' : t.speaker_type === 'opposing_counsel' ? speakerNames.counselName : activeStage === 3 ? speakerNames.secondWitnessName : speakerNames.firstWitnessName;
                const speakerRole = t.speaker_type === 'judge' ? 'Presiding Judge' : t.speaker_type === 'opposing_counsel' ? 'Opposing Counsel' : 'Sworn Witness';
                // Canonical ID: String(t.id) — matches adaptTurnToTranscriptEntry.
                const canonicalId = String(t.id);
                addTranscriptEntry({
                    id: canonicalId,
                    speakerId,
                    speakerName,
                    speakerRole,
                    text: t.text,
                    // Eligibility is computed from the persisted transcript contract,
                    // which requires an explicit stage for the Judge opening.
                    stage: String(t.stage_index),
                    timestamp: new Date(t.created_at || Date.now()).toLocaleTimeString([], {
                        hour: '2-digit',
                        minute: '2-digit',
                        second: '2-digit'
                    }),
                    isKeyMoment: t.speaker_type === 'judge' && Boolean(orchResult.session_completed)
                });
                // Task 7F: speak the AI turn if synthesis is enabled.
                speakAiTurn(canonicalId, t.text, t.speaker_type);
            }
        }
        if (orchResult?.objection) {
            const obj = orchResult.objection;
            const rulingEntry = {
                id: `obj-${obj.id}`,
                objectionId: String(obj.id),
                type: obj.objection_type,
                ruling: obj.ruling,
                reasoning: obj.reasoning || obj.grounds,
                scoreImpact: 0,
                timestamp: obj.created_at
            };
            addRecordedObjection(rulingEntry);
            setRecentRuling(rulingEntry);
        }
        if (orchResult?.active_speaker) {
            const speakerIdMap = {
                judge: 'part-judge',
                opposing_counsel: 'part-opp-counsel',
                witness: 'part-witness',
                learner: 'part-student'
            };
            setActiveSpeaker(speakerIdMap[orchResult.active_speaker] || 'part-student');
        }
        if (orchResult?.current_stage !== undefined && orchResult.current_stage !== courtroomStage) {
            setCourtroomStage(orchResult.current_stage);
        }
        if (orchResult?.session_completed) {
            setIsSessionCompleted(true);
            __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$sonner$2f$dist$2f$index$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["toast"].info('The court proceeding has formally concluded.');
        }
    }, [
        courtroomStage,
        addTranscriptEntry,
        addRecordedObjection,
        setRecentRuling,
        setActiveSpeaker,
        setCourtroomStage,
        speakAiTurn
    ]);
    const beginHearing = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useCallback"])(async (sessionId, speakerNames)=>{
        if (beginRequestedSessionIds.current.has(sessionId)) return;
        beginRequestedSessionIds.current.add(sessionId);
        setStageError(null);
        setIsAwaitingAI(true);
        setActiveSpeaker('part-judge');
        try {
            const result = await __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$courtroom$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["httpCourtroomService"].orchestrate(sessionId, {
                requested_action: 'begin'
            }, {
                timeoutMs: 120_000
            });
            if (!(0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$app$2f$courtroom$2f$session$2d$restoration$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["hasInitialJudgeInstruction"])(result)) {
                throw new Error('The backend returned no initial Judge instruction. The hearing has not started; please retry after the service is available.');
            }
            applyOrchestrationResult(result, 0, speakerNames);
        } catch (error) {
            beginRequestedSessionIds.current.delete(sessionId);
            setActiveSpeaker('part-student');
            const message = error instanceof Error ? error.message : 'The Judge could not begin the hearing.';
            setStageError(`The opening instruction could not be generated: ${message}`);
        } finally{
            setIsAwaitingAI(false);
        }
    }, [
        applyOrchestrationResult,
        setActiveSpeaker
    ]);
    // Start a new Stage 0 hearing only after the owner-validated session,
    // dossier, and active-hearing marker have all restored. Keeping this out of
    // the GET-only restoration effect avoids the race where the session is
    // classified as a docket before startCourtroomSession updates the marker.
    const beginInitialHearing = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useEffectEvent"])((sessionId)=>{
        void beginHearing(sessionId, currentSpeakerNames);
    });
    (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useEffect"])(()=>{
        const candidate = activeSession || guestSession;
        if (!isRealSession || !isAuthInitialized || !isCourtroomActive || isRestorationPending || isDossierLoading || !activeBackendSessionId || !(0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$client$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["getAuthToken"])() || isSessionCompleted || courtroomStage !== 0 || liveTranscript.length > 0 || !(0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$app$2f$courtroom$2f$session$2d$restoration$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["shouldBeginInitialHearing"])({
            session: candidate,
            activeMarker: isCourtroomActive,
            transcriptLength: liveTranscript.length
        })) {
            return;
        }
        const sessionId = activeBackendSessionId;
        const startRequest = window.setTimeout(()=>beginInitialHearing(sessionId), 0);
        return ()=>window.clearTimeout(startRequest);
    }, [
        activeSession,
        activeBackendSessionId,
        courtroomStage,
        guestSession,
        isAuthInitialized,
        isCourtroomActive,
        isDossierLoading,
        isRealSession,
        isRestorationPending,
        isSessionCompleted,
        liveTranscript.length
    ]);
    // ── Stage 5: Final Judgment ───────────────────────────────────────────────
    const handleDeliverFinalJudgment = async ()=>{
        if (!isRealSession || !activeBackendSessionId || !(0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$client$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["getAuthToken"])() || isSessionCompleted) return;
        if (isCourtroomBusy) return;
        setIsAdvancingStage(true);
        setStageError(null);
        setActiveSpeaker('part-judge');
        try {
            // Allow 120 s for final judgment — Judge makes a single LLM call.
            const orchResult = await __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$courtroom$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["httpCourtroomService"].orchestrate(activeBackendSessionId, {}, {
                timeoutMs: 120_000
            });
            applyOrchestrationResult(orchResult, 5, currentSpeakerNames);
        } catch (err) {
            const msg = err instanceof Error ? err.message : 'Failed to deliver final judgment.';
            if (msg.includes('HTTP 409')) {
                setIsSessionCompleted(true);
            } else if ((0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$client$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["isTimeoutError"])(err)) {
                setStageError('The final judgment request timed out. Please try again.');
                __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$sonner$2f$dist$2f$index$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["toast"].error('Final judgment timed out. Please try again.');
            } else {
                setStageError(msg);
                __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$sonner$2f$dist$2f$index$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["toast"].error(msg);
            }
        } finally{
            setIsAdvancingStage(false);
        }
    };
    // ── Stage advancement ─────────────────────────────────────────────────────
    const handleAdvanceStage = async ()=>{
        if (isAdvancingStage || courtroomStage >= 5 || isCourtroomBusy) return;
        if (isRealSession) {
            const token = (0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$client$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["getAuthToken"])();
            if (!activeBackendSessionId || !token) {
                const msg = !token ? 'Your session token is missing or expired. Please sign in or restart your guest session.' : 'No active backend session found to advance.';
                setStageError(msg);
                __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$sonner$2f$dist$2f$index$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["toast"].error(msg);
                return;
            }
            setIsAdvancingStage(true);
            setStageError(null);
            try {
                const result = await __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$courtroom$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["httpCourtroomService"].advanceStage(activeBackendSessionId);
                setCourtroomStage(result.current_stage);
                const nextStageName = isRealSession ? (0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$app$2f$courtroom$2f$case$2d$data$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["getCourtroomStageMetadata"])(caseData, result.current_stage).stageName : __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$data$2f$courtroom$2d$script$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["COURTROOM_SCRIPT"][result.current_stage]?.stageName || (0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$app$2f$courtroom$2f$case$2d$data$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["getCourtroomStageMetadata"])(null, result.current_stage).stageName;
                __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$sonner$2f$dist$2f$index$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["toast"].success(`Advancing to Stage ${result.current_stage + 1}: ${nextStageName}`);
                if (result.current_stage === 5) {
                    setActiveSpeaker('part-judge');
                    const orchResult = await __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$courtroom$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["httpCourtroomService"].orchestrate(activeBackendSessionId, {}, {
                        timeoutMs: 120_000
                    });
                    applyOrchestrationResult(orchResult, 5, currentSpeakerNames);
                }
            } catch (err) {
                const rawMsg = err instanceof Error ? err.message : 'Failed to advance courtroom stage.';
                let friendlyMsg = rawMsg;
                if (rawMsg.includes('HTTP 409')) {
                    friendlyMsg = 'Cannot advance stage: this trial session is already completed or inactive.';
                } else if (rawMsg.includes('HTTP 403')) {
                    friendlyMsg = 'You are not authorized to advance this trial session.';
                } else if (rawMsg.includes('HTTP 404')) {
                    friendlyMsg = 'Trial session not found.';
                } else if ((0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$client$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["isTimeoutError"])(err)) {
                    friendlyMsg = 'The stage advance request timed out. Please try again.';
                }
                setStageError(friendlyMsg);
                __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$sonner$2f$dist$2f$index$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["toast"].error(friendlyMsg);
            } finally{
                setIsAdvancingStage(false);
            }
            return;
        }
        // Mock/demo flow
        advanceStage();
    };
    // ── Enter Courtroom ───────────────────────────────────────────────────────
    const handleEnterCourtroom = async ()=>{
        if (isRealSession && !fetchedDossier && !activeCaseFile) {
            __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$sonner$2f$dist$2f$index$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["toast"].error('Case dossier has not loaded yet. Please wait or retry.');
            return;
        }
        let currentSessionId = activeBackendSessionId;
        if (isRealSession && !currentSessionId && (0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$client$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["getAuthToken"])()) {
            try {
                const slug = activeSimulation?.id && !activeSimulation.id.startsWith('sim-') ? activeSimulation.id : FOUNDATION_SLUG;
                const created = await __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$courtroom$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["httpCourtroomService"].createSession(slug, selectedRole, selectedDifficulty);
                setActiveSession(created);
                currentSessionId = created.id;
            } catch (err) {
                const msg = err instanceof Error ? err.message : 'Unable to start backend trial session.';
                __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$sonner$2f$dist$2f$index$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["toast"].error(msg);
                return;
            }
        }
        startCourtroomSession();
        if (isRealSession && currentSessionId) {
            const turns = await syncSessionRecords(currentSessionId);
            if (courtroomStage === 0 && (!turns || turns.length === 0)) {
                await beginHearing(currentSessionId, currentSpeakerNames);
            }
        }
    };
    // ── Student turn submission ───────────────────────────────────────────────
    const submitStudentUtterance = async (submissionText)=>{
        if (!submissionText.trim() || isSubmittingTurn || isAwaitingAI || isFinishingProceeding) return;
        if (isRealSession && (isSessionCompleted || courtroomStage >= 5)) return;
        stopMicrophone(true);
        if (isRealSession) {
            const token = (0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$client$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["getAuthToken"])();
            if (!activeBackendSessionId || !token) {
                const msg = !token ? 'Your session token is missing or expired. Please sign in or restart your guest session.' : 'No active backend session found. Please return to the dashboard and launch the simulation again.';
                setTurnError(msg);
                __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$sonner$2f$dist$2f$index$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["toast"].error(msg);
                return;
            }
            // ── Phase 1: Persist the student turn ──────────────────────────────
            setIsSubmittingTurn(true);
            setTurnError(null);
            setLastSavedTurnId(null);
            setLastSavedTurnText(null);
            setActiveSpeaker('part-student');
            let savedTurnId = null;
            try {
                const savedTurn = await __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$courtroom$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["httpCourtroomService"].postTurn(activeBackendSessionId, submissionText);
                savedTurnId = savedTurn.id;
                setLastSavedTurnId(savedTurnId);
                setLastSavedTurnText(submissionText);
                addTranscriptEntry(savedTurn);
                setRecognizedPreview('');
                setInputText('');
            } catch (err) {
                const rawMsg = err instanceof Error ? err.message : 'Failed to submit argument.';
                let friendlyMsg = rawMsg;
                if (rawMsg.includes('HTTP 401')) {
                    friendlyMsg = 'Authentication expired or invalid. Please sign in or restart your guest session.';
                } else if (rawMsg.includes('HTTP 404')) {
                    friendlyMsg = 'Trial session not found or not owned by your current session.';
                } else if (rawMsg.includes('HTTP 409')) {
                    setIsSessionCompleted(true);
                    friendlyMsg = 'This trial session is already completed and can no longer accept new arguments.';
                } else if ((0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$client$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["isTimeoutError"])(err)) {
                    friendlyMsg = 'Your submission timed out. Please check your connection and try again.';
                }
                setTurnError(friendlyMsg);
                __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$sonner$2f$dist$2f$index$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["toast"].error(friendlyMsg);
                setIsSubmittingTurn(false);
                return;
            } finally{
                setIsSubmittingTurn(false);
            }
            // ── Phase 2: AI orchestration ───────────────────────────────────────
            const initialRespondingSpeaker = courtroomStage === 2 || courtroomStage === 3 ? 'part-witness' : courtroomStage === 5 ? 'part-judge' : 'part-opp-counsel';
            setActiveSpeaker(initialRespondingSpeaker);
            setIsAwaitingAI(true);
            try {
                // 120 s timeout: stage 0 chains two sequential LLM calls (OppCounsel + Judge).
                const orchResult = await __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$courtroom$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["httpCourtroomService"].orchestrate(activeBackendSessionId, {
                    user_prompt: submissionText
                }, {
                    timeoutMs: 120_000
                });
                applyOrchestrationResult(orchResult, undefined, currentSpeakerNames);
            } catch (orchErr) {
                const orchMsg = orchErr instanceof Error ? orchErr.message : 'AI courtroom participant failed to respond.';
                if (orchMsg.includes('HTTP 409')) {
                    setIsSessionCompleted(true);
                } else if ((0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$client$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["isTimeoutError"])(orchErr)) {
                    // The student turn was saved. Inform the user they can re-submit to
                    // trigger the AI response — the backend will recognise the existing
                    // learner turn and respond to it.
                    setTurnError('The AI response timed out. Your submission was saved. ' + 'Submit any follow-up argument to continue, or reload the page to resync the transcript.');
                    __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$sonner$2f$dist$2f$index$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["toast"].error('AI response timed out. Your submission was saved to the transcript.');
                } else {
                    setTurnError(`AI response failed: ${orchMsg} — Your submission was saved. ` + 'Submit a follow-up to continue the proceeding.');
                    __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$sonner$2f$dist$2f$index$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["toast"].error('AI response could not be generated. Your submission is preserved.');
                }
            } finally{
                setIsAwaitingAI(false);
            }
            return;
        }
        // ── Mock/demo flow ────────────────────────────────────────────────────
        setActiveSpeaker('part-student');
        addTranscriptEntry({
            id: `student-tr-${Date.now()}`,
            speakerId: 'part-student',
            speakerName: 'You (Advocate)',
            speakerRole: selectedRole === 'plaintiff_counsel' ? 'Claimant Counsel' : 'Defendant Counsel',
            text: submissionText,
            timestamp: new Date().toLocaleTimeString([], {
                hour: '2-digit',
                minute: '2-digit',
                second: '2-digit'
            }),
            isKeyMoment: true
        });
        setRecognizedPreview('');
        setInputText('');
        setTimeout(()=>{
            setActiveSpeaker('part-judge');
            addTranscriptEntry({
                id: `judge-ack-${Date.now()}`,
                speakerId: 'part-judge',
                speakerName: 'Presiding Judge',
                speakerRole: 'Commercial Court Judge',
                text: 'Submission noted for the record. Continue, Counsel.',
                timestamp: new Date().toLocaleTimeString([], {
                    hour: '2-digit',
                    minute: '2-digit',
                    second: '2-digit'
                }),
                isKeyMoment: false
            });
            setActiveSpeaker('part-student');
        }, 1200);
    };
    const triggerStudentSubmission = (transcript)=>{
        if (submissionInFlightRef.current) return;
        submissionInFlightRef.current = true;
        void submitStudentUtterance(transcript).finally(()=>{
            submissionInFlightRef.current = false;
        });
    };
    const handleStudentSubmit = (e)=>{
        e.preventDefault();
        if (microphoneState === 'requesting') return;
        const raw = inputText;
        if (!raw.trim()) return;
        triggerStudentSubmission(raw);
    };
    const handleFinishStudentSubmission = ()=>{
        if (isCourtroomBusy) return;
        if (mediaRecorderRef.current && microphoneState === 'listening') {
            stopMicrophone();
            return;
        }
        if (microphoneState === 'requesting' || microphoneState === 'processing') return;
        const completedSubmission = recognizedPreview;
        if (!completedSubmission.trim()) return;
        triggerStudentSubmission(completedSubmission);
    };
    const handleRetryAiResponse = async ()=>{
        if (!isRealSession || !activeBackendSessionId || isCourtroomBusy || isSessionCompleted) return;
        setTurnError(null);
        setIsAwaitingAI(true);
        try {
            // The student turn is already persisted. Re-run orchestration against the
            // existing transcript; never post the learner text a second time.
            const result = await __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$courtroom$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["httpCourtroomService"].orchestrate(activeBackendSessionId, {
                user_prompt: lastSavedTurnText || studentTurns[studentTurns.length - 1]?.text
            }, {
                timeoutMs: 120_000
            });
            applyOrchestrationResult(result, undefined, currentSpeakerNames);
            setLastSavedTurnId(null);
            setLastSavedTurnText(null);
        } catch (error) {
            const message = error instanceof Error ? error.message : 'The AI response could not be generated.';
            setTurnError(`AI response retry failed: ${message} Your saved argument is unchanged; you can retry again.`);
            __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$sonner$2f$dist$2f$index$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["toast"].error('The AI response could not be generated. Your saved argument is preserved.');
        } finally{
            setIsAwaitingAI(false);
        }
    };
    const handleFinishProceeding = async ()=>{
        if (isFinishingProceeding || isCourtroomBusy) return;
        if (isRealSession) {
            if (!activeBackendSessionId || !(0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$client$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["getAuthToken"])()) {
                __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$sonner$2f$dist$2f$index$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["toast"].error('Your active courtroom session could not be verified. Please return to the docket and reopen it.');
                return;
            }
            if (!isSessionCompleted && !isEvaluationEligible) {
                setEvaluationEligibilityBlocked(true);
                setEvaluationFailureMessage(evaluationEligibility.missing.join('; '));
                setEvaluationReportUnavailable(true);
                return;
            }
            if (!isSessionCompleted && !window.confirm(`End this proceeding at Stage ${courtroomStage + 1} of 6 and evaluate the Student Advocate’s recorded submissions? An early evaluation does not count toward level progress.`)) return;
            setEvaluationReportUnavailable(false);
            setEvaluationEligibilityBlocked(false);
            setIsFinishingProceeding(true);
            stopMicrophone(true);
            try {
                const report = await __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$courtroom$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["httpCourtroomService"].completeSession(activeBackendSessionId);
                setIsSessionCompleted(true);
                setIsEarlyEvaluationPending(false);
                __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$lib$2f$audio$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["speechService"].cancel();
                __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$sonner$2f$dist$2f$index$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["toast"].success(report.completedEarly ? 'Early evaluation saved. Opening your performance report...' : 'Evaluation saved. Opening your performance report...');
                router.push(`/performance?sessionId=${encodeURIComponent(activeBackendSessionId)}`);
            } catch (error) {
                const errorMessage = error instanceof Error ? error.message : String(error);
                const requestError = error instanceof __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$courtroom$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["CourtroomEvaluationRequestError"] ? error : null;
                const phase = requestError?.phase || 'unknown';
                const method = requestError?.method || 'unknown method';
                const endpoint = requestError?.endpoint || 'unknown endpoint';
                const status = requestError?.status == null ? 'no HTTP response' : `HTTP ${requestError.status}`;
                const body = requestError?.responseBody ? ` Response body: ${requestError.responseBody}` : '';
                console.error(`[Courtly evaluation] session ${activeBackendSessionId} ${phase} request ${method} ${endpoint} failed (${status}). ${errorMessage}${body}`);
                const eligibilityBlocked = error instanceof __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$courtroom$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["CourtroomEvaluationRequestError"] && error.phase === 'submit' && /HTTP 409:\s*The saved transcript is not yet eligible for evaluation/i.test(errorMessage);
                setEvaluationEligibilityBlocked(eligibilityBlocked);
                if (eligibilityBlocked) {
                    // Participation validation runs before the backend locks the session.
                    // Leave the hearing open so the student can meet the listed requirements.
                    setEvaluationFailureMessage(errorMessage.replace(/^HTTP 409:\s*/i, ''));
                    setIsSessionCompleted(false);
                    setIsEarlyEvaluationPending(false);
                    try {
                        setLiveTranscript(await __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$courtroom$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["httpCourtroomService"].getTranscript(activeBackendSessionId));
                    } catch  {
                    // Keep the current saved transcript visible if the refresh request fails.
                    }
                } else {
                    // Model/report failures preserve the transcript and leave the same
                    // finalization path retryable without replaying student submissions.
                    setEvaluationFailureMessage('Evaluation could not be completed or retrieved right now. Your recorded hearing is preserved and no score is shown unless a genuine report is saved. Retry Evaluation to check again.');
                    setIsSessionCompleted(true);
                    setIsEarlyEvaluationPending(true);
                }
                setEvaluationReportUnavailable(true);
            } finally{
                setIsFinishingProceeding(false);
            }
            return;
        }
        __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$lib$2f$audio$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["speechService"].cancel();
        __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$sonner$2f$dist$2f$index$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["toast"].success('Proceeding concluded. Reviewing performance evaluation...');
        router.push('/performance');
    };
    const formatTimer = (secs)=>{
        const mins = Math.floor(secs / 60);
        const remainder = secs % 60;
        return `${mins.toString().padStart(2, '0')}:${remainder.toString().padStart(2, '0')}`;
    };
    const getInitials = (name)=>name.split(' ').filter(Boolean).slice(0, 2).map((n)=>n[0].toUpperCase()).join('');
    // ── Loading state ─────────────────────────────────────────────────────────
    if (isRealSession && (isRestorationPending || isDossierLoading)) {
        return /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
            className: "flex flex-col h-[calc(100vh-4rem)] items-center justify-center bg-background text-foreground gap-4",
            children: [
                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$loader$2d$circle$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__Loader2$3e$__["Loader2"], {
                    className: "w-8 h-8 animate-spin text-primary"
                }, void 0, false, {
                    fileName: "[project]/src/app/courtroom/page.tsx",
                    lineNumber: 1278,
                    columnNumber: 9
                }, this),
                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                    className: "text-sm font-medium text-foreground",
                    children: isRestorationPending ? 'Restoring your courtroom session…' : 'Retrieving case dossier…'
                }, void 0, false, {
                    fileName: "[project]/src/app/courtroom/page.tsx",
                    lineNumber: 1279,
                    columnNumber: 9
                }, this),
                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                    className: "text-xs text-muted-foreground",
                    children: "Loading Nova Systems v. Solis Logistics"
                }, void 0, false, {
                    fileName: "[project]/src/app/courtroom/page.tsx",
                    lineNumber: 1282,
                    columnNumber: 9
                }, this)
            ]
        }, void 0, true, {
            fileName: "[project]/src/app/courtroom/page.tsx",
            lineNumber: 1277,
            columnNumber: 7
        }, this);
    }
    // ── Error state ───────────────────────────────────────────────────────────
    if (isRealSession && dossierError && !fetchedDossier && !activeCaseFile) {
        return /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
            className: "flex flex-col h-[calc(100vh-4rem)] items-center justify-center bg-background text-foreground gap-6 max-w-md mx-auto text-center px-4",
            children: [
                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                    className: "w-14 h-14 rounded-2xl bg-destructive/10 flex items-center justify-center",
                    children: /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$triangle$2d$alert$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__AlertTriangle$3e$__["AlertTriangle"], {
                        className: "w-7 h-7 text-destructive"
                    }, void 0, false, {
                        fileName: "[project]/src/app/courtroom/page.tsx",
                        lineNumber: 1292,
                        columnNumber: 11
                    }, this)
                }, void 0, false, {
                    fileName: "[project]/src/app/courtroom/page.tsx",
                    lineNumber: 1291,
                    columnNumber: 9
                }, this),
                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                    className: "space-y-2",
                    children: [
                        /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("h2", {
                            className: "font-serif text-xl font-bold text-foreground",
                            children: "Case Dossier Unavailable"
                        }, void 0, false, {
                            fileName: "[project]/src/app/courtroom/page.tsx",
                            lineNumber: 1295,
                            columnNumber: 11
                        }, this),
                        /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                            className: "text-sm text-muted-foreground leading-relaxed",
                            children: "Unable to retrieve the Nova Systems v. Solis Logistics case file from the server."
                        }, void 0, false, {
                            fileName: "[project]/src/app/courtroom/page.tsx",
                            lineNumber: 1296,
                            columnNumber: 11
                        }, this),
                        /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                            className: "text-xs text-muted-foreground font-mono bg-muted/60 rounded px-3 py-2 mt-2",
                            children: dossierError
                        }, void 0, false, {
                            fileName: "[project]/src/app/courtroom/page.tsx",
                            lineNumber: 1299,
                            columnNumber: 11
                        }, this)
                    ]
                }, void 0, true, {
                    fileName: "[project]/src/app/courtroom/page.tsx",
                    lineNumber: 1294,
                    columnNumber: 9
                }, this),
                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                    className: "flex gap-3",
                    children: [
                        /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$button$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Button"], {
                            variant: "outline",
                            size: "sm",
                            onClick: fetchDossier,
                            className: "gap-2 text-xs",
                            children: [
                                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$refresh$2d$cw$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__RefreshCw$3e$__["RefreshCw"], {
                                    className: "w-3.5 h-3.5"
                                }, void 0, false, {
                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                    lineNumber: 1305,
                                    columnNumber: 13
                                }, this),
                                "Retry"
                            ]
                        }, void 0, true, {
                            fileName: "[project]/src/app/courtroom/page.tsx",
                            lineNumber: 1304,
                            columnNumber: 11
                        }, this),
                        /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$button$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Button"], {
                            variant: "ghost",
                            size: "sm",
                            onClick: ()=>router.push('/dashboard'),
                            className: "text-xs",
                            children: "Return to Dashboard"
                        }, void 0, false, {
                            fileName: "[project]/src/app/courtroom/page.tsx",
                            lineNumber: 1308,
                            columnNumber: 11
                        }, this)
                    ]
                }, void 0, true, {
                    fileName: "[project]/src/app/courtroom/page.tsx",
                    lineNumber: 1303,
                    columnNumber: 9
                }, this),
                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                    className: "text-[11px] text-muted-foreground",
                    children: [
                        "Ensure the backend server is running at",
                        ' ',
                        /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("span", {
                            className: "font-mono",
                            children: (0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$client$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["getApiBaseUrl"])()
                        }, void 0, false, {
                            fileName: "[project]/src/app/courtroom/page.tsx",
                            lineNumber: 1314,
                            columnNumber: 11
                        }, this)
                    ]
                }, void 0, true, {
                    fileName: "[project]/src/app/courtroom/page.tsx",
                    lineNumber: 1312,
                    columnNumber: 9
                }, this)
            ]
        }, void 0, true, {
            fileName: "[project]/src/app/courtroom/page.tsx",
            lineNumber: 1290,
            columnNumber: 7
        }, this);
    }
    return /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
        className: "flex flex-col h-[calc(100vh-4rem)] bg-background text-foreground overflow-hidden",
        children: [
            restorationError && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                role: "alert",
                className: "mx-auto mt-3 w-full max-w-6xl rounded border border-destructive/40 bg-destructive/10 px-4 py-2 text-sm text-destructive",
                children: [
                    "The saved hearing could not be restored: ",
                    restorationError
                ]
            }, void 0, true, {
                fileName: "[project]/src/app/courtroom/page.tsx",
                lineNumber: 1323,
                columnNumber: 9
            }, this),
            !isRealSession && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                role: "status",
                "data-testid": "courtroom-demo-mode-banner",
                className: "mx-auto mt-2 w-full max-w-6xl rounded border border-amber-300 bg-amber-50 px-4 py-2 text-xs text-amber-900",
                children: "Demo mode is active. Courtroom responses are scripted; Ollama inference and real evaluation are not being used."
            }, void 0, false, {
                fileName: "[project]/src/app/courtroom/page.tsx",
                lineNumber: 1328,
                columnNumber: 9
            }, this),
            !isCourtroomActive ? /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                className: "flex-1 overflow-y-auto p-4 sm:p-6 lg:p-8 max-w-6xl mx-auto w-full space-y-8",
                children: [
                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                        className: "space-y-2 border-b border-border pb-6",
                        children: [
                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                className: "flex items-center gap-2",
                                children: [
                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$badge$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Badge"], {
                                        variant: "outline",
                                        className: "font-mono text-xs",
                                        children: caseData?.caseNumber || 'Level 1 · Foundation'
                                    }, void 0, false, {
                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                        lineNumber: 1343,
                                        columnNumber: 15
                                    }, this),
                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$badge$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Badge"], {
                                        variant: "secondary",
                                        className: "text-xs",
                                        children: caseData?.proceedingType || 'Commercial Bench Trial'
                                    }, void 0, false, {
                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                        lineNumber: 1346,
                                        columnNumber: 15
                                    }, this),
                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("span", {
                                        className: "text-xs text-muted-foreground",
                                        children: [
                                            "• ",
                                            caseData?.jurisdiction || 'Demo Jurisdiction'
                                        ]
                                    }, void 0, true, {
                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                        lineNumber: 1349,
                                        columnNumber: 15
                                    }, this)
                                ]
                            }, void 0, true, {
                                fileName: "[project]/src/app/courtroom/page.tsx",
                                lineNumber: 1342,
                                columnNumber: 13
                            }, this),
                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("h1", {
                                className: "font-serif text-3xl sm:text-4xl font-bold text-foreground",
                                children: caseData?.title || 'Nova Systems v. Solis Logistics'
                            }, void 0, false, {
                                fileName: "[project]/src/app/courtroom/page.tsx",
                                lineNumber: 1351,
                                columnNumber: 13
                            }, this),
                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                className: "text-xs sm:text-sm text-muted-foreground leading-relaxed max-w-3xl",
                                children: caseData?.summary || 'A commercial dispute arising from a delayed and damaged shipment of optical sensors. Nova Systems Ltd (Claimant) seeks damages from Solis Logistics Corp (Defendant) for breach of the Master Freight Agreement.'
                            }, void 0, false, {
                                fileName: "[project]/src/app/courtroom/page.tsx",
                                lineNumber: 1354,
                                columnNumber: 13
                            }, this)
                        ]
                    }, void 0, true, {
                        fileName: "[project]/src/app/courtroom/page.tsx",
                        lineNumber: 1341,
                        columnNumber: 11
                    }, this),
                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                        className: "grid grid-cols-1 lg:grid-cols-3 gap-8",
                        children: [
                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                className: "space-y-6",
                                children: [
                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                        className: "space-y-2.5",
                                        children: [
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("span", {
                                                className: "text-xs font-semibold text-foreground uppercase tracking-wider",
                                                children: "Select Your Advocacy Role"
                                            }, void 0, false, {
                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                lineNumber: 1366,
                                                columnNumber: 17
                                            }, this),
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                className: "space-y-2",
                                                children: [
                                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("button", {
                                                        type: "button",
                                                        onClick: ()=>setSelectedRole('plaintiff_counsel'),
                                                        className: `w-full p-3.5 rounded-xl border text-left transition-all ${selectedRole === 'plaintiff_counsel' ? 'border-primary bg-primary/5 ring-1 ring-primary' : 'border-border hover:bg-muted/40'}`,
                                                        children: [
                                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                                className: "flex items-center justify-between",
                                                                children: [
                                                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                                        className: "font-semibold text-xs text-foreground",
                                                                        children: "Claimant / Plaintiff Counsel"
                                                                    }, void 0, false, {
                                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                                        lineNumber: 1378,
                                                                        columnNumber: 23
                                                                    }, this),
                                                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$badge$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Badge"], {
                                                                        variant: "default",
                                                                        className: "text-[9px]",
                                                                        children: "Recommended"
                                                                    }, void 0, false, {
                                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                                        lineNumber: 1379,
                                                                        columnNumber: 23
                                                                    }, this)
                                                                ]
                                                            }, void 0, true, {
                                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                                lineNumber: 1377,
                                                                columnNumber: 21
                                                            }, this),
                                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                                                className: "text-[11px] text-muted-foreground mt-1",
                                                                children: claimantParty ? `Represent ${claimantParty.name}. ${claimantParty.description}` : 'Represent Nova Systems Ltd. Prove material breach of the freight agreement and claim damages.'
                                                            }, void 0, false, {
                                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                                lineNumber: 1381,
                                                                columnNumber: 21
                                                            }, this)
                                                        ]
                                                    }, void 0, true, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 1368,
                                                        columnNumber: 19
                                                    }, this),
                                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("button", {
                                                        type: "button",
                                                        onClick: ()=>setSelectedRole('defendant_counsel'),
                                                        className: `w-full p-3.5 rounded-xl border text-left transition-all ${selectedRole === 'defendant_counsel' ? 'border-primary bg-primary/5 ring-1 ring-primary' : 'border-border hover:bg-muted/40'}`,
                                                        children: [
                                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                                className: "flex items-center justify-between",
                                                                children: [
                                                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                                        className: "font-semibold text-xs text-foreground",
                                                                        children: "Defendant Counsel"
                                                                    }, void 0, false, {
                                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                                        lineNumber: 1398,
                                                                        columnNumber: 23
                                                                    }, this),
                                                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$badge$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Badge"], {
                                                                        variant: "outline",
                                                                        className: "text-[9px]",
                                                                        children: "Alternative"
                                                                    }, void 0, false, {
                                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                                        lineNumber: 1399,
                                                                        columnNumber: 23
                                                                    }, this)
                                                                ]
                                                            }, void 0, true, {
                                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                                lineNumber: 1397,
                                                                columnNumber: 21
                                                            }, this),
                                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                                                className: "text-[11px] text-muted-foreground mt-1",
                                                                children: defendantParty ? `Represent ${defendantParty.name}. ${defendantParty.description}` : 'Represent Solis Logistics Corp. Argue force majeure and absence of timely notice.'
                                                            }, void 0, false, {
                                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                                lineNumber: 1401,
                                                                columnNumber: 21
                                                            }, this)
                                                        ]
                                                    }, void 0, true, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 1388,
                                                        columnNumber: 19
                                                    }, this)
                                                ]
                                            }, void 0, true, {
                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                lineNumber: 1367,
                                                columnNumber: 17
                                            }, this)
                                        ]
                                    }, void 0, true, {
                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                        lineNumber: 1365,
                                        columnNumber: 15
                                    }, this),
                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                        className: "space-y-2.5",
                                        children: [
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("span", {
                                                className: "text-xs font-semibold text-foreground uppercase tracking-wider",
                                                children: "Judicial Rigor & Difficulty"
                                            }, void 0, false, {
                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                lineNumber: 1411,
                                                columnNumber: 17
                                            }, this),
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                className: "grid grid-cols-3 gap-2",
                                                children: [
                                                    'beginner',
                                                    'intermediate',
                                                    'advanced',
                                                    'expert',
                                                    'expert_plus'
                                                ].map((lvl)=>/*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("button", {
                                                        type: "button",
                                                        onClick: ()=>setSelectedDifficulty(lvl),
                                                        className: `py-2 px-3 rounded-lg border text-center text-xs font-medium capitalize transition-all ${selectedDifficulty === lvl ? 'border-primary bg-primary/10 text-primary font-semibold' : 'border-border text-muted-foreground hover:bg-muted/50'}`,
                                                        children: lvl === 'expert_plus' ? 'Expert+' : lvl
                                                    }, lvl, false, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 1414,
                                                        columnNumber: 21
                                                    }, this))
                                            }, void 0, false, {
                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                lineNumber: 1412,
                                                columnNumber: 17
                                            }, this)
                                        ]
                                    }, void 0, true, {
                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                        lineNumber: 1410,
                                        columnNumber: 15
                                    }, this),
                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                        className: "p-4 rounded-xl border border-border bg-muted/20 space-y-3",
                                        children: [
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                className: "flex items-center justify-between",
                                                children: [
                                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                        className: "flex items-center gap-2 text-xs font-semibold text-foreground",
                                                        children: [
                                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$mic$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__Mic$3e$__["Mic"], {
                                                                className: "w-4 h-4 text-primary"
                                                            }, void 0, false, {
                                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                                lineNumber: 1433,
                                                                columnNumber: 21
                                                            }, this),
                                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("span", {
                                                                children: "Voice Mode"
                                                            }, void 0, false, {
                                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                                lineNumber: 1434,
                                                                columnNumber: 21
                                                            }, this)
                                                        ]
                                                    }, void 0, true, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 1432,
                                                        columnNumber: 19
                                                    }, this),
                                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("input", {
                                                        type: "checkbox",
                                                        checked: isVoiceMode,
                                                        onChange: (e)=>setVoiceMode(e.target.checked),
                                                        className: "h-4 w-4 rounded accent-primary"
                                                    }, void 0, false, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 1436,
                                                        columnNumber: 19
                                                    }, this)
                                                ]
                                            }, void 0, true, {
                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                lineNumber: 1431,
                                                columnNumber: 17
                                            }, this),
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                                className: "text-[11px] text-muted-foreground",
                                                children: "When enabled, AI Judge and Opposing Counsel responses are spoken aloud via browser speech synthesis."
                                            }, void 0, false, {
                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                lineNumber: 1443,
                                                columnNumber: 17
                                            }, this),
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                className: "pt-2 border-t border-border flex items-center justify-between text-xs",
                                                children: [
                                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("span", {
                                                        className: "text-muted-foreground",
                                                        children: "Speech Audio Out"
                                                    }, void 0, false, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 1447,
                                                        columnNumber: 19
                                                    }, this),
                                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$button$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Button"], {
                                                        variant: "ghost",
                                                        size: "sm",
                                                        onClick: ()=>setSpeechSynthesisEnabled(!speechSynthesisEnabled),
                                                        className: "h-7 px-2 text-xs gap-1",
                                                        children: [
                                                            speechSynthesisEnabled ? /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$volume$2d$2$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__Volume2$3e$__["Volume2"], {
                                                                className: "w-3.5 h-3.5 text-primary"
                                                            }, void 0, false, {
                                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                                lineNumber: 1455,
                                                                columnNumber: 25
                                                            }, this) : /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$volume$2d$x$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__VolumeX$3e$__["VolumeX"], {
                                                                className: "w-3.5 h-3.5"
                                                            }, void 0, false, {
                                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                                lineNumber: 1456,
                                                                columnNumber: 25
                                                            }, this),
                                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("span", {
                                                                children: speechSynthesisEnabled ? 'Enabled' : 'Muted'
                                                            }, void 0, false, {
                                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                                lineNumber: 1457,
                                                                columnNumber: 21
                                                            }, this)
                                                        ]
                                                    }, void 0, true, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 1448,
                                                        columnNumber: 19
                                                    }, this)
                                                ]
                                            }, void 0, true, {
                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                lineNumber: 1446,
                                                columnNumber: 17
                                            }, this)
                                        ]
                                    }, void 0, true, {
                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                        lineNumber: 1430,
                                        columnNumber: 15
                                    }, this),
                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$button$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Button"], {
                                        size: "lg",
                                        onClick: handleEnterCourtroom,
                                        disabled: isRealSession && isDossierLoading,
                                        className: "w-full h-12 text-sm font-semibold gap-2 bg-gradient-to-r from-primary to-primary/90 shadow-md",
                                        children: isRealSession && isDossierLoading ? /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Fragment"], {
                                            children: [
                                                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$loader$2d$circle$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__Loader2$3e$__["Loader2"], {
                                                    className: "w-4 h-4 animate-spin"
                                                }, void 0, false, {
                                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                                    lineNumber: 1469,
                                                    columnNumber: 21
                                                }, this),
                                                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("span", {
                                                    children: "Loading Dossier…"
                                                }, void 0, false, {
                                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                                    lineNumber: 1469,
                                                    columnNumber: 65
                                                }, this)
                                            ]
                                        }, void 0, true, {
                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                            lineNumber: 1469,
                                            columnNumber: 19
                                        }, this) : /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Fragment"], {
                                            children: [
                                                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$gavel$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__Gavel$3e$__["Gavel"], {
                                                    className: "w-4 h-4"
                                                }, void 0, false, {
                                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                                    lineNumber: 1471,
                                                    columnNumber: 21
                                                }, this),
                                                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("span", {
                                                    children: "Enter Courtroom & Begin Hearing"
                                                }, void 0, false, {
                                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                                    lineNumber: 1471,
                                                    columnNumber: 50
                                                }, this),
                                                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$arrow$2d$right$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__ArrowRight$3e$__["ArrowRight"], {
                                                    className: "w-4 h-4"
                                                }, void 0, false, {
                                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                                    lineNumber: 1471,
                                                    columnNumber: 94
                                                }, this)
                                            ]
                                        }, void 0, true, {
                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                            lineNumber: 1471,
                                            columnNumber: 19
                                        }, this)
                                    }, void 0, false, {
                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                        lineNumber: 1462,
                                        columnNumber: 15
                                    }, this)
                                ]
                            }, void 0, true, {
                                fileName: "[project]/src/app/courtroom/page.tsx",
                                lineNumber: 1363,
                                columnNumber: 13
                            }, this),
                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                className: "lg:col-span-2 space-y-6",
                                children: [
                                    caseData?.parties && caseData.parties.length > 0 && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                        className: "p-5 rounded-xl border border-border bg-card space-y-3",
                                        children: [
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("span", {
                                                className: "font-semibold text-xs text-foreground uppercase tracking-wider",
                                                children: "Parties to the Proceedings"
                                            }, void 0, false, {
                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                lineNumber: 1481,
                                                columnNumber: 19
                                            }, this),
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                className: "grid grid-cols-1 sm:grid-cols-2 gap-3",
                                                children: caseData.parties.map((party)=>/*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                        className: "p-3 rounded-lg bg-muted/40 border border-border/60 space-y-1",
                                                        children: [
                                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                                className: "flex items-center gap-2",
                                                                children: [
                                                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$badge$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Badge"], {
                                                                        variant: "outline",
                                                                        className: "text-[9px]",
                                                                        children: party.role
                                                                    }, void 0, false, {
                                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                                        lineNumber: 1486,
                                                                        columnNumber: 27
                                                                    }, this),
                                                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("span", {
                                                                        className: "font-semibold text-xs text-foreground",
                                                                        children: party.name
                                                                    }, void 0, false, {
                                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                                        lineNumber: 1487,
                                                                        columnNumber: 27
                                                                    }, this)
                                                                ]
                                                            }, void 0, true, {
                                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                                lineNumber: 1485,
                                                                columnNumber: 25
                                                            }, this),
                                                            party.description && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                                                className: "text-[11px] text-muted-foreground",
                                                                children: party.description
                                                            }, void 0, false, {
                                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                                lineNumber: 1490,
                                                                columnNumber: 27
                                                            }, this),
                                                            party.counsel && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                                                className: "text-[11px] text-muted-foreground",
                                                                children: [
                                                                    "Counsel: ",
                                                                    party.counsel
                                                                ]
                                                            }, void 0, true, {
                                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                                lineNumber: 1493,
                                                                columnNumber: 27
                                                            }, this)
                                                        ]
                                                    }, party.id, true, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 1484,
                                                        columnNumber: 23
                                                    }, this))
                                            }, void 0, false, {
                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                lineNumber: 1482,
                                                columnNumber: 19
                                            }, this)
                                        ]
                                    }, void 0, true, {
                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                        lineNumber: 1480,
                                        columnNumber: 17
                                    }, this),
                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                        className: "p-5 rounded-xl border border-border bg-card space-y-3",
                                        children: [
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                className: "flex items-center justify-between",
                                                children: [
                                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("span", {
                                                        className: "font-semibold text-xs text-foreground uppercase tracking-wider",
                                                        children: "Agreed Facts & Chronology"
                                                    }, void 0, false, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 1503,
                                                        columnNumber: 19
                                                    }, this),
                                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$button$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Button"], {
                                                        variant: "ghost",
                                                        size: "sm",
                                                        onClick: openCaseFileModal,
                                                        className: "h-7 text-xs text-primary",
                                                        children: "View Full Docket"
                                                    }, void 0, false, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 1504,
                                                        columnNumber: 19
                                                    }, this)
                                                ]
                                            }, void 0, true, {
                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                lineNumber: 1502,
                                                columnNumber: 17
                                            }, this),
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                className: "space-y-2 text-xs text-muted-foreground",
                                                children: caseData?.facts && caseData.facts.length > 0 ? caseData.facts.map((fact)=>/*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                        className: "p-2.5 rounded-lg bg-muted/40 border border-border/60",
                                                        children: [
                                                            fact.isAgreed && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("span", {
                                                                className: "text-[9px] font-semibold text-emerald-600 uppercase tracking-wider mr-2",
                                                                children: "Agreed ·"
                                                            }, void 0, false, {
                                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                                lineNumber: 1513,
                                                                columnNumber: 27
                                                            }, this),
                                                            fact.description
                                                        ]
                                                    }, fact.id, true, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 1511,
                                                        columnNumber: 23
                                                    }, this)) : /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                                    className: "text-muted-foreground italic",
                                                    children: "No agreed facts available from the backend dossier."
                                                }, void 0, false, {
                                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                                    lineNumber: 1519,
                                                    columnNumber: 21
                                                }, this)
                                            }, void 0, false, {
                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                lineNumber: 1508,
                                                columnNumber: 17
                                            }, this)
                                        ]
                                    }, void 0, true, {
                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                        lineNumber: 1501,
                                        columnNumber: 15
                                    }, this),
                                    caseData?.legalIssues && caseData.legalIssues.length > 0 && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                        className: "p-5 rounded-xl border border-border bg-card space-y-3",
                                        children: [
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("span", {
                                                className: "font-semibold text-xs text-foreground uppercase tracking-wider",
                                                children: "Key Legal Issues in Dispute"
                                            }, void 0, false, {
                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                lineNumber: 1526,
                                                columnNumber: 19
                                            }, this),
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("ul", {
                                                className: "space-y-2",
                                                children: caseData.legalIssues.map((issue, idx)=>/*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("li", {
                                                        className: "flex items-start gap-2 text-xs text-muted-foreground",
                                                        children: [
                                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("span", {
                                                                className: "mt-0.5 w-4 h-4 rounded-full bg-primary/10 text-primary flex items-center justify-center font-bold text-[9px] shrink-0",
                                                                children: idx + 1
                                                            }, void 0, false, {
                                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                                lineNumber: 1530,
                                                                columnNumber: 25
                                                            }, this),
                                                            issue
                                                        ]
                                                    }, idx, true, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 1529,
                                                        columnNumber: 23
                                                    }, this))
                                            }, void 0, false, {
                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                lineNumber: 1527,
                                                columnNumber: 19
                                            }, this)
                                        ]
                                    }, void 0, true, {
                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                        lineNumber: 1525,
                                        columnNumber: 17
                                    }, this),
                                    caseData?.witnesses && caseData.witnesses.length > 0 && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                        className: "p-5 rounded-xl border border-border bg-card space-y-3",
                                        children: [
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("span", {
                                                className: "font-semibold text-xs text-foreground uppercase tracking-wider",
                                                children: "Witnesses Scheduled to Give Evidence"
                                            }, void 0, false, {
                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                lineNumber: 1542,
                                                columnNumber: 19
                                            }, this),
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                className: "grid grid-cols-1 sm:grid-cols-2 gap-3",
                                                children: caseData.witnesses.map((w)=>/*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                        className: "p-3 rounded-lg bg-muted/40 border border-border/60 space-y-1",
                                                        children: [
                                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                                className: "font-semibold text-xs text-foreground",
                                                                children: w.name
                                                            }, void 0, false, {
                                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                                lineNumber: 1546,
                                                                columnNumber: 25
                                                            }, this),
                                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                                className: "text-[10px] text-primary font-medium",
                                                                children: w.role
                                                            }, void 0, false, {
                                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                                lineNumber: 1547,
                                                                columnNumber: 25
                                                            }, this),
                                                            w.background && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                                                className: "text-[11px] text-muted-foreground",
                                                                children: w.background
                                                            }, void 0, false, {
                                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                                lineNumber: 1548,
                                                                columnNumber: 42
                                                            }, this),
                                                            w.statementSummary && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                                                className: "text-[11px] text-muted-foreground italic",
                                                                children: [
                                                                    "“",
                                                                    w.statementSummary,
                                                                    "”"
                                                                ]
                                                            }, void 0, true, {
                                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                                lineNumber: 1550,
                                                                columnNumber: 27
                                                            }, this)
                                                        ]
                                                    }, w.id, true, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 1545,
                                                        columnNumber: 23
                                                    }, this))
                                            }, void 0, false, {
                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                lineNumber: 1543,
                                                columnNumber: 19
                                            }, this)
                                        ]
                                    }, void 0, true, {
                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                        lineNumber: 1541,
                                        columnNumber: 17
                                    }, this),
                                    caseData?.evidence && caseData.evidence.length > 0 && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                        className: "space-y-3",
                                        children: [
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("span", {
                                                className: "font-semibold text-xs text-foreground uppercase tracking-wider",
                                                children: "Exhibits in Case Bundle"
                                            }, void 0, false, {
                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                lineNumber: 1560,
                                                columnNumber: 19
                                            }, this),
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                className: "grid grid-cols-1 sm:grid-cols-2 gap-3",
                                                children: caseData.evidence.map((item)=>{
                                                    const isAdmitted = admittedEvidenceIds.includes(item.id);
                                                    return /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                        onClick: ()=>openEvidenceViewer(item),
                                                        className: "p-3.5 rounded-xl border border-border bg-card hover:border-primary/50 hover:shadow-xs transition-all cursor-pointer space-y-1.5",
                                                        children: [
                                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                                className: "flex items-center justify-between",
                                                                children: [
                                                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$badge$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Badge"], {
                                                                        variant: "outline",
                                                                        className: "font-mono text-[10px]",
                                                                        children: item.exhibitNumber || item.referenceNumber || item.id
                                                                    }, void 0, false, {
                                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                                        lineNumber: 1571,
                                                                        columnNumber: 29
                                                                    }, this),
                                                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                                        className: "flex items-center gap-1.5",
                                                                        children: [
                                                                            isAdmitted && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$badge$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Badge"], {
                                                                                variant: "default",
                                                                                className: "text-[9px]",
                                                                                children: "Presented"
                                                                            }, void 0, false, {
                                                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                                                lineNumber: 1575,
                                                                                columnNumber: 46
                                                                            }, this),
                                                                            item.date && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("span", {
                                                                                className: "text-[10px] text-muted-foreground",
                                                                                children: item.date
                                                                            }, void 0, false, {
                                                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                                                lineNumber: 1576,
                                                                                columnNumber: 45
                                                                            }, this)
                                                                        ]
                                                                    }, void 0, true, {
                                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                                        lineNumber: 1574,
                                                                        columnNumber: 29
                                                                    }, this)
                                                                ]
                                                            }, void 0, true, {
                                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                                lineNumber: 1570,
                                                                columnNumber: 27
                                                            }, this),
                                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                                className: "font-semibold text-xs text-foreground line-clamp-1",
                                                                children: item.title
                                                            }, void 0, false, {
                                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                                lineNumber: 1579,
                                                                columnNumber: 27
                                                            }, this),
                                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                                                className: "text-[11px] text-muted-foreground line-clamp-2",
                                                                children: item.description
                                                            }, void 0, false, {
                                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                                lineNumber: 1580,
                                                                columnNumber: 27
                                                            }, this)
                                                        ]
                                                    }, item.id, true, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 1565,
                                                        columnNumber: 25
                                                    }, this);
                                                })
                                            }, void 0, false, {
                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                lineNumber: 1561,
                                                columnNumber: 19
                                            }, this)
                                        ]
                                    }, void 0, true, {
                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                        lineNumber: 1559,
                                        columnNumber: 17
                                    }, this)
                                ]
                            }, void 0, true, {
                                fileName: "[project]/src/app/courtroom/page.tsx",
                                lineNumber: 1477,
                                columnNumber: 13
                            }, this)
                        ]
                    }, void 0, true, {
                        fileName: "[project]/src/app/courtroom/page.tsx",
                        lineNumber: 1360,
                        columnNumber: 11
                    }, this)
                ]
            }, void 0, true, {
                fileName: "[project]/src/app/courtroom/page.tsx",
                lineNumber: 1339,
                columnNumber: 9
            }, this) : /* ── VIEW B: LIVE COURTROOM ──────────────────────────────────────── */ /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                className: "flex-1 flex min-h-0 flex-col lg:flex-row overflow-hidden",
                children: [
                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                        className: "flex-1 flex flex-col overflow-hidden border-r border-border bg-background",
                        children: [
                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                className: "p-3 sm:px-6 border-b border-border bg-card/60 backdrop-blur-md flex items-center justify-between gap-4",
                                children: [
                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                        className: "flex items-center gap-3",
                                        children: [
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                className: "w-8 h-8 rounded-lg bg-primary/10 text-primary flex items-center justify-center font-serif font-bold text-sm",
                                                children: courtroomStage + 1
                                            }, void 0, false, {
                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                lineNumber: 1601,
                                                columnNumber: 17
                                            }, this),
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                className: "space-y-0.5",
                                                children: [
                                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                        className: "flex items-center gap-2",
                                                        children: [
                                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("span", {
                                                                className: "font-bold text-xs text-foreground",
                                                                children: currentStageName
                                                            }, void 0, false, {
                                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                                lineNumber: 1606,
                                                                columnNumber: 21
                                                            }, this),
                                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$badge$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Badge"], {
                                                                variant: "outline",
                                                                className: "text-[9px] font-mono",
                                                                children: [
                                                                    "Stage ",
                                                                    courtroomStage + 1,
                                                                    "/6"
                                                                ]
                                                            }, void 0, true, {
                                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                                lineNumber: 1607,
                                                                columnNumber: 21
                                                            }, this)
                                                        ]
                                                    }, void 0, true, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 1605,
                                                        columnNumber: 19
                                                    }, this),
                                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                                        className: "text-[10px] text-muted-foreground hidden sm:block",
                                                        children: currentStageDesc
                                                    }, void 0, false, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 1609,
                                                        columnNumber: 19
                                                    }, this)
                                                ]
                                            }, void 0, true, {
                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                lineNumber: 1604,
                                                columnNumber: 17
                                            }, this)
                                        ]
                                    }, void 0, true, {
                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                        lineNumber: 1600,
                                        columnNumber: 15
                                    }, this),
                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                        className: "flex items-center gap-2",
                                        children: [
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                className: "flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-muted font-mono text-xs font-semibold text-foreground",
                                                children: [
                                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$clock$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__Clock$3e$__["Clock"], {
                                                        className: "w-3.5 h-3.5 text-primary"
                                                    }, void 0, false, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 1615,
                                                        columnNumber: 19
                                                    }, this),
                                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("span", {
                                                        children: formatTimer(sessionTimerSeconds)
                                                    }, void 0, false, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 1616,
                                                        columnNumber: 19
                                                    }, this)
                                                ]
                                            }, void 0, true, {
                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                lineNumber: 1614,
                                                columnNumber: 17
                                            }, this),
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$button$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Button"], {
                                                variant: "ghost",
                                                size: "icon",
                                                onClick: ()=>isCourtroomPaused ? resumeCourtroomSession() : pauseCourtroomSession(),
                                                className: "h-8 w-8 text-muted-foreground",
                                                children: isCourtroomPaused ? /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$play$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__Play$3e$__["Play"], {
                                                    className: "w-4 h-4 text-emerald-500 fill-current"
                                                }, void 0, false, {
                                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                                    lineNumber: 1626,
                                                    columnNumber: 23
                                                }, this) : /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$pause$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__Pause$3e$__["Pause"], {
                                                    className: "w-4 h-4"
                                                }, void 0, false, {
                                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                                    lineNumber: 1627,
                                                    columnNumber: 23
                                                }, this)
                                            }, void 0, false, {
                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                lineNumber: 1619,
                                                columnNumber: 17
                                            }, this),
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$button$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Button"], {
                                                variant: "ghost",
                                                size: "icon",
                                                onClick: ()=>{
                                                    setSpeechSynthesisEnabled(!speechSynthesisEnabled);
                                                    if (speechSynthesisEnabled) __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$lib$2f$audio$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["speechService"].cancel();
                                                },
                                                className: "h-8 w-8 text-muted-foreground",
                                                title: speechSynthesisEnabled ? 'Mute speech' : 'Enable speech',
                                                children: speechSynthesisEnabled ? /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$volume$2d$2$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__Volume2$3e$__["Volume2"], {
                                                    className: "w-4 h-4 text-primary"
                                                }, void 0, false, {
                                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                                    lineNumber: 1641,
                                                    columnNumber: 23
                                                }, this) : /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$volume$2d$x$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__VolumeX$3e$__["VolumeX"], {
                                                    className: "w-4 h-4 text-destructive"
                                                }, void 0, false, {
                                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                                    lineNumber: 1642,
                                                    columnNumber: 23
                                                }, this)
                                            }, void 0, false, {
                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                lineNumber: 1630,
                                                columnNumber: 17
                                            }, this),
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$button$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Button"], {
                                                variant: "ghost",
                                                size: "icon",
                                                onClick: ()=>__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$lib$2f$audio$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["speechService"].cancel(),
                                                className: "h-8 w-8 text-muted-foreground",
                                                title: "Stop spoken response",
                                                "aria-label": "Stop spoken response",
                                                children: /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$square$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__Square$3e$__["Square"], {
                                                    className: "w-3.5 h-3.5"
                                                }, void 0, false, {
                                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                                    lineNumber: 1653,
                                                    columnNumber: 19
                                                }, this)
                                            }, void 0, false, {
                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                lineNumber: 1645,
                                                columnNumber: 17
                                            }, this),
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$button$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Button"], {
                                                size: "sm",
                                                variant: "outline",
                                                onClick: handleFinishProceeding,
                                                disabled: isFinishingProceeding,
                                                className: "text-xs h-8 gap-1.5 border-border hover:bg-destructive/10 hover:text-destructive",
                                                children: /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("span", {
                                                    children: "Conclude"
                                                }, void 0, false, {
                                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                                    lineNumber: 1663,
                                                    columnNumber: 19
                                                }, this)
                                            }, void 0, false, {
                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                lineNumber: 1656,
                                                columnNumber: 17
                                            }, this)
                                        ]
                                    }, void 0, true, {
                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                        lineNumber: 1613,
                                        columnNumber: 15
                                    }, this)
                                ]
                            }, void 0, true, {
                                fileName: "[project]/src/app/courtroom/page.tsx",
                                lineNumber: 1599,
                                columnNumber: 13
                            }, this),
                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                className: "flex-1 p-4 sm:p-6 overflow-y-auto grid grid-cols-1 md:grid-cols-2 gap-4 content-start",
                                children: [
                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                        className: "w-full",
                                        children: /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                            className: `w-full h-full p-4 rounded-2xl border transition-all ${judgeIsSpeaking || isAwaitingAI && activeSpeakerId === 'part-judge' ? 'border-primary bg-primary/10 shadow-lg shadow-primary/10 ring-2 ring-primary/40' : 'border-border bg-card/80 opacity-90'}`,
                                            children: [
                                                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                    className: "flex items-center justify-between pb-2 border-b border-border/60",
                                                    children: [
                                                        /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                            className: "flex items-center gap-2",
                                                            children: [
                                                                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                                    className: "w-8 h-8 rounded-full bg-primary/20 text-primary flex items-center justify-center font-bold",
                                                                    children: /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$gavel$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__Gavel$3e$__["Gavel"], {
                                                                        className: "w-4 h-4"
                                                                    }, void 0, false, {
                                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                                        lineNumber: 1683,
                                                                        columnNumber: 25
                                                                    }, this)
                                                                }, void 0, false, {
                                                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                                                    lineNumber: 1682,
                                                                    columnNumber: 23
                                                                }, this),
                                                                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                                    children: [
                                                                        /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                                            className: "text-xs font-bold text-foreground",
                                                                            children: "Presiding Judge"
                                                                        }, void 0, false, {
                                                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                                                            lineNumber: 1686,
                                                                            columnNumber: 25
                                                                        }, this),
                                                                        /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                                            className: "text-[10px] text-muted-foreground",
                                                                            children: "Commercial Court"
                                                                        }, void 0, false, {
                                                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                                                            lineNumber: 1687,
                                                                            columnNumber: 25
                                                                        }, this)
                                                                    ]
                                                                }, void 0, true, {
                                                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                                                    lineNumber: 1685,
                                                                    columnNumber: 23
                                                                }, this)
                                                            ]
                                                        }, void 0, true, {
                                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                                            lineNumber: 1681,
                                                            columnNumber: 21
                                                        }, this),
                                                        judgeIsSpeaking && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$badge$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Badge"], {
                                                            className: "bg-primary text-primary-foreground text-[9px] animate-pulse",
                                                            children: "Speaking to Court"
                                                        }, void 0, false, {
                                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                                            lineNumber: 1691,
                                                            columnNumber: 23
                                                        }, this),
                                                        isAwaitingAI && activeSpeakerId === 'part-judge' && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$badge$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Badge"], {
                                                            className: "bg-primary/80 text-primary-foreground text-[9px]",
                                                            children: [
                                                                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$loader$2d$circle$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__Loader2$3e$__["Loader2"], {
                                                                    className: "w-2.5 h-2.5 animate-spin mr-1 inline"
                                                                }, void 0, false, {
                                                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                                                    lineNumber: 1695,
                                                                    columnNumber: 25
                                                                }, this),
                                                                "Thinking"
                                                            ]
                                                        }, void 0, true, {
                                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                                            lineNumber: 1694,
                                                            columnNumber: 23
                                                        }, this),
                                                        isSessionCompleted && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$badge$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Badge"], {
                                                            variant: "outline",
                                                            className: "text-[9px]",
                                                            children: "Completed"
                                                        }, void 0, false, {
                                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                                            lineNumber: 1699,
                                                            columnNumber: 44
                                                        }, this),
                                                        !isSessionCompleted && !isAwaitingAI && !judgeIsSpeaking && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$badge$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Badge"], {
                                                            variant: "outline",
                                                            className: "text-[9px]",
                                                            children: "Idle"
                                                        }, void 0, false, {
                                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                                            lineNumber: 1700,
                                                            columnNumber: 82
                                                        }, this)
                                                    ]
                                                }, void 0, true, {
                                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                                    lineNumber: 1680,
                                                    columnNumber: 19
                                                }, this),
                                                judgeIsSpeaking && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                    className: "flex items-center justify-center gap-1 py-2",
                                                    children: [
                                                        16,
                                                        28,
                                                        12,
                                                        32,
                                                        20,
                                                        36,
                                                        14,
                                                        24,
                                                        30,
                                                        18
                                                    ].map((h, i)=>/*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("span", {
                                                            style: {
                                                                height: `${h}px`
                                                            },
                                                            className: "w-1 bg-primary rounded-full animate-bounce"
                                                        }, i, false, {
                                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                                            lineNumber: 1706,
                                                            columnNumber: 25
                                                        }, this))
                                                }, void 0, false, {
                                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                                    lineNumber: 1704,
                                                    columnNumber: 21
                                                }, this),
                                                latestJudgeTurn ? /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                    className: "mt-2 max-h-48 overflow-y-auto border-t border-primary/20 pt-2 text-sm leading-relaxed",
                                                    "aria-label": "Judge transcript",
                                                    "data-testid": "judge-transcript",
                                                    children: judgeTurns.map((turn)=>/*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                                            className: "mb-2 text-foreground",
                                                            children: turn.text
                                                        }, turn.id, false, {
                                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                                            lineNumber: 1712,
                                                            columnNumber: 49
                                                        }, this))
                                                }, void 0, false, {
                                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                                    lineNumber: 1711,
                                                    columnNumber: 21
                                                }, this) : isAwaitingAI && courtroomStage === 0 ? /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                                    className: "pt-3 text-xs text-muted-foreground",
                                                    "data-testid": "judge-transcript",
                                                    children: "The Judge is preparing the opening instruction…"
                                                }, void 0, false, {
                                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                                    lineNumber: 1715,
                                                    columnNumber: 21
                                                }, this) : null
                                            ]
                                        }, void 0, true, {
                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                            lineNumber: 1673,
                                            columnNumber: 17
                                        }, this)
                                    }, void 0, false, {
                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                        lineNumber: 1672,
                                        columnNumber: 15
                                    }, this),
                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                        className: `p-3.5 rounded-xl border transition-all ${counselIsSpeaking || isAwaitingAI && activeSpeakerId === 'part-opp-counsel' ? 'border-destructive bg-destructive/10 shadow-md ring-2 ring-destructive/40' : 'border-border bg-card/80 opacity-85'}`,
                                        children: [
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                className: "flex items-center justify-between",
                                                children: [
                                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                        className: "flex items-center gap-2",
                                                        children: [
                                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                                className: "w-7 h-7 rounded-full bg-destructive/15 text-destructive flex items-center justify-center font-bold text-xs",
                                                                children: "OC"
                                                            }, void 0, false, {
                                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                                lineNumber: 1730,
                                                                columnNumber: 23
                                                            }, this),
                                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                                children: [
                                                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                                        className: "text-xs font-bold text-foreground",
                                                                        children: selectedRole === 'plaintiff_counsel' ? defendantParty?.counsel || 'Defendant Counsel' : claimantParty?.counsel || 'Claimant Counsel'
                                                                    }, void 0, false, {
                                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                                        lineNumber: 1734,
                                                                        columnNumber: 25
                                                                    }, this),
                                                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                                        className: "text-[10px] text-muted-foreground",
                                                                        children: selectedRole === 'plaintiff_counsel' ? 'Defendant Counsel' : 'Claimant Counsel'
                                                                    }, void 0, false, {
                                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                                        lineNumber: 1739,
                                                                        columnNumber: 25
                                                                    }, this)
                                                                ]
                                                            }, void 0, true, {
                                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                                lineNumber: 1733,
                                                                columnNumber: 23
                                                            }, this)
                                                        ]
                                                    }, void 0, true, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 1729,
                                                        columnNumber: 21
                                                    }, this),
                                                    isSessionCompleted ? /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$badge$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Badge"], {
                                                        variant: "outline",
                                                        className: "text-[9px]",
                                                        children: "Completed"
                                                    }, void 0, false, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 1744,
                                                        columnNumber: 43
                                                    }, this) : isAwaitingAI && activeSpeakerId === 'part-opp-counsel' ? /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$badge$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Badge"], {
                                                        variant: "outline",
                                                        className: "text-[9px]",
                                                        children: "Thinking"
                                                    }, void 0, false, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 1744,
                                                        columnNumber: 168
                                                    }, this) : counselIsSpeaking ? /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$badge$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Badge"], {
                                                        variant: "destructive",
                                                        className: "text-[9px] animate-pulse",
                                                        children: "Speaking"
                                                    }, void 0, false, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 1744,
                                                        columnNumber: 255
                                                    }, this) : /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$badge$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Badge"], {
                                                        variant: "outline",
                                                        className: "text-[9px]",
                                                        children: "Idle"
                                                    }, void 0, false, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 1744,
                                                        columnNumber: 340
                                                    }, this)
                                                ]
                                            }, void 0, true, {
                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                lineNumber: 1728,
                                                columnNumber: 19
                                            }, this),
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                className: "mt-2 max-h-48 overflow-y-auto border-t border-destructive/20 pt-2 text-sm leading-relaxed",
                                                "aria-label": "Opposing Counsel transcript",
                                                "data-testid": "counsel-transcript",
                                                children: [
                                                    counselTurns.map((turn)=>/*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                                            className: "mb-2 text-foreground",
                                                            children: turn.text
                                                        }, turn.id, false, {
                                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                                            lineNumber: 1747,
                                                            columnNumber: 49
                                                        }, this)),
                                                    activeSpeakerId === 'part-opp-counsel' && isAwaitingAI && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                                        className: "text-muted-foreground",
                                                        children: "Counsel is preparing a response…"
                                                    }, void 0, false, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 1748,
                                                        columnNumber: 80
                                                    }, this)
                                                ]
                                            }, void 0, true, {
                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                lineNumber: 1746,
                                                columnNumber: 19
                                            }, this)
                                        ]
                                    }, void 0, true, {
                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                        lineNumber: 1721,
                                        columnNumber: 17
                                    }, this),
                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                        className: `p-3.5 rounded-xl border transition-all ${witnessIsSpeaking || isAwaitingAI && activeSpeakerId === 'part-witness' ? 'border-amber-500 bg-amber-500/10 shadow-md ring-2 ring-amber-500/40' : 'border-border bg-card/80 opacity-85'}`,
                                        children: [
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                className: "flex items-center justify-between",
                                                children: [
                                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                        className: "flex items-center gap-2",
                                                        children: [
                                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                                className: "w-7 h-7 rounded-full bg-amber-500/15 text-amber-500 flex items-center justify-center font-bold text-xs",
                                                                children: activeWitness ? getInitials(activeWitness.name) : 'W'
                                                            }, void 0, false, {
                                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                                lineNumber: 1761,
                                                                columnNumber: 23
                                                            }, this),
                                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                                children: [
                                                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                                        className: "text-xs font-bold text-foreground",
                                                                        children: activeWitness?.name || 'Witness'
                                                                    }, void 0, false, {
                                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                                        lineNumber: 1765,
                                                                        columnNumber: 25
                                                                    }, this),
                                                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                                        className: "text-[10px] text-muted-foreground",
                                                                        children: activeWitness?.role || 'Witness Box'
                                                                    }, void 0, false, {
                                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                                        lineNumber: 1768,
                                                                        columnNumber: 25
                                                                    }, this)
                                                                ]
                                                            }, void 0, true, {
                                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                                lineNumber: 1764,
                                                                columnNumber: 23
                                                            }, this)
                                                        ]
                                                    }, void 0, true, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 1760,
                                                        columnNumber: 21
                                                    }, this),
                                                    isSessionCompleted ? /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$badge$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Badge"], {
                                                        variant: "outline",
                                                        className: "text-[9px]",
                                                        children: "Completed"
                                                    }, void 0, false, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 1773,
                                                        columnNumber: 43
                                                    }, this) : isAwaitingAI && activeSpeakerId === 'part-witness' ? /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$badge$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Badge"], {
                                                        variant: "outline",
                                                        className: "text-[9px]",
                                                        children: "Thinking"
                                                    }, void 0, false, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 1773,
                                                        columnNumber: 164
                                                    }, this) : witnessIsSpeaking ? /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$badge$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Badge"], {
                                                        className: "bg-amber-500 text-white text-[9px] animate-pulse",
                                                        children: "Speaking"
                                                    }, void 0, false, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 1773,
                                                        columnNumber: 251
                                                    }, this) : /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$badge$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Badge"], {
                                                        variant: "outline",
                                                        className: "text-[9px]",
                                                        children: "Idle"
                                                    }, void 0, false, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 1773,
                                                        columnNumber: 338
                                                    }, this)
                                                ]
                                            }, void 0, true, {
                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                lineNumber: 1759,
                                                columnNumber: 19
                                            }, this),
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                className: "mt-2 max-h-48 overflow-y-auto border-t border-amber-500/20 pt-2 text-sm leading-relaxed",
                                                "aria-label": "Witness transcript",
                                                "data-testid": "witness-transcript",
                                                children: [
                                                    witnessTurns.map((turn)=>/*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                                            className: "mb-2 text-foreground",
                                                            children: turn.text
                                                        }, turn.id, false, {
                                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                                            lineNumber: 1776,
                                                            columnNumber: 49
                                                        }, this)),
                                                    activeSpeakerId === 'part-witness' && isAwaitingAI && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                                        className: "text-muted-foreground",
                                                        children: "Witness is preparing an answer…"
                                                    }, void 0, false, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 1777,
                                                        columnNumber: 76
                                                    }, this)
                                                ]
                                            }, void 0, true, {
                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                lineNumber: 1775,
                                                columnNumber: 19
                                            }, this)
                                        ]
                                    }, void 0, true, {
                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                        lineNumber: 1752,
                                        columnNumber: 17
                                    }, this),
                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                        className: "w-full",
                                        children: /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                            className: `w-full h-full p-3.5 rounded-xl border text-center transition-all ${activeSpeakerId === 'part-student' ? 'border-emerald-500 bg-emerald-500/10 shadow-md ring-2 ring-emerald-500/40' : 'border-border bg-card/80'}`,
                                            children: [
                                                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                    className: "flex items-center justify-between",
                                                    children: [
                                                        /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                            className: "flex items-center gap-2",
                                                            children: [
                                                                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                                    className: "w-7 h-7 rounded-full bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 flex items-center justify-center font-bold text-xs",
                                                                    children: "YO"
                                                                }, void 0, false, {
                                                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                                                    lineNumber: 1792,
                                                                    columnNumber: 23
                                                                }, this),
                                                                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                                    className: "text-left",
                                                                    children: [
                                                                        /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                                            className: "text-xs font-bold text-foreground",
                                                                            children: "You (Advocate)"
                                                                        }, void 0, false, {
                                                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                                                            lineNumber: 1796,
                                                                            columnNumber: 25
                                                                        }, this),
                                                                        /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                                            className: "text-[10px] text-muted-foreground",
                                                                            children: selectedRole === 'plaintiff_counsel' ? 'Claimant Counsel Podium' : 'Defendant Counsel Podium'
                                                                        }, void 0, false, {
                                                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                                                            lineNumber: 1797,
                                                                            columnNumber: 25
                                                                        }, this)
                                                                    ]
                                                                }, void 0, true, {
                                                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                                                    lineNumber: 1795,
                                                                    columnNumber: 23
                                                                }, this)
                                                            ]
                                                        }, void 0, true, {
                                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                                            lineNumber: 1791,
                                                            columnNumber: 21
                                                        }, this),
                                                        activeSpeakerId === 'part-student' && !isSubmittingTurn && !isAwaitingAI && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$badge$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Badge"], {
                                                            className: "bg-emerald-600 text-white text-[9px]",
                                                            children: "At the Lectern"
                                                        }, void 0, false, {
                                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                                            lineNumber: 1803,
                                                            columnNumber: 23
                                                        }, this),
                                                        microphoneState === 'listening' && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$badge$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Badge"], {
                                                            className: "bg-emerald-600 text-white text-[9px]",
                                                            children: "Listening"
                                                        }, void 0, false, {
                                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                                            lineNumber: 1805,
                                                            columnNumber: 57
                                                        }, this),
                                                        microphoneState === 'processing' && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$badge$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Badge"], {
                                                            variant: "outline",
                                                            className: "text-[9px]",
                                                            children: "Processing"
                                                        }, void 0, false, {
                                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                                            lineNumber: 1806,
                                                            columnNumber: 58
                                                        }, this),
                                                        isSubmittingTurn && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$badge$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Badge"], {
                                                            className: "bg-emerald-600/80 text-white text-[9px]",
                                                            children: [
                                                                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$loader$2d$circle$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__Loader2$3e$__["Loader2"], {
                                                                    className: "w-2.5 h-2.5 animate-spin mr-1 inline"
                                                                }, void 0, false, {
                                                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                                                    lineNumber: 1809,
                                                                    columnNumber: 25
                                                                }, this),
                                                                "Submitting"
                                                            ]
                                                        }, void 0, true, {
                                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                                            lineNumber: 1808,
                                                            columnNumber: 23
                                                        }, this)
                                                    ]
                                                }, void 0, true, {
                                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                                    lineNumber: 1790,
                                                    columnNumber: 19
                                                }, this),
                                                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                    className: "mt-2 max-h-48 overflow-y-auto border-t border-emerald-500/20 pt-2 text-left text-sm leading-relaxed",
                                                    "aria-label": "Student transcript",
                                                    "data-testid": "student-transcript",
                                                    children: [
                                                        studentTurns.map((turn)=>/*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                                                className: "mb-2 whitespace-pre-wrap text-foreground",
                                                                children: turn.text
                                                            }, turn.id, false, {
                                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                                lineNumber: 1815,
                                                                columnNumber: 49
                                                            }, this)),
                                                        recognizedPreview && microphoneState !== 'listening' && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                            className: "mb-2 space-y-1.5",
                                                            children: [
                                                                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("label", {
                                                                    htmlFor: "recognized-speech-preview",
                                                                    className: "text-[10px] font-medium text-muted-foreground",
                                                                    children: "Review and correct the recognized words before submitting"
                                                                }, void 0, false, {
                                                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                                                    lineNumber: 1818,
                                                                    columnNumber: 25
                                                                }, this),
                                                                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$textarea$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Textarea"], {
                                                                    id: "recognized-speech-preview",
                                                                    value: recognizedPreview,
                                                                    onChange: (event)=>{
                                                                        setRecognizedPreview(event.target.value);
                                                                    },
                                                                    disabled: isCourtroomBusy || isSessionCompleted,
                                                                    rows: 3,
                                                                    "aria-label": "Review and edit recognized speech",
                                                                    "data-testid": "recognized-student-utterance",
                                                                    className: "min-h-20 resize-y bg-background text-xs leading-relaxed"
                                                                }, void 0, false, {
                                                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                                                    lineNumber: 1821,
                                                                    columnNumber: 25
                                                                }, this)
                                                            ]
                                                        }, void 0, true, {
                                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                                            lineNumber: 1817,
                                                            columnNumber: 23
                                                        }, this),
                                                        recognizedPreview && microphoneState === 'listening' && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                                            className: "mb-2 whitespace-pre-wrap text-foreground",
                                                            "aria-live": "polite",
                                                            "data-testid": "recognized-student-utterance",
                                                            children: recognizedPreview
                                                        }, void 0, false, {
                                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                                            lineNumber: 1835,
                                                            columnNumber: 78
                                                        }, this),
                                                        !studentTurns.length && !recognizedPreview && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                                            className: "text-muted-foreground",
                                                            children: "Your spoken submissions will appear here."
                                                        }, void 0, false, {
                                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                                            lineNumber: 1836,
                                                            columnNumber: 68
                                                        }, this),
                                                        microphoneState === 'listening' && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                                            className: "text-muted-foreground",
                                                            children: "Listening…"
                                                        }, void 0, false, {
                                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                                            lineNumber: 1837,
                                                            columnNumber: 57
                                                        }, this),
                                                        isSubmittingTurn && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                                            className: "text-muted-foreground",
                                                            children: "Submitting your recognized utterance…"
                                                        }, void 0, false, {
                                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                                            lineNumber: 1838,
                                                            columnNumber: 42
                                                        }, this)
                                                    ]
                                                }, void 0, true, {
                                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                                    lineNumber: 1814,
                                                    columnNumber: 19
                                                }, this)
                                            ]
                                        }, void 0, true, {
                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                            lineNumber: 1783,
                                            columnNumber: 17
                                        }, this)
                                    }, void 0, false, {
                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                        lineNumber: 1782,
                                        columnNumber: 15
                                    }, this),
                                    isAwaitingAI && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                        className: "flex justify-center md:col-span-2",
                                        children: /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                            className: "flex items-center gap-3 px-4 py-3 rounded-xl border border-primary/30 bg-primary/5 max-w-lg w-full",
                                            children: [
                                                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$zap$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__Zap$3e$__["Zap"], {
                                                    className: "w-4 h-4 text-primary shrink-0 animate-pulse"
                                                }, void 0, false, {
                                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                                    lineNumber: 1847,
                                                    columnNumber: 21
                                                }, this),
                                                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("span", {
                                                    className: "text-xs text-primary font-medium",
                                                    children: getAiWaitingMessage(courtroomStage)
                                                }, void 0, false, {
                                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                                    lineNumber: 1848,
                                                    columnNumber: 21
                                                }, this),
                                                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$loader$2d$circle$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__Loader2$3e$__["Loader2"], {
                                                    className: "w-3.5 h-3.5 animate-spin text-primary shrink-0 ml-auto"
                                                }, void 0, false, {
                                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                                    lineNumber: 1851,
                                                    columnNumber: 21
                                                }, this)
                                            ]
                                        }, void 0, true, {
                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                            lineNumber: 1846,
                                            columnNumber: 19
                                        }, this)
                                    }, void 0, false, {
                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                        lineNumber: 1845,
                                        columnNumber: 17
                                    }, this)
                                ]
                            }, void 0, true, {
                                fileName: "[project]/src/app/courtroom/page.tsx",
                                lineNumber: 1669,
                                columnNumber: 13
                            }, this),
                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                className: "p-3 sm:p-4 border-t border-border bg-card/80 backdrop-blur-md space-y-3",
                                children: [
                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                        className: "flex flex-wrap items-center justify-between gap-2",
                                        children: [
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                className: "flex items-center gap-2",
                                                children: [
                                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$button$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Button"], {
                                                        size: "sm",
                                                        onClick: handleAdvanceStage,
                                                        disabled: courtroomStage >= 5 || isCourtroomBusy || isSessionCompleted,
                                                        className: "text-xs font-semibold gap-1.5 bg-primary text-primary-foreground shadow-xs",
                                                        children: [
                                                            isAdvancingStage ? /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$loader$2d$circle$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__Loader2$3e$__["Loader2"], {
                                                                className: "w-3.5 h-3.5 animate-spin"
                                                            }, void 0, false, {
                                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                                lineNumber: 1869,
                                                                columnNumber: 25
                                                            }, this) : /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$play$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__Play$3e$__["Play"], {
                                                                className: "w-3.5 h-3.5 fill-current"
                                                            }, void 0, false, {
                                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                                lineNumber: 1870,
                                                                columnNumber: 25
                                                            }, this),
                                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("span", {
                                                                children: isAdvancingStage ? 'Advancing…' : 'Advance Stage'
                                                            }, void 0, false, {
                                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                                lineNumber: 1871,
                                                                columnNumber: 21
                                                            }, this)
                                                        ]
                                                    }, void 0, true, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 1862,
                                                        columnNumber: 19
                                                    }, this),
                                                    isRealSession && courtroomStage === 5 && !isSessionCompleted && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$button$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Button"], {
                                                        size: "sm",
                                                        variant: "secondary",
                                                        onClick: handleDeliverFinalJudgment,
                                                        disabled: isCourtroomBusy,
                                                        className: "text-xs font-semibold gap-1.5 shadow-xs",
                                                        children: [
                                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$scale$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__Scale$3e$__["Scale"], {
                                                                className: "w-3.5 h-3.5"
                                                            }, void 0, false, {
                                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                                lineNumber: 1882,
                                                                columnNumber: 23
                                                            }, this),
                                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("span", {
                                                                children: "Deliver Final Judgment"
                                                            }, void 0, false, {
                                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                                lineNumber: 1883,
                                                                columnNumber: 23
                                                            }, this)
                                                        ]
                                                    }, void 0, true, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 1875,
                                                        columnNumber: 21
                                                    }, this),
                                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$button$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Button"], {
                                                        size: "sm",
                                                        variant: "destructive",
                                                        onClick: openObjectionModal,
                                                        disabled: isSessionCompleted || isCourtroomBusy,
                                                        className: "text-xs font-semibold gap-1.5 shadow-xs",
                                                        children: [
                                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$gavel$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__Gavel$3e$__["Gavel"], {
                                                                className: "w-3.5 h-3.5"
                                                            }, void 0, false, {
                                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                                lineNumber: 1894,
                                                                columnNumber: 21
                                                            }, this),
                                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("span", {
                                                                children: "Raise Objection"
                                                            }, void 0, false, {
                                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                                lineNumber: 1895,
                                                                columnNumber: 21
                                                            }, this)
                                                        ]
                                                    }, void 0, true, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 1887,
                                                        columnNumber: 19
                                                    }, this),
                                                    caseData?.evidence && caseData.evidence.length > 0 && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$button$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Button"], {
                                                        size: "sm",
                                                        variant: "outline",
                                                        onClick: ()=>{
                                                            const nextExhibit = caseData.evidence.find((e)=>!admittedEvidenceIds.includes(e.id)) || caseData.evidence[0];
                                                            setRightPanelTab('evidence');
                                                            openEvidenceViewer(nextExhibit);
                                                        },
                                                        disabled: isCourtroomBusy,
                                                        className: "text-xs gap-1.5 border-border",
                                                        children: [
                                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$file$2d$text$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__FileText$3e$__["FileText"], {
                                                                className: "w-3.5 h-3.5"
                                                            }, void 0, false, {
                                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                                lineNumber: 1912,
                                                                columnNumber: 23
                                                            }, this),
                                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("span", {
                                                                children: "Tender Exhibit"
                                                            }, void 0, false, {
                                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                                lineNumber: 1913,
                                                                columnNumber: 23
                                                            }, this)
                                                        ]
                                                    }, void 0, true, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 1899,
                                                        columnNumber: 21
                                                    }, this)
                                                ]
                                            }, void 0, true, {
                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                lineNumber: 1861,
                                                columnNumber: 17
                                            }, this),
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                className: "flex items-center gap-2",
                                                children: /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$button$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Button"], {
                                                    variant: "ghost",
                                                    size: "sm",
                                                    onClick: openCaseFileModal,
                                                    className: "text-xs text-muted-foreground hover:text-foreground",
                                                    children: [
                                                        /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$book$2d$open$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__BookOpen$3e$__["BookOpen"], {
                                                            className: "w-3.5 h-3.5 mr-1"
                                                        }, void 0, false, {
                                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                                            lineNumber: 1925,
                                                            columnNumber: 21
                                                        }, this),
                                                        /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("span", {
                                                            children: "Docket"
                                                        }, void 0, false, {
                                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                                            lineNumber: 1926,
                                                            columnNumber: 21
                                                        }, this)
                                                    ]
                                                }, void 0, true, {
                                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                                    lineNumber: 1919,
                                                    columnNumber: 19
                                                }, this)
                                            }, void 0, false, {
                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                lineNumber: 1918,
                                                columnNumber: 17
                                            }, this)
                                        ]
                                    }, void 0, true, {
                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                        lineNumber: 1860,
                                        columnNumber: 15
                                    }, this),
                                    stageError && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                        className: "flex items-center justify-between gap-2 px-3 py-2 rounded-lg border border-destructive/40 bg-destructive/10 text-destructive text-[11px]",
                                        children: [
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("span", {
                                                className: "flex items-center gap-1.5",
                                                children: [
                                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$triangle$2d$alert$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__AlertTriangle$3e$__["AlertTriangle"], {
                                                        className: "w-3.5 h-3.5 shrink-0"
                                                    }, void 0, false, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 1935,
                                                        columnNumber: 21
                                                    }, this),
                                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("span", {
                                                        children: stageError
                                                    }, void 0, false, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 1936,
                                                        columnNumber: 21
                                                    }, this)
                                                ]
                                            }, void 0, true, {
                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                lineNumber: 1934,
                                                columnNumber: 19
                                            }, this),
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("button", {
                                                type: "button",
                                                onClick: ()=>setStageError(null),
                                                className: "text-[10px] underline hover:opacity-80 shrink-0",
                                                children: "Dismiss"
                                            }, void 0, false, {
                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                lineNumber: 1938,
                                                columnNumber: 19
                                            }, this)
                                        ]
                                    }, void 0, true, {
                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                        lineNumber: 1933,
                                        columnNumber: 17
                                    }, this),
                                    turnError && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                        className: "flex items-center justify-between gap-2 px-3 py-2 rounded-lg border border-destructive/40 bg-destructive/10 text-destructive text-[11px]",
                                        children: [
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("span", {
                                                className: "flex items-center gap-1.5",
                                                children: [
                                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$triangle$2d$alert$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__AlertTriangle$3e$__["AlertTriangle"], {
                                                        className: "w-3.5 h-3.5 shrink-0"
                                                    }, void 0, false, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 1948,
                                                        columnNumber: 21
                                                    }, this),
                                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("span", {
                                                        children: turnError
                                                    }, void 0, false, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 1949,
                                                        columnNumber: 21
                                                    }, this),
                                                    lastSavedTurnId && !isSubmittingTurn && !isAwaitingAI && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("span", {
                                                        className: "ml-1 text-muted-foreground",
                                                        children: [
                                                            "Your argument was saved (turn #",
                                                            lastSavedTurnId,
                                                            "). Retry the AI response without resubmitting it."
                                                        ]
                                                    }, void 0, true, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 1951,
                                                        columnNumber: 23
                                                    }, this)
                                                ]
                                            }, void 0, true, {
                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                lineNumber: 1947,
                                                columnNumber: 19
                                            }, this),
                                            lastSavedTurnId && !isSubmittingTurn && !isAwaitingAI && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$button$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Button"], {
                                                type: "button",
                                                size: "sm",
                                                variant: "outline",
                                                onClick: handleRetryAiResponse,
                                                className: "h-7 shrink-0 text-[10px]",
                                                children: "Retry AI Response"
                                            }, void 0, false, {
                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                lineNumber: 1957,
                                                columnNumber: 21
                                            }, this),
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("button", {
                                                type: "button",
                                                onClick: ()=>setTurnError(null),
                                                className: "text-[10px] underline hover:opacity-80 shrink-0",
                                                children: "Dismiss"
                                            }, void 0, false, {
                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                lineNumber: 1961,
                                                columnNumber: 19
                                            }, this)
                                        ]
                                    }, void 0, true, {
                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                        lineNumber: 1946,
                                        columnNumber: 17
                                    }, this),
                                    isSessionCompleted && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                        className: "flex items-center justify-between gap-2 px-3 py-2 rounded-lg border border-primary/40 bg-primary/10 text-primary text-[11px]",
                                        children: [
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("span", {
                                                className: "font-medium",
                                                children: isEarlyEvaluationPending ? 'The proceeding is closed. Evaluation was not saved; retry when the evaluation service is available.' : 'Proceeding concluded — the saved evaluation is available.'
                                            }, void 0, false, {
                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                lineNumber: 1970,
                                                columnNumber: 19
                                            }, this),
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$button$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Button"], {
                                                size: "sm",
                                                variant: "default",
                                                onClick: handleFinishProceeding,
                                                disabled: isCourtroomBusy,
                                                className: "h-7 text-[10px]",
                                                children: isFinishingProceeding ? 'Evaluating…' : isEarlyEvaluationPending ? 'Retry Evaluation' : 'View Performance'
                                            }, void 0, false, {
                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                lineNumber: 1975,
                                                columnNumber: 19
                                            }, this)
                                        ]
                                    }, void 0, true, {
                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                        lineNumber: 1969,
                                        columnNumber: 17
                                    }, this),
                                    isRealSession && !isSessionCompleted && activeBackendSessionId && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                        className: "flex flex-col items-end gap-2",
                                        children: [
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                className: "text-right text-[11px] text-muted-foreground",
                                                "aria-live": "polite",
                                                "data-testid": "evaluation-eligibility",
                                                children: [
                                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                                        children: [
                                                            "Evaluation readiness: ",
                                                            isEvaluationEligible ? 'Ready' : 'More participation needed'
                                                        ]
                                                    }, void 0, true, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 1984,
                                                        columnNumber: 21
                                                    }, this),
                                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                                        children: [
                                                            "Judge opening: ",
                                                            evaluationEligibility.judgeOpening ? 'saved' : 'needed',
                                                            " · Student submissions: ",
                                                            evaluationEligibility.studentSubmissions,
                                                            "/2 · Counsel responses: ",
                                                            evaluationEligibility.counselResponses,
                                                            "/1"
                                                        ]
                                                    }, void 0, true, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 1985,
                                                        columnNumber: 21
                                                    }, this),
                                                    !isEvaluationEligible && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                                        children: evaluationEligibility.missing.join(' · ')
                                                    }, void 0, false, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 1986,
                                                        columnNumber: 47
                                                    }, this)
                                                ]
                                            }, void 0, true, {
                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                lineNumber: 1983,
                                                columnNumber: 19
                                            }, this),
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$button$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Button"], {
                                                size: "sm",
                                                variant: "outline",
                                                onClick: handleFinishProceeding,
                                                disabled: isCourtroomBusy || !isEvaluationEligible,
                                                className: "text-xs",
                                                children: [
                                                    isFinishingProceeding ? /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$loader$2d$circle$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__Loader2$3e$__["Loader2"], {
                                                        className: "w-3.5 h-3.5 mr-1.5 animate-spin"
                                                    }, void 0, false, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 1995,
                                                        columnNumber: 46
                                                    }, this) : null,
                                                    isFinishingProceeding ? 'Evaluating…' : 'End Session & Evaluate'
                                                ]
                                            }, void 0, true, {
                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                lineNumber: 1988,
                                                columnNumber: 19
                                            }, this)
                                        ]
                                    }, void 0, true, {
                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                        lineNumber: 1982,
                                        columnNumber: 17
                                    }, this),
                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                        className: "flex items-center gap-2",
                                        children: [
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$button$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Button"], {
                                                type: "button",
                                                size: "icon",
                                                variant: microphoneState === 'listening' ? 'destructive' : 'outline',
                                                title: microphoneState === 'listening' ? 'Finish recording for transcription' : 'Start voice input',
                                                "aria-label": microphoneState === 'listening' ? 'Finish microphone recording' : 'Start microphone recording',
                                                disabled: (isCourtroomBusy || isSessionCompleted || isRealSession && courtroomStage >= 5 || Boolean(speakingTurnId)) && microphoneState !== 'listening' || microphoneState === 'requesting' || microphoneState === 'processing' || Boolean(recognizedPreview.trim()),
                                                onClick: ()=>{
                                                    if (microphoneState === 'listening') stopMicrophone();
                                                    else void startMicrophone();
                                                },
                                                className: "h-10 w-10 shrink-0",
                                                children: microphoneState === 'requesting' || microphoneState === 'processing' ? /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$loader$2d$circle$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__Loader2$3e$__["Loader2"], {
                                                    className: "w-4 h-4 animate-spin"
                                                }, void 0, false, {
                                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                                    lineNumber: 2016,
                                                    columnNumber: 23
                                                }, this) : /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$mic$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__Mic$3e$__["Mic"], {
                                                    className: "w-4 h-4"
                                                }, void 0, false, {
                                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                                    lineNumber: 2017,
                                                    columnNumber: 23
                                                }, this)
                                            }, void 0, false, {
                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                lineNumber: 2002,
                                                columnNumber: 17
                                            }, this),
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("span", {
                                                className: "text-xs text-muted-foreground",
                                                children: microphoneState === 'listening' ? 'Recording audio. Finish recording to transcribe it; the AI waits for your explicit submission.' : recognizedPreview.trim() ? 'Review or edit the Whisper transcription above, then submit it explicitly.' : 'Record up to 60 seconds, review the editable transcription, then submit it.'
                                            }, void 0, false, {
                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                lineNumber: 2019,
                                                columnNumber: 15
                                            }, this),
                                            !speechFallbackActive && (microphoneState === 'listening' || Boolean(recognizedPreview.trim())) && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$button$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Button"], {
                                                type: "button",
                                                size: "sm",
                                                onClick: handleFinishStudentSubmission,
                                                disabled: isCourtroomBusy || microphoneState === 'processing' || microphoneState === 'requesting',
                                                "aria-label": "Finish student argument and continue the hearing",
                                                "data-testid": "finish-student-submission",
                                                children: microphoneState === 'listening' ? 'Finish Recording' : 'Submit Reviewed Speech'
                                            }, void 0, false, {
                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                lineNumber: 2027,
                                                columnNumber: 19
                                            }, this)
                                        ]
                                    }, void 0, true, {
                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                        lineNumber: 2001,
                                        columnNumber: 15
                                    }, this),
                                    speechFallbackActive && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                        className: "text-[11px] font-medium text-amber-700 dark:text-amber-300",
                                        role: "status",
                                        "data-testid": "speech-text-fallback",
                                        children: "Text-only fallback active. Voice transcription is unavailable; type and submit your argument."
                                    }, void 0, false, {
                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                        lineNumber: 2040,
                                        columnNumber: 17
                                    }, this),
                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                        className: "space-y-2",
                                        "data-testid": "typed-submission",
                                        children: [
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                                className: "text-[11px] text-muted-foreground",
                                                children: speechFallbackActive ? 'Text-only fallback' : 'Or type your submission instead.'
                                            }, void 0, false, {
                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                lineNumber: 2045,
                                                columnNumber: 17
                                            }, this),
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("form", {
                                                onSubmit: handleStudentSubmit,
                                                className: "flex items-end gap-2",
                                                children: [
                                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$textarea$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Textarea"], {
                                                        placeholder: isSessionCompleted ? 'This proceeding has concluded.' : 'Type your submission to the Court…',
                                                        value: inputText,
                                                        onChange: (e)=>{
                                                            setInputText(e.target.value);
                                                            if (turnError) setTurnError(null);
                                                        },
                                                        disabled: isSubmittingTurn || isAwaitingAI || isFinishingProceeding || isSessionCompleted || isRealSession && courtroomStage >= 5,
                                                        rows: 2,
                                                        "aria-label": "Type a courtroom submission",
                                                        className: "min-h-10 resize-y text-sm"
                                                    }, void 0, false, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 2047,
                                                        columnNumber: 19
                                                    }, this),
                                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$button$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Button"], {
                                                        type: "submit",
                                                        size: "icon",
                                                        disabled: !inputText.trim() || isSubmittingTurn || isAwaitingAI || isFinishingProceeding || isSessionCompleted || isRealSession && courtroomStage >= 5,
                                                        "aria-label": "Submit typed argument",
                                                        children: isSubmittingTurn || isAwaitingAI ? /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$loader$2d$circle$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__Loader2$3e$__["Loader2"], {
                                                            className: "w-3.5 h-3.5 animate-spin"
                                                        }, void 0, false, {
                                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                                            lineNumber: 2060,
                                                            columnNumber: 57
                                                        }, this) : /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$send$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__Send$3e$__["Send"], {
                                                            className: "w-3.5 h-3.5"
                                                        }, void 0, false, {
                                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                                            lineNumber: 2060,
                                                            columnNumber: 108
                                                        }, this)
                                                    }, void 0, false, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 2059,
                                                        columnNumber: 19
                                                    }, this)
                                                ]
                                            }, void 0, true, {
                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                lineNumber: 2046,
                                                columnNumber: 17
                                            }, this)
                                        ]
                                    }, void 0, true, {
                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                        lineNumber: 2044,
                                        columnNumber: 15
                                    }, this),
                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                        "aria-live": "polite",
                                        className: "min-h-4 text-[10px] text-muted-foreground",
                                        children: [
                                            microphoneState === 'requesting' && 'Requesting microphone permission…',
                                            microphoneState === 'listening' && 'Recording. Your audio will be transcribed after you finish recording.',
                                            microphoneState === 'processing' && 'Whisper is transcribing your recording…',
                                            microphoneState === 'error' && microphoneError
                                        ]
                                    }, void 0, true, {
                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                        lineNumber: 2064,
                                        columnNumber: 15
                                    }, this)
                                ]
                            }, void 0, true, {
                                fileName: "[project]/src/app/courtroom/page.tsx",
                                lineNumber: 1858,
                                columnNumber: 13
                            }, this)
                        ]
                    }, void 0, true, {
                        fileName: "[project]/src/app/courtroom/page.tsx",
                        lineNumber: 1596,
                        columnNumber: 11
                    }, this),
                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                        className: "w-full lg:w-96 flex flex-col bg-card/50 border-t lg:border-t-0 lg:border-l border-border h-72 lg:h-auto overflow-hidden",
                        children: /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$tabs$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Tabs"], {
                            value: rightPanelTab,
                            onValueChange: (v)=>setRightPanelTab(v),
                            className: "flex-1 flex flex-col overflow-hidden",
                            children: [
                                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$tabs$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["TabsList"], {
                                    className: "grid grid-cols-5 h-10 w-full rounded-none border-b border-border bg-muted/40 p-1",
                                    children: [
                                        /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$tabs$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["TabsTrigger"], {
                                            value: "case",
                                            className: "px-1 text-[10px] sm:text-xs",
                                            children: "Case"
                                        }, void 0, false, {
                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                            lineNumber: 2078,
                                            columnNumber: 17
                                        }, this),
                                        /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$tabs$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["TabsTrigger"], {
                                            value: "evidence",
                                            className: "text-xs",
                                            children: "Exhibits"
                                        }, void 0, false, {
                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                            lineNumber: 2079,
                                            columnNumber: 17
                                        }, this),
                                        /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$tabs$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["TabsTrigger"], {
                                            value: "notes",
                                            className: "text-xs",
                                            children: "Witnesses"
                                        }, void 0, false, {
                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                            lineNumber: 2080,
                                            columnNumber: 17
                                        }, this),
                                        /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$tabs$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["TabsTrigger"], {
                                            value: "objections",
                                            className: "text-xs",
                                            children: "Objections"
                                        }, void 0, false, {
                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                            lineNumber: 2081,
                                            columnNumber: 17
                                        }, this),
                                        /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$tabs$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["TabsTrigger"], {
                                            value: "camera",
                                            className: "px-1 text-[10px] sm:text-xs",
                                            children: "Camera"
                                        }, void 0, false, {
                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                            lineNumber: 2082,
                                            columnNumber: 17
                                        }, this)
                                    ]
                                }, void 0, true, {
                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                    lineNumber: 2077,
                                    columnNumber: 15
                                }, this),
                                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$tabs$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["TabsContent"], {
                                    value: "case",
                                    className: "flex-1 overflow-y-auto p-3 space-y-3 m-0 text-xs",
                                    "data-testid": "case-client-panel",
                                    children: [
                                        /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                            className: "space-y-2 rounded-lg border border-border bg-background p-3",
                                            children: [
                                                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                    className: "flex flex-wrap items-center gap-2",
                                                    children: [
                                                        /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("h2", {
                                                            className: "font-semibold text-foreground",
                                                            children: caseData?.title || activeSimulation?.title || 'Case information'
                                                        }, void 0, false, {
                                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                                            lineNumber: 2088,
                                                            columnNumber: 21
                                                        }, this),
                                                        caseData?.isFictional && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$badge$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Badge"], {
                                                            variant: "outline",
                                                            className: "text-[9px]",
                                                            children: "Fictional case"
                                                        }, void 0, false, {
                                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                                            lineNumber: 2089,
                                                            columnNumber: 47
                                                        }, this)
                                                    ]
                                                }, void 0, true, {
                                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                                    lineNumber: 2087,
                                                    columnNumber: 19
                                                }, this),
                                                caseData?.caseNumber && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                                    className: "text-[11px] text-muted-foreground",
                                                    children: [
                                                        caseData.caseNumber,
                                                        " · ",
                                                        caseData.court || 'Courtroom simulation'
                                                    ]
                                                }, void 0, true, {
                                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                                    lineNumber: 2091,
                                                    columnNumber: 44
                                                }, this),
                                                caseData?.summary && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                                    className: "text-[11px] leading-relaxed text-muted-foreground",
                                                    children: caseData.summary
                                                }, void 0, false, {
                                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                                    lineNumber: 2092,
                                                    columnNumber: 41
                                                }, this)
                                            ]
                                        }, void 0, true, {
                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                            lineNumber: 2086,
                                            columnNumber: 17
                                        }, this),
                                        /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                            className: "rounded-lg border border-primary/20 bg-primary/5 p-3 space-y-1",
                                            children: [
                                                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                                    className: "font-semibold text-foreground",
                                                    children: [
                                                        "Your client: ",
                                                        selectedRole === 'plaintiff_counsel' ? claimantParty?.name || 'Claimant' : defendantParty?.name || 'Defendant'
                                                    ]
                                                }, void 0, true, {
                                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                                    lineNumber: 2095,
                                                    columnNumber: 19
                                                }, this),
                                                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                                    className: "text-[11px] text-muted-foreground",
                                                    children: selectedRole === 'plaintiff_counsel' ? claimantParty?.description : defendantParty?.description
                                                }, void 0, false, {
                                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                                    lineNumber: 2096,
                                                    columnNumber: 19
                                                }, this),
                                                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                                    className: "text-[10px] text-muted-foreground",
                                                    children: [
                                                        "You appear as ",
                                                        selectedRole === 'plaintiff_counsel' ? 'Claimant Counsel' : 'Defendant Counsel',
                                                        "."
                                                    ]
                                                }, void 0, true, {
                                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                                    lineNumber: 2097,
                                                    columnNumber: 19
                                                }, this)
                                            ]
                                        }, void 0, true, {
                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                            lineNumber: 2094,
                                            columnNumber: 17
                                        }, this),
                                        /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                            className: "space-y-2",
                                            children: [
                                                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("h3", {
                                                    className: "font-semibold text-foreground",
                                                    children: "Parties"
                                                }, void 0, false, {
                                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                                    lineNumber: 2100,
                                                    columnNumber: 19
                                                }, this),
                                                (caseData?.parties || []).map((party)=>/*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("article", {
                                                        className: "rounded-lg border border-border bg-background p-3",
                                                        children: [
                                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                                                className: "font-medium",
                                                                children: party.name
                                                            }, void 0, false, {
                                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                                lineNumber: 2103,
                                                                columnNumber: 23
                                                            }, this),
                                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                                                className: "text-[10px] text-primary",
                                                                children: [
                                                                    party.role,
                                                                    party.counsel ? ` · Counsel: ${party.counsel}` : ''
                                                                ]
                                                            }, void 0, true, {
                                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                                lineNumber: 2104,
                                                                columnNumber: 23
                                                            }, this),
                                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                                                className: "mt-1 text-[11px] text-muted-foreground",
                                                                children: party.description
                                                            }, void 0, false, {
                                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                                lineNumber: 2105,
                                                                columnNumber: 23
                                                            }, this)
                                                        ]
                                                    }, party.id, true, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 2102,
                                                        columnNumber: 21
                                                    }, this))
                                            ]
                                        }, void 0, true, {
                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                            lineNumber: 2099,
                                            columnNumber: 17
                                        }, this),
                                        caseData?.facts?.length ? /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                            className: "space-y-2",
                                            children: [
                                                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("h3", {
                                                    className: "font-semibold text-foreground",
                                                    children: "Case facts"
                                                }, void 0, false, {
                                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                                    lineNumber: 2111,
                                                    columnNumber: 21
                                                }, this),
                                                caseData.facts.slice(0, 5).map((fact)=>/*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                                        className: "rounded-lg border border-border bg-background p-2.5 text-[11px] leading-relaxed",
                                                        children: fact.description
                                                    }, fact.id, false, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 2113,
                                                        columnNumber: 23
                                                    }, this))
                                            ]
                                        }, void 0, true, {
                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                            lineNumber: 2110,
                                            columnNumber: 19
                                        }, this) : null
                                    ]
                                }, void 0, true, {
                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                    lineNumber: 2085,
                                    columnNumber: 15
                                }, this),
                                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$tabs$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["TabsContent"], {
                                    value: "camera",
                                    keepMounted: true,
                                    className: "flex-1 min-h-0 overflow-y-auto p-2 m-0",
                                    "data-testid": "camera-panel",
                                    children: activeBackendSessionId != null ? /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$courtroom$2f$PresentationAnalysis$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["PresentationAnalysis"], {
                                        sessionId: String(activeBackendSessionId)
                                    }, void 0, false, {
                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                        lineNumber: 2121,
                                        columnNumber: 21
                                    }, this) : /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                        className: "p-3 text-xs text-muted-foreground",
                                        children: "Camera analysis is available after a session starts."
                                    }, void 0, false, {
                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                        lineNumber: 2122,
                                        columnNumber: 21
                                    }, this)
                                }, void 0, false, {
                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                    lineNumber: 2119,
                                    columnNumber: 15
                                }, this),
                                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$tabs$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["TabsContent"], {
                                    value: "objections",
                                    className: "flex-1 overflow-y-auto p-3 space-y-3 m-0 text-xs",
                                    children: [
                                        /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                            className: "text-[11px] font-semibold text-foreground uppercase tracking-wider mb-2",
                                            children: [
                                                "Recorded Objections (",
                                                recordedObjections.length,
                                                ")"
                                            ]
                                        }, void 0, true, {
                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                            lineNumber: 2126,
                                            columnNumber: 17
                                        }, this),
                                        recordedObjections.length === 0 ? /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                            className: "text-muted-foreground text-[11px] italic",
                                            children: "No objections have been recorded."
                                        }, void 0, false, {
                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                            lineNumber: 2130,
                                            columnNumber: 19
                                        }, this) : recordedObjections.map((obj)=>/*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                className: "p-2.5 rounded-lg border border-destructive/30 bg-destructive/5 space-y-1",
                                                children: [
                                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                        className: "flex items-center justify-between",
                                                        children: [
                                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("span", {
                                                                className: "font-semibold text-foreground capitalize",
                                                                children: obj.type
                                                            }, void 0, false, {
                                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                                lineNumber: 2134,
                                                                columnNumber: 23
                                                            }, this),
                                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$badge$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Badge"], {
                                                                variant: "outline",
                                                                className: "text-[9px] capitalize",
                                                                children: obj.ruling
                                                            }, void 0, false, {
                                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                                lineNumber: 2135,
                                                                columnNumber: 23
                                                            }, this)
                                                        ]
                                                    }, void 0, true, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 2133,
                                                        columnNumber: 21
                                                    }, this),
                                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                                        className: "text-[11px] text-muted-foreground",
                                                        children: obj.reasoning
                                                    }, void 0, false, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 2137,
                                                        columnNumber: 21
                                                    }, this)
                                                ]
                                            }, obj.id, true, {
                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                lineNumber: 2132,
                                                columnNumber: 19
                                            }, this))
                                    ]
                                }, void 0, true, {
                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                    lineNumber: 2125,
                                    columnNumber: 15
                                }, this),
                                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$tabs$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["TabsContent"], {
                                    value: "evidence",
                                    className: "flex-1 overflow-y-auto p-3 space-y-2.5 m-0 text-xs",
                                    children: [
                                        /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                            className: "text-[11px] font-semibold text-foreground uppercase tracking-wider mb-2",
                                            children: "Case Bundle Exhibits"
                                        }, void 0, false, {
                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                            lineNumber: 2144,
                                            columnNumber: 17
                                        }, this),
                                        !caseData?.evidence || caseData.evidence.length === 0 ? /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                            className: "text-muted-foreground text-[11px] italic",
                                            children: "No exhibits available."
                                        }, void 0, false, {
                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                            lineNumber: 2148,
                                            columnNumber: 19
                                        }, this) : caseData.evidence.map((item)=>{
                                            const isAdmitted = admittedEvidenceIds.includes(item.id);
                                            return /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                onClick: ()=>openEvidenceViewer(item),
                                                className: "p-3 rounded-lg border border-border bg-background hover:border-primary/40 cursor-pointer space-y-1",
                                                children: [
                                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                        className: "flex items-center justify-between",
                                                        children: [
                                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("span", {
                                                                className: "font-mono font-bold text-foreground text-xs",
                                                                children: item.exhibitNumber || item.referenceNumber || item.id
                                                            }, void 0, false, {
                                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                                lineNumber: 2159,
                                                                columnNumber: 27
                                                            }, this),
                                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$badge$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Badge"], {
                                                                variant: isAdmitted ? 'default' : 'secondary',
                                                                className: "text-[9px]",
                                                                children: isAdmitted ? 'Presented' : 'Not presented'
                                                            }, void 0, false, {
                                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                                lineNumber: 2162,
                                                                columnNumber: 27
                                                            }, this)
                                                        ]
                                                    }, void 0, true, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 2158,
                                                        columnNumber: 25
                                                    }, this),
                                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                        className: "font-medium text-foreground",
                                                        children: item.title
                                                    }, void 0, false, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 2166,
                                                        columnNumber: 25
                                                    }, this),
                                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                                        className: "text-[10px] text-muted-foreground line-clamp-2",
                                                        children: item.description
                                                    }, void 0, false, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 2167,
                                                        columnNumber: 25
                                                    }, this)
                                                ]
                                            }, item.id, true, {
                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                lineNumber: 2153,
                                                columnNumber: 23
                                            }, this);
                                        })
                                    ]
                                }, void 0, true, {
                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                    lineNumber: 2143,
                                    columnNumber: 15
                                }, this),
                                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$tabs$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["TabsContent"], {
                                    value: "notes",
                                    className: "flex-1 overflow-y-auto p-3 space-y-3 m-0 text-xs",
                                    children: [
                                        /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                            className: "text-[11px] font-semibold text-foreground uppercase tracking-wider mb-2",
                                            children: "Witness Profiles"
                                        }, void 0, false, {
                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                            lineNumber: 2176,
                                            columnNumber: 17
                                        }, this),
                                        !caseData?.witnesses || caseData.witnesses.length === 0 ? /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                            className: "text-muted-foreground text-[11px] italic",
                                            children: "No witness information available."
                                        }, void 0, false, {
                                            fileName: "[project]/src/app/courtroom/page.tsx",
                                            lineNumber: 2180,
                                            columnNumber: 19
                                        }, this) : caseData.witnesses.map((w)=>/*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                className: "p-3 rounded-lg border border-border bg-background space-y-1",
                                                children: [
                                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                        className: "font-semibold text-foreground",
                                                        children: w.name
                                                    }, void 0, false, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 2184,
                                                        columnNumber: 23
                                                    }, this),
                                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("span", {
                                                        className: "text-[10px] font-medium text-primary",
                                                        children: w.role
                                                    }, void 0, false, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 2185,
                                                        columnNumber: 23
                                                    }, this),
                                                    w.background && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                                        className: "text-[11px] text-muted-foreground leading-relaxed",
                                                        children: w.background
                                                    }, void 0, false, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 2187,
                                                        columnNumber: 25
                                                    }, this),
                                                    w.statementSummary && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                                        className: "text-[11px] text-muted-foreground italic",
                                                        children: [
                                                            "“",
                                                            w.statementSummary,
                                                            "”"
                                                        ]
                                                    }, void 0, true, {
                                                        fileName: "[project]/src/app/courtroom/page.tsx",
                                                        lineNumber: 2190,
                                                        columnNumber: 25
                                                    }, this)
                                                ]
                                            }, w.id, true, {
                                                fileName: "[project]/src/app/courtroom/page.tsx",
                                                lineNumber: 2183,
                                                columnNumber: 21
                                            }, this))
                                    ]
                                }, void 0, true, {
                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                    lineNumber: 2175,
                                    columnNumber: 15
                                }, this)
                            ]
                        }, void 0, true, {
                            fileName: "[project]/src/app/courtroom/page.tsx",
                            lineNumber: 2076,
                            columnNumber: 13
                        }, this)
                    }, void 0, false, {
                        fileName: "[project]/src/app/courtroom/page.tsx",
                        lineNumber: 2074,
                        columnNumber: 11
                    }, this)
                ]
            }, void 0, true, {
                fileName: "[project]/src/app/courtroom/page.tsx",
                lineNumber: 1593,
                columnNumber: 9
            }, this),
            isFinishingProceeding && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                role: "status",
                "aria-live": "polite",
                className: "fixed inset-0 z-[100] flex items-center justify-center bg-background/90 px-4 backdrop-blur-sm",
                children: /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                    className: "w-full max-w-md rounded-2xl border border-border bg-card p-8 text-center shadow-2xl",
                    children: [
                        /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                            className: "mx-auto mb-5 flex h-16 w-16 items-center justify-center rounded-2xl bg-primary/10 text-primary",
                            children: /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$scale$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__Scale$3e$__["Scale"], {
                                className: "h-8 w-8 animate-pulse"
                            }, void 0, false, {
                                fileName: "[project]/src/app/courtroom/page.tsx",
                                lineNumber: 2209,
                                columnNumber: 15
                            }, this)
                        }, void 0, false, {
                            fileName: "[project]/src/app/courtroom/page.tsx",
                            lineNumber: 2208,
                            columnNumber: 13
                        }, this),
                        /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("h2", {
                            className: "font-serif text-xl font-bold text-foreground",
                            children: "Reviewing your proceeding"
                        }, void 0, false, {
                            fileName: "[project]/src/app/courtroom/page.tsx",
                            lineNumber: 2211,
                            columnNumber: 13
                        }, this),
                        /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                            className: "mt-3 min-h-6 text-sm text-muted-foreground",
                            children: EVALUATION_LOADING_MESSAGE
                        }, void 0, false, {
                            fileName: "[project]/src/app/courtroom/page.tsx",
                            lineNumber: 2212,
                            columnNumber: 13
                        }, this),
                        /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$loader$2d$circle$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__Loader2$3e$__["Loader2"], {
                            className: "mx-auto mt-5 h-5 w-5 animate-spin text-primary",
                            "aria-hidden": "true"
                        }, void 0, false, {
                            fileName: "[project]/src/app/courtroom/page.tsx",
                            lineNumber: 2215,
                            columnNumber: 13
                        }, this),
                        /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                            className: "mt-4 text-xs text-muted-foreground",
                            children: "Your saved transcript is being assessed."
                        }, void 0, false, {
                            fileName: "[project]/src/app/courtroom/page.tsx",
                            lineNumber: 2216,
                            columnNumber: 13
                        }, this)
                    ]
                }, void 0, true, {
                    fileName: "[project]/src/app/courtroom/page.tsx",
                    lineNumber: 2207,
                    columnNumber: 11
                }, this)
            }, void 0, false, {
                fileName: "[project]/src/app/courtroom/page.tsx",
                lineNumber: 2202,
                columnNumber: 9
            }, this),
            !isFinishingProceeding && evaluationReportUnavailable && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                role: "dialog",
                "aria-modal": "true",
                "aria-labelledby": "evaluation-unavailable-title",
                className: "fixed inset-0 z-[100] flex items-center justify-center bg-background/90 px-4 backdrop-blur-sm",
                children: /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                    className: "w-full max-w-lg rounded-2xl border border-border bg-card p-6 shadow-2xl sm:p-8",
                    children: [
                        /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                            className: "mb-5 flex h-12 w-12 items-center justify-center rounded-xl bg-muted text-muted-foreground",
                            children: /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$scale$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__Scale$3e$__["Scale"], {
                                className: "h-6 w-6"
                            }, void 0, false, {
                                fileName: "[project]/src/app/courtroom/page.tsx",
                                lineNumber: 2230,
                                columnNumber: 15
                            }, this)
                        }, void 0, false, {
                            fileName: "[project]/src/app/courtroom/page.tsx",
                            lineNumber: 2229,
                            columnNumber: 13
                        }, this),
                        /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("h2", {
                            id: "evaluation-unavailable-title",
                            className: "font-serif text-xl font-bold text-foreground",
                            children: "Evaluation report unavailable"
                        }, void 0, false, {
                            fileName: "[project]/src/app/courtroom/page.tsx",
                            lineNumber: 2232,
                            columnNumber: 13
                        }, this),
                        /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                            className: "mt-2 text-sm leading-relaxed text-muted-foreground",
                            children: evaluationEligibilityBlocked ? `This hearing is not eligible for evaluation yet: ${evaluationFailureMessage} Continue the hearing, then try again.` : evaluationFailureMessage
                        }, void 0, false, {
                            fileName: "[project]/src/app/courtroom/page.tsx",
                            lineNumber: 2235,
                            columnNumber: 13
                        }, this),
                        /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                            className: "mt-6 flex flex-col-reverse gap-2 sm:flex-row sm:justify-end",
                            children: [
                                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$button$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Button"], {
                                    variant: "outline",
                                    onClick: ()=>setEvaluationReportUnavailable(false),
                                    children: evaluationEligibilityBlocked ? 'Continue Hearing' : 'Back to Courtroom'
                                }, void 0, false, {
                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                    lineNumber: 2241,
                                    columnNumber: 15
                                }, this),
                                !evaluationEligibilityBlocked && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$button$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Button"], {
                                    onClick: handleFinishProceeding,
                                    disabled: isCourtroomBusy,
                                    children: "Retry Evaluation"
                                }, void 0, false, {
                                    fileName: "[project]/src/app/courtroom/page.tsx",
                                    lineNumber: 2245,
                                    columnNumber: 17
                                }, this)
                            ]
                        }, void 0, true, {
                            fileName: "[project]/src/app/courtroom/page.tsx",
                            lineNumber: 2240,
                            columnNumber: 13
                        }, this)
                    ]
                }, void 0, true, {
                    fileName: "[project]/src/app/courtroom/page.tsx",
                    lineNumber: 2228,
                    columnNumber: 11
                }, this)
            }, void 0, false, {
                fileName: "[project]/src/app/courtroom/page.tsx",
                lineNumber: 2222,
                columnNumber: 9
            }, this),
            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$courtroom$2f$ObjectionModal$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["ObjectionModal"], {}, void 0, false, {
                fileName: "[project]/src/app/courtroom/page.tsx",
                lineNumber: 2255,
                columnNumber: 7
            }, this),
            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$legal$2f$EvidenceViewerModal$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["EvidenceViewerModal"], {}, void 0, false, {
                fileName: "[project]/src/app/courtroom/page.tsx",
                lineNumber: 2256,
                columnNumber: 7
            }, this),
            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$legal$2f$CaseFileModal$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["CaseFileModal"], {}, void 0, false, {
                fileName: "[project]/src/app/courtroom/page.tsx",
                lineNumber: 2257,
                columnNumber: 7
            }, this)
        ]
    }, void 0, true, {
        fileName: "[project]/src/app/courtroom/page.tsx",
        lineNumber: 1321,
        columnNumber: 5
    }, this);
}
}),
"[project]/src/app/courtroom/speech-input.mjs [app-ssr] (ecmascript)", ((__turbopack_context__) => {
"use strict";

/** @param {{SpeechRecognition?: unknown, webkitSpeechRecognition?: unknown}} [scope] */ __turbopack_context__.s([
    "appendRecognizedUtterance",
    ()=>appendRecognizedUtterance,
    "getSpeechRecognitionConstructor",
    ()=>getSpeechRecognitionConstructor,
    "recognitionUpdateFromEvent",
    ()=>recognitionUpdateFromEvent,
    "stopMediaStream",
    ()=>stopMediaStream
]);
function getSpeechRecognitionConstructor(scope = globalThis) {
    return scope.SpeechRecognition || scope.webkitSpeechRecognition || null;
}
function recognitionUpdateFromEvent(event) {
    const results = event?.results;
    if (!results) return {
        finalized: '',
        interim: ''
    };
    let finalized = '';
    let interim = '';
    const startIndex = Number.isInteger(event.resultIndex) ? event.resultIndex : 0;
    for(let index = startIndex; index < results.length; index += 1){
        const result = results[index];
        const transcript = result?.[0]?.transcript ?? '';
        if (result?.isFinal) finalized += transcript;
        else interim += transcript;
    }
    // Keep the browser's transcript byte-for-byte at the JavaScript string level.
    // In particular, do not trim, normalize whitespace, or rewrite punctuation.
    return {
        finalized,
        interim
    };
}
function appendRecognizedUtterance(current, finalized) {
    return `${current || ''}${finalized || ''}`;
}
function stopMediaStream(stream) {
    stream?.getTracks?.().forEach((track)=>track.stop());
}
}),
"[project]/src/components/courtroom/ObjectionModal.tsx [app-ssr] (ecmascript)", ((__turbopack_context__) => {
"use strict";

__turbopack_context__.s([
    "ObjectionModal",
    ()=>ObjectionModal
]);
var __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[project]/node_modules/next/dist/server/route-modules/app-page/vendored/ssr/react-jsx-dev-runtime.js [app-ssr] (ecmascript)");
var __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[project]/node_modules/next/dist/server/route-modules/app-page/vendored/ssr/react.js [app-ssr] (ecmascript)");
var __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$lib$2f$store$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[project]/src/lib/store.ts [app-ssr] (ecmascript)");
var __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$lib$2f$runtime$2d$mode$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[project]/src/lib/runtime-mode.ts [app-ssr] (ecmascript)");
var __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$dialog$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[project]/src/components/ui/dialog.tsx [app-ssr] (ecmascript)");
var __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$button$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[project]/src/components/ui/button.tsx [app-ssr] (ecmascript)");
var __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$badge$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[project]/src/components/ui/badge.tsx [app-ssr] (ecmascript)");
var __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$textarea$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[project]/src/components/ui/textarea.tsx [app-ssr] (ecmascript)");
var __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$label$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[project]/src/components/ui/label.tsx [app-ssr] (ecmascript)");
var __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$triangle$2d$alert$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__AlertTriangle$3e$__ = __turbopack_context__.i("[project]/node_modules/lucide-react/dist/esm/icons/triangle-alert.mjs [app-ssr] (ecmascript) <export default as AlertTriangle>");
var __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$gavel$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__Gavel$3e$__ = __turbopack_context__.i("[project]/node_modules/lucide-react/dist/esm/icons/gavel.mjs [app-ssr] (ecmascript) <export default as Gavel>");
var __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$loader$2d$circle$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__Loader2$3e$__ = __turbopack_context__.i("[project]/node_modules/lucide-react/dist/esm/icons/loader-circle.mjs [app-ssr] (ecmascript) <export default as Loader2>");
var __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$sonner$2f$dist$2f$index$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[project]/node_modules/sonner/dist/index.mjs [app-ssr] (ecmascript)");
var __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$index$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$locals$3e$__ = __turbopack_context__.i("[project]/src/services/index.ts [app-ssr] (ecmascript) <locals>");
var __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$index$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$locals$3e$__ = __turbopack_context__.i("[project]/src/services/http/index.ts [app-ssr] (ecmascript) <locals>");
var __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$courtroom$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[project]/src/services/http/courtroom.ts [app-ssr] (ecmascript)");
var __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$client$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[project]/src/services/http/client.ts [app-ssr] (ecmascript)");
var __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$lib$2f$audio$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[project]/src/lib/audio.ts [app-ssr] (ecmascript)");
'use client';
;
;
;
;
;
;
;
;
;
;
;
;
;
;
const OBJECTION_TYPES = [
    {
        code: 'leading',
        type: 'Leading the Witness',
        rule: 'CPR Part 32 / Common Law Evidence',
        description: 'Opposing counsel is putting answers directly into the witness’s mouth during direct examination.'
    },
    {
        code: 'hearsay',
        type: 'Hearsay',
        rule: 'Civil Evidence Act 1995',
        description: 'The witness is relaying an out-of-court statement without establishing statutory exception or notice.'
    },
    {
        code: 'relevance',
        type: 'Relevance',
        rule: 'CPR Rule 32.1',
        description: 'The line of questioning has no bearing on the contractual breach or mitigation in dispute.'
    },
    {
        code: 'speculation',
        type: 'Speculation',
        rule: 'Opinion Evidence Rule',
        description: 'The witness is being asked to guess or offer opinion testimony outside their personal knowledge.'
    },
    {
        code: 'lack_of_foundation',
        type: 'Lack of Foundation',
        rule: 'Authentication & Personal Knowledge',
        description: 'Counsel has not established a factual foundation or personal knowledge before questioning on this point.'
    },
    {
        code: 'argumentative',
        type: 'Argumentative / Badgering',
        rule: 'Advocacy Ethics',
        description: 'Counsel is arguing legal conclusions with the witness rather than eliciting factual evidence.'
    },
    {
        code: 'other',
        type: 'Other Procedural Objection',
        rule: 'Courtroom Procedure',
        description: 'Another procedural or evidentiary objection with specific grounds stated below.'
    }
];
function ObjectionModal() {
    const { isObjectionModalOpen, closeObjectionModal, addTranscriptEntry, addRecordedObjection, setRecentRuling, setActiveSpeaker, speechSynthesisEnabled, isGuestMode, activeSession, guestSession, liveTranscript, currentUser, selectedRole } = (0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$lib$2f$store$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useAppStore"])();
    const [selectedType, setSelectedType] = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useState"])(OBJECTION_TYPES[0].type);
    const [grounds, setGrounds] = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useState"])('');
    const [isSubmitting, setIsSubmitting] = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useState"])(false);
    const [submitError, setSubmitError] = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useState"])(null);
    const isRealSession = isGuestMode || !__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$lib$2f$runtime$2d$mode$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["IS_MOCK_MODE"];
    const activeBackendSessionId = activeSession?.id || guestSession?.id || null;
    const selectedOption = OBJECTION_TYPES.find((o)=>o.type === selectedType) || OBJECTION_TYPES[0];
    const handleSubmit = async (e)=>{
        e.preventDefault();
        if (isSubmitting) return;
        if (isRealSession) {
            const trimmedGrounds = grounds.trim();
            if (!trimmedGrounds) {
                setSubmitError('Please provide the legal grounds supporting your objection.');
                return;
            }
            const token = (0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$client$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["getAuthToken"])();
            if (!activeBackendSessionId || !token) {
                const msg = !token ? 'Your session token is missing or expired. Please restart your guest session.' : 'No active backend session found.';
                setSubmitError(msg);
                __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$sonner$2f$dist$2f$index$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["toast"].error(msg);
                return;
            }
            // Find the latest persisted numeric turn ID from the transcript if available
            const persistedTurns = liveTranscript.filter((entry)=>/^\d+$/.test(entry.id));
            const latestTurn = persistedTurns[persistedTurns.length - 1];
            const turnIdToSend = latestTurn ? Number(latestTurn.id) : undefined;
            setIsSubmitting(true);
            setSubmitError(null);
            try {
                const recorded = await __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$courtroom$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["httpCourtroomService"].submitObjection(activeBackendSessionId, selectedOption.code, trimmedGrounds, turnIdToSend);
                try {
                    const evaluated = await __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$http$2f$courtroom$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["httpCourtroomService"].evaluateObjection(activeBackendSessionId, recorded.objectionId || recorded.id);
                    const finalRuling = {
                        ...recorded,
                        ruling: evaluated.ruling,
                        reasoning: evaluated.reasoning || recorded.reasoning
                    };
                    addRecordedObjection(finalRuling);
                    setRecentRuling(finalRuling);
                    setActiveSpeaker('part-judge');
                    addTranscriptEntry({
                        id: `judge-ruling-${evaluated.judge_turn_id}`,
                        speakerId: 'part-judge',
                        speakerName: 'Presiding Judge',
                        speakerRole: 'Presiding Judge',
                        text: evaluated.judge_spoken_text,
                        timestamp: new Date().toLocaleTimeString([], {
                            hour: '2-digit',
                            minute: '2-digit',
                            second: '2-digit'
                        }),
                        isKeyMoment: true
                    });
                    setGrounds('');
                    closeObjectionModal();
                    __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$sonner$2f$dist$2f$index$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["toast"].success(`Objection ${evaluated.ruling.toUpperCase()} by Presiding Judge.`);
                } catch (evalErr) {
                    // Objection was persisted as pending, even if Judge evaluation failed
                    addRecordedObjection(recorded);
                    setRecentRuling(recorded);
                    setGrounds('');
                    closeObjectionModal();
                    const evalMsg = evalErr instanceof Error ? evalErr.message : 'Judicial ruling timed out; objection saved as pending.';
                    __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$sonner$2f$dist$2f$index$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["toast"].warning(`Objection recorded as pending, but ruling failed: ${evalMsg}`);
                }
            } catch (err) {
                const rawMsg = err instanceof Error ? err.message : 'Failed to record objection.';
                let friendlyMsg = rawMsg;
                if (rawMsg.includes('HTTP 401')) {
                    friendlyMsg = 'Authentication expired or invalid. Please restart your session.';
                } else if (rawMsg.includes('HTTP 403') || rawMsg.includes('HTTP 404')) {
                    friendlyMsg = 'Session not found or not authorized for your current token.';
                } else if (rawMsg.includes('HTTP 409')) {
                    const lower = rawMsg.toLowerCase();
                    if (lower.includes('pending') || lower.includes('awaiting') || lower.includes('already')) {
                        friendlyMsg = 'An objection is already awaiting a judicial ruling in this session.';
                    } else {
                        friendlyMsg = 'This trial session is already completed and cannot accept objections.';
                    }
                } else if (rawMsg.includes('HTTP 422')) {
                    friendlyMsg = rawMsg.toLowerCase().includes('no turns exist') ? 'Submit at least one courtroom turn to the record before raising an objection.' : 'Invalid objection details or target turn.';
                }
                setSubmitError(friendlyMsg);
                __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$sonner$2f$dist$2f$index$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["toast"].error(friendlyMsg);
            } finally{
                setIsSubmitting(false);
            }
            return;
        }
        // Non-guest demo flow: preserve existing mock behavior
        setIsSubmitting(true);
        const judgeName = 'The Hon. Justice Robert Vance';
        const judgeShort = 'Justice Vance';
        const objectionText = `Objection, My Lord. Grounds: ${selectedType}. ${grounds ? grounds : 'Counsel’s question is improper at this stage.'}`;
        addTranscriptEntry({
            id: `obj-tr-${Date.now()}`,
            speakerId: 'part-student',
            speakerName: currentUser?.fullName || 'Alex Morgan',
            speakerRole: selectedRole === 'defendant_counsel' ? 'Defendant Counsel (You)' : 'Claimant Counsel (You)',
            text: objectionText,
            timestamp: new Date().toLocaleTimeString([], {
                hour: '2-digit',
                minute: '2-digit',
                second: '2-digit'
            }),
            isKeyMoment: true
        });
        closeObjectionModal();
        __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$sonner$2f$dist$2f$index$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["toast"].info('Objection submitted to the Bench...');
        setTimeout(async ()=>{
            const ruling = await __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$services$2f$index$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$locals$3e$__["courtroomService"].submitObjection('sess-1', selectedType, grounds);
            setRecentRuling(ruling);
            setActiveSpeaker('part-judge');
            const judgeRulingText = ruling.ruling === 'sustained' ? `Objection sustained. ${ruling.reasoning}` : `Objection overruled. ${ruling.reasoning}`;
            addTranscriptEntry({
                id: `ruling-tr-${Date.now()}`,
                speakerId: 'part-judge',
                speakerName: judgeName,
                speakerRole: 'Presiding Judge',
                text: judgeRulingText,
                timestamp: new Date().toLocaleTimeString([], {
                    hour: '2-digit',
                    minute: '2-digit',
                    second: '2-digit'
                }),
                isKeyMoment: true
            });
            if (speechSynthesisEnabled) {
                __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$lib$2f$audio$2e$ts__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["speechService"].speak(judgeRulingText, 'judge', ()=>{
                    setActiveSpeaker('part-judge');
                }, ()=>{
                    setActiveSpeaker('part-opp-counsel');
                });
            }
            if (ruling.ruling === 'sustained') {
                __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$sonner$2f$dist$2f$index$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["toast"].success(`Objection Sustained by ${judgeShort}`);
            } else {
                __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$sonner$2f$dist$2f$index$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["toast"].warning(`Objection Overruled by ${judgeShort}`);
            }
            setIsSubmitting(false);
        }, 1000);
    };
    return /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$dialog$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Dialog"], {
        open: isObjectionModalOpen,
        onOpenChange: (open)=>!open && closeObjectionModal(),
        children: /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$dialog$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["DialogContent"], {
            className: "sm:max-w-[540px] p-6 border-border",
            children: [
                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$dialog$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["DialogHeader"], {
                    className: "space-y-1 pb-2 border-b border-border",
                    children: [
                        /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                            className: "flex items-center gap-2",
                            children: [
                                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                    className: "w-8 h-8 rounded-lg bg-destructive/10 text-destructive flex items-center justify-center",
                                    children: /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$gavel$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__Gavel$3e$__["Gavel"], {
                                        className: "w-4 h-4"
                                    }, void 0, false, {
                                        fileName: "[project]/src/components/courtroom/ObjectionModal.tsx",
                                        lineNumber: 265,
                                        columnNumber: 15
                                    }, this)
                                }, void 0, false, {
                                    fileName: "[project]/src/components/courtroom/ObjectionModal.tsx",
                                    lineNumber: 264,
                                    columnNumber: 13
                                }, this),
                                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$dialog$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["DialogTitle"], {
                                    className: "text-lg font-serif font-bold text-foreground",
                                    children: "Raise Evidentiary Objection"
                                }, void 0, false, {
                                    fileName: "[project]/src/components/courtroom/ObjectionModal.tsx",
                                    lineNumber: 267,
                                    columnNumber: 13
                                }, this)
                            ]
                        }, void 0, true, {
                            fileName: "[project]/src/components/courtroom/ObjectionModal.tsx",
                            lineNumber: 263,
                            columnNumber: 11
                        }, this),
                        /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$dialog$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["DialogDescription"], {
                            className: "text-xs text-muted-foreground",
                            children: "Intervene before the Judge to challenge improper questions, inadmissible hearsay, or procedural violations."
                        }, void 0, false, {
                            fileName: "[project]/src/components/courtroom/ObjectionModal.tsx",
                            lineNumber: 271,
                            columnNumber: 11
                        }, this)
                    ]
                }, void 0, true, {
                    fileName: "[project]/src/components/courtroom/ObjectionModal.tsx",
                    lineNumber: 262,
                    columnNumber: 9
                }, this),
                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("form", {
                    onSubmit: handleSubmit,
                    className: "space-y-4 py-2",
                    children: [
                        /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                            className: "space-y-2",
                            children: [
                                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$label$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Label"], {
                                    className: "text-xs font-semibold text-foreground",
                                    children: "Objection Grounds"
                                }, void 0, false, {
                                    fileName: "[project]/src/components/courtroom/ObjectionModal.tsx",
                                    lineNumber: 278,
                                    columnNumber: 13
                                }, this),
                                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                    className: "space-y-2",
                                    children: OBJECTION_TYPES.map((obj)=>/*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("button", {
                                            type: "button",
                                            onClick: ()=>setSelectedType(obj.type),
                                            className: `w-full p-2.5 rounded-lg border text-left text-xs transition-all ${selectedType === obj.type ? 'border-primary bg-primary/5 ring-1 ring-primary' : 'border-border hover:bg-muted/50'}`,
                                            children: [
                                                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                                    className: "flex items-center justify-between",
                                                    children: [
                                                        /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("span", {
                                                            className: "font-semibold text-foreground",
                                                            children: obj.type
                                                        }, void 0, false, {
                                                            fileName: "[project]/src/components/courtroom/ObjectionModal.tsx",
                                                            lineNumber: 292,
                                                            columnNumber: 21
                                                        }, this),
                                                        /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$badge$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Badge"], {
                                                            variant: "outline",
                                                            className: "text-[9px] font-mono",
                                                            children: obj.rule
                                                        }, void 0, false, {
                                                            fileName: "[project]/src/components/courtroom/ObjectionModal.tsx",
                                                            lineNumber: 293,
                                                            columnNumber: 21
                                                        }, this)
                                                    ]
                                                }, void 0, true, {
                                                    fileName: "[project]/src/components/courtroom/ObjectionModal.tsx",
                                                    lineNumber: 291,
                                                    columnNumber: 19
                                                }, this),
                                                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                                    className: "text-[11px] text-muted-foreground mt-0.5",
                                                    children: obj.description
                                                }, void 0, false, {
                                                    fileName: "[project]/src/components/courtroom/ObjectionModal.tsx",
                                                    lineNumber: 295,
                                                    columnNumber: 19
                                                }, this)
                                            ]
                                        }, obj.type, true, {
                                            fileName: "[project]/src/components/courtroom/ObjectionModal.tsx",
                                            lineNumber: 281,
                                            columnNumber: 17
                                        }, this))
                                }, void 0, false, {
                                    fileName: "[project]/src/components/courtroom/ObjectionModal.tsx",
                                    lineNumber: 279,
                                    columnNumber: 13
                                }, this)
                            ]
                        }, void 0, true, {
                            fileName: "[project]/src/components/courtroom/ObjectionModal.tsx",
                            lineNumber: 277,
                            columnNumber: 11
                        }, this),
                        /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                            className: "space-y-1.5",
                            children: [
                                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$label$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Label"], {
                                    htmlFor: "grounds-note",
                                    className: "text-xs font-semibold text-foreground",
                                    children: [
                                        "Submissions in Support ",
                                        isRealSession ? '(Required)' : '(Optional)'
                                    ]
                                }, void 0, true, {
                                    fileName: "[project]/src/components/courtroom/ObjectionModal.tsx",
                                    lineNumber: 302,
                                    columnNumber: 13
                                }, this),
                                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$textarea$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Textarea"], {
                                    id: "grounds-note",
                                    value: grounds,
                                    onChange: (e)=>{
                                        setGrounds(e.target.value);
                                        if (submitError) setSubmitError(null);
                                    },
                                    disabled: isSubmitting,
                                    placeholder: "State the evidentiary basis for your objection...",
                                    className: "text-xs h-18 resize-none"
                                }, void 0, false, {
                                    fileName: "[project]/src/components/courtroom/ObjectionModal.tsx",
                                    lineNumber: 305,
                                    columnNumber: 13
                                }, this)
                            ]
                        }, void 0, true, {
                            fileName: "[project]/src/components/courtroom/ObjectionModal.tsx",
                            lineNumber: 301,
                            columnNumber: 11
                        }, this),
                        submitError && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                            className: "flex items-center gap-2 p-2.5 rounded-lg border border-destructive/40 bg-destructive/10 text-destructive text-[11px]",
                            children: [
                                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$triangle$2d$alert$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__AlertTriangle$3e$__["AlertTriangle"], {
                                    className: "w-3.5 h-3.5 shrink-0"
                                }, void 0, false, {
                                    fileName: "[project]/src/components/courtroom/ObjectionModal.tsx",
                                    lineNumber: 320,
                                    columnNumber: 15
                                }, this),
                                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("span", {
                                    children: submitError
                                }, void 0, false, {
                                    fileName: "[project]/src/components/courtroom/ObjectionModal.tsx",
                                    lineNumber: 321,
                                    columnNumber: 15
                                }, this)
                            ]
                        }, void 0, true, {
                            fileName: "[project]/src/components/courtroom/ObjectionModal.tsx",
                            lineNumber: 319,
                            columnNumber: 13
                        }, this),
                        /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$dialog$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["DialogFooter"], {
                            className: "flex items-center justify-between sm:justify-between border-t border-border pt-4",
                            children: [
                                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$button$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Button"], {
                                    type: "button",
                                    variant: "ghost",
                                    size: "sm",
                                    onClick: ()=>{
                                        setSubmitError(null);
                                        closeObjectionModal();
                                    },
                                    disabled: isSubmitting,
                                    className: "text-xs",
                                    children: "Withdraw"
                                }, void 0, false, {
                                    fileName: "[project]/src/components/courtroom/ObjectionModal.tsx",
                                    lineNumber: 326,
                                    columnNumber: 13
                                }, this),
                                /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$button$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Button"], {
                                    type: "submit",
                                    size: "sm",
                                    disabled: isSubmitting,
                                    className: "text-xs gap-2 bg-destructive hover:bg-destructive/90 text-destructive-foreground font-semibold",
                                    children: [
                                        isSubmitting ? /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$loader$2d$circle$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__Loader2$3e$__["Loader2"], {
                                            className: "w-3.5 h-3.5 animate-spin"
                                        }, void 0, false, {
                                            fileName: "[project]/src/components/courtroom/ObjectionModal.tsx",
                                            lineNumber: 335,
                                            columnNumber: 31
                                        }, this) : /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$gavel$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__Gavel$3e$__["Gavel"], {
                                            className: "w-3.5 h-3.5"
                                        }, void 0, false, {
                                            fileName: "[project]/src/components/courtroom/ObjectionModal.tsx",
                                            lineNumber: 335,
                                            columnNumber: 82
                                        }, this),
                                        /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("span", {
                                            children: isSubmitting ? 'Recording…' : 'Submit Objection to Bench'
                                        }, void 0, false, {
                                            fileName: "[project]/src/components/courtroom/ObjectionModal.tsx",
                                            lineNumber: 336,
                                            columnNumber: 15
                                        }, this)
                                    ]
                                }, void 0, true, {
                                    fileName: "[project]/src/components/courtroom/ObjectionModal.tsx",
                                    lineNumber: 329,
                                    columnNumber: 13
                                }, this)
                            ]
                        }, void 0, true, {
                            fileName: "[project]/src/components/courtroom/ObjectionModal.tsx",
                            lineNumber: 325,
                            columnNumber: 11
                        }, this)
                    ]
                }, void 0, true, {
                    fileName: "[project]/src/components/courtroom/ObjectionModal.tsx",
                    lineNumber: 276,
                    columnNumber: 9
                }, this)
            ]
        }, void 0, true, {
            fileName: "[project]/src/components/courtroom/ObjectionModal.tsx",
            lineNumber: 261,
            columnNumber: 7
        }, this)
    }, void 0, false, {
        fileName: "[project]/src/components/courtroom/ObjectionModal.tsx",
        lineNumber: 260,
        columnNumber: 5
    }, this);
}
}),
"[project]/src/components/courtroom/PresentationAnalysis.tsx [app-ssr] (ecmascript)", ((__turbopack_context__) => {
"use strict";

__turbopack_context__.s([
    "PresentationAnalysis",
    ()=>PresentationAnalysis
]);
var __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$build$2f$webpack$2f$loaders$2f$next$2d$flight$2d$loader$2f$track$2d$dynamic$2d$import$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[project]/node_modules/next/dist/build/webpack/loaders/next-flight-loader/track-dynamic-import.js [app-ssr] (ecmascript)");
var __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[project]/node_modules/next/dist/server/route-modules/app-page/vendored/ssr/react-jsx-dev-runtime.js [app-ssr] (ecmascript)");
var __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[project]/node_modules/next/dist/server/route-modules/app-page/vendored/ssr/react.js [app-ssr] (ecmascript)");
var __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$camera$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__Camera$3e$__ = __turbopack_context__.i("[project]/node_modules/lucide-react/dist/esm/icons/camera.mjs [app-ssr] (ecmascript) <export default as Camera>");
var __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$camera$2d$off$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__CameraOff$3e$__ = __turbopack_context__.i("[project]/node_modules/lucide-react/dist/esm/icons/camera-off.mjs [app-ssr] (ecmascript) <export default as CameraOff>");
var __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$chevron$2d$down$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__ChevronDown$3e$__ = __turbopack_context__.i("[project]/node_modules/lucide-react/dist/esm/icons/chevron-down.mjs [app-ssr] (ecmascript) <export default as ChevronDown>");
var __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$chevron$2d$up$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__ChevronUp$3e$__ = __turbopack_context__.i("[project]/node_modules/lucide-react/dist/esm/icons/chevron-up.mjs [app-ssr] (ecmascript) <export default as ChevronUp>");
var __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$loader$2d$circle$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__Loader2$3e$__ = __turbopack_context__.i("[project]/node_modules/lucide-react/dist/esm/icons/loader-circle.mjs [app-ssr] (ecmascript) <export default as Loader2>");
var __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$button$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[project]/src/components/ui/button.tsx [app-ssr] (ecmascript)");
var __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$badge$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[project]/src/components/ui/badge.tsx [app-ssr] (ecmascript)");
var __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$courtroom$2f$mediapipe$2d$logging$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[project]/src/components/courtroom/mediapipe-logging.mjs [app-ssr] (ecmascript)");
var __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$courtroom$2f$presentation$2d$camera$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[project]/src/components/courtroom/presentation-camera.mjs [app-ssr] (ecmascript)");
var __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$courtroom$2f$presentation$2d$analysis$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[project]/src/components/courtroom/presentation-analysis.mjs [app-ssr] (ecmascript)");
'use client';
;
;
;
;
;
;
;
;
;
const SAMPLE_INTERVAL_MS = 200;
function storageAggregate(aggregate) {
    const counts = {
        ...aggregate
    };
    delete counts.lastSampleAt;
    delete counts.previousCenter;
    return counts;
}
function readAggregate(sessionId) {
    const empty = (0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$courtroom$2f$presentation$2d$analysis$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["createPresentationAggregate"])();
    try {
        const raw = window.localStorage.getItem((0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$courtroom$2f$presentation$2d$analysis$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["presentationStorageKey"])(sessionId));
        if (!raw) return empty;
        const value = JSON.parse(raw);
        const numericKeys = [
            'sampleCount',
            'faceVisibleCount',
            'forwardFacingCount',
            'forwardFacingSamples',
            'framedCount',
            'framedSamples',
            'alignedCount',
            'alignedSamples',
            'uprightCount',
            'uprightSamples',
            'stableCount',
            'stableSamples',
            'trackingMilliseconds'
        ];
        if (numericKeys.some((key)=>typeof value[key] !== 'number' || !Number.isFinite(value[key]))) return empty;
        return {
            ...empty,
            ...value,
            lastSampleAt: null,
            previousCenter: null
        };
    } catch  {
        return empty;
    }
}
function observationLabel(value, yes, no) {
    return value === null ? 'Insufficient visibility' : value ? yes : no;
}
function PresentationAnalysis({ sessionId }) {
    const videoRef = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useRef"])(null);
    const canvasRef = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useRef"])(null);
    const streamRef = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useRef"])(null);
    const frameRef = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useRef"])(null);
    const faceRef = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useRef"])(null);
    const poseRef = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useRef"])(null);
    const loadRef = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useRef"])(null);
    const mountedRef = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useRef"])(true);
    const activeRef = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useRef"])(false);
    const startGateRef = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useRef"])((0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$courtroom$2f$presentation$2d$camera$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["createCameraStartGate"])());
    const aggregateRef = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useRef"])((0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$courtroom$2f$presentation$2d$analysis$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["createPresentationAggregate"])());
    const smoothRef = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useRef"])([]);
    const [cameraState, setCameraState] = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useState"])('off');
    const [cameraError, setCameraError] = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useState"])(null);
    const [landmarkState, setLandmarkState] = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useState"])('waiting');
    const [isExpanded, setIsExpanded] = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useState"])(false);
    const [showOverlay, setShowOverlay] = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useState"])(false);
    const [summary, setSummary] = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useState"])(null);
    const [live, setLive] = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useState"])(null);
    (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useEffect"])(()=>{
        aggregateRef.current = readAggregate(sessionId);
        setSummary((0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$courtroom$2f$presentation$2d$analysis$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["buildPresentationSummary"])(aggregateRef.current, sessionId));
    }, [
        sessionId
    ]);
    const persistAggregate = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useCallback"])(()=>{
        const nextSummary = (0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$courtroom$2f$presentation$2d$analysis$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["buildPresentationSummary"])(aggregateRef.current, sessionId);
        try {
            window.localStorage.setItem((0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$courtroom$2f$presentation$2d$analysis$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["presentationStorageKey"])(sessionId), JSON.stringify(storageAggregate(aggregateRef.current)));
        } catch  {
        // Camera analysis remains available in memory if browser storage is disabled.
        }
        if (mountedRef.current) setSummary(nextSummary);
    }, [
        sessionId
    ]);
    const closeLandmarkers = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useCallback"])(()=>{
        faceRef.current?.close();
        poseRef.current?.close();
        faceRef.current = null;
        poseRef.current = null;
        loadRef.current = null;
    }, []);
    const stopCamera = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useCallback"])((save = true)=>{
        activeRef.current = false;
        if (frameRef.current !== null) cancelAnimationFrame(frameRef.current);
        frameRef.current = null;
        for (const track of streamRef.current?.getTracks() ?? [])track.stop();
        streamRef.current = null;
        if (videoRef.current) videoRef.current.srcObject = null;
        closeLandmarkers();
        setLive(null);
        setLandmarkState('waiting');
        const canvas = canvasRef.current;
        if (canvas) canvas.getContext('2d')?.clearRect(0, 0, canvas.width, canvas.height);
        aggregateRef.current = {
            ...aggregateRef.current,
            lastSampleAt: null,
            previousCenter: null
        };
        setCameraState((current)=>current === 'error' ? 'error' : 'off');
        if (save) persistAggregate();
    }, [
        closeLandmarkers,
        persistAggregate
    ]);
    const loadLandmarkers = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useCallback"])(async ()=>{
        if (faceRef.current && poseRef.current) return;
        if (!loadRef.current) {
            loadRef.current = (async ()=>{
                await (0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$courtroom$2f$mediapipe$2d$logging$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["withTFLiteInfoFilteredAsync"])(async ()=>{
                    const { FilesetResolver, FaceLandmarker, PoseLandmarker } = await /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$build$2f$webpack$2f$loaders$2f$next$2d$flight$2d$loader$2f$track$2d$dynamic$2d$import$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["trackDynamicImport"])(__turbopack_context__.A("[project]/node_modules/@mediapipe/tasks-vision/vision_bundle.mjs [app-ssr] (ecmascript, async loader)"));
                    const vision = await FilesetResolver.forVisionTasks('/mediapipe/wasm');
                    const face = await FaceLandmarker.createFromOptions(vision, {
                        baseOptions: {
                            modelAssetPath: '/mediapipe/models/face_landmarker.task'
                        },
                        runningMode: 'VIDEO',
                        numFaces: 1,
                        outputFaceBlendshapes: false,
                        outputFacialTransformationMatrixes: false
                    });
                    try {
                        const pose = await PoseLandmarker.createFromOptions(vision, {
                            baseOptions: {
                                modelAssetPath: '/mediapipe/models/pose_landmarker_lite.task'
                            },
                            runningMode: 'VIDEO',
                            numPoses: 1
                        });
                        faceRef.current = face;
                        poseRef.current = pose;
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
    const drawOverlay = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useCallback"])((facePoints, posePoints)=>{
        const canvas = canvasRef.current;
        const video = videoRef.current;
        if (!canvas || !video || video.videoWidth === 0 || video.videoHeight === 0) return;
        const box = canvas.getBoundingClientRect();
        if (!box.width || !box.height) return;
        const dpr = window.devicePixelRatio || 1;
        const width = Math.round(box.width * dpr);
        const height = Math.round(box.height * dpr);
        if (canvas.width !== width || canvas.height !== height) {
            canvas.width = width;
            canvas.height = height;
        }
        const context = canvas.getContext('2d');
        if (!context) return;
        context.setTransform(dpr, 0, 0, dpr, 0, 0);
        context.clearRect(0, 0, canvas.width, canvas.height);
        if (!showOverlay) return;
        const scale = Math.max(box.width / video.videoWidth, box.height / video.videoHeight);
        const offsetX = (box.width - video.videoWidth * scale) / 2;
        const offsetY = (box.height - video.videoHeight * scale) / 2;
        const px = (x)=>offsetX + x * video.videoWidth * scale;
        const py = (y)=>offsetY + y * video.videoHeight * scale;
        context.fillStyle = '#35d39a';
        context.strokeStyle = '#35d39a';
        context.lineWidth = Math.max(2, box.width / 320);
        if (facePoints) {
            for(let index = 0; index < facePoints.length; index += 16){
                const point = facePoints[index];
                context.beginPath();
                context.arc(px(point.x), py(point.y), Math.max(1.5, box.width / 360), 0, Math.PI * 2);
                context.fill();
            }
        }
        if (posePoints) {
            const links = [
                [
                    11,
                    12
                ],
                [
                    11,
                    13
                ],
                [
                    13,
                    15
                ],
                [
                    12,
                    14
                ],
                [
                    14,
                    16
                ],
                [
                    11,
                    23
                ],
                [
                    12,
                    24
                ],
                [
                    23,
                    24
                ]
            ];
            for (const [from, to] of links){
                const a = posePoints[from];
                const b = posePoints[to];
                if (!a || !b) continue;
                context.beginPath();
                context.moveTo(px(a.x), py(a.y));
                context.lineTo(px(b.x), py(b.y));
                context.stroke();
            }
        }
    }, [
        showOverlay
    ]);
    const startCamera = (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useCallback"])(async ()=>{
        if (!startGateRef.current.acquire()) return;
        if (activeRef.current || cameraState === 'requesting' || cameraState === 'loading') {
            startGateRef.current.release();
            return;
        }
        setIsExpanded(true);
        setCameraError(null);
        setLive(null);
        setLandmarkState('waiting');
        if (!navigator.mediaDevices?.getUserMedia) {
            setCameraState('error');
            setCameraError('This browser does not support camera access. Courtroom participation can continue without webcam analysis.');
            startGateRef.current.release();
            return;
        }
        setCameraState('requesting');
        try {
            const stream = await navigator.mediaDevices.getUserMedia({
                audio: false,
                video: {
                    facingMode: 'user',
                    width: {
                        ideal: 640
                    },
                    height: {
                        ideal: 480
                    },
                    frameRate: {
                        ideal: 15,
                        max: 20
                    }
                }
            });
            if (!mountedRef.current) {
                for (const track of stream.getTracks())track.stop();
                return;
            }
            streamRef.current = stream;
            const video = videoRef.current;
            if (!video) throw new Error('The camera preview is unavailable.');
            video.srcObject = stream;
            await video.play();
            setCameraState('loading');
            await loadLandmarkers();
            if (!mountedRef.current) {
                for (const track of streamRef.current?.getTracks() ?? [])track.stop();
                streamRef.current = null;
                closeLandmarkers();
                return;
            }
            activeRef.current = true;
            setCameraState('active');
            let lastAnalysisAt = 0;
            let lastTimestamp = 0;
            const processFrame = (now)=>{
                if (!activeRef.current) return;
                const currentVideo = videoRef.current;
                if ((0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$courtroom$2f$presentation$2d$camera$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["isVideoFrameEligible"])(currentVideo, now, lastAnalysisAt, lastTimestamp, SAMPLE_INTERVAL_MS)) {
                    lastAnalysisAt = now;
                    lastTimestamp = currentVideo.currentTime;
                    try {
                        const timestamp = Math.max(now, (aggregateRef.current.lastSampleAt ?? 0) + 1);
                        const { faceResult, poseResult } = (0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$courtroom$2f$mediapipe$2d$logging$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["withTFLiteInfoFiltered"])(()=>({
                                faceResult: faceRef.current?.detectForVideo(currentVideo, timestamp),
                                poseResult: poseRef.current?.detectForVideo(currentVideo, timestamp)
                            }));
                        const facePoints = faceResult?.faceLandmarks?.[0];
                        const posePoints = poseResult?.landmarks?.[0];
                        const hasFace = Array.isArray(facePoints) && facePoints.length > 454;
                        const hasPose = Array.isArray(posePoints) && posePoints.length > 24;
                        setLandmarkState(hasFace && hasPose ? 'both' : hasFace ? 'face' : hasPose ? 'pose' : 'none');
                        const observation = (0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$courtroom$2f$presentation$2d$analysis$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["derivePresentationObservation"])(facePoints, posePoints, aggregateRef.current.previousCenter);
                        aggregateRef.current = (0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$courtroom$2f$presentation$2d$analysis$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["addPresentationSample"])(aggregateRef.current, observation, now);
                        const smoothed = (0, __TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$courtroom$2f$presentation$2d$analysis$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["smoothPresentationObservation"])(smoothRef.current, observation);
                        smoothRef.current = smoothed.window;
                        setLive(smoothed);
                        drawOverlay(facePoints, posePoints);
                    } catch  {
                        setCameraError('Landmark tracking stopped unexpectedly. Your courtroom session is unaffected.');
                        stopCamera();
                        setCameraState('error');
                        return;
                    }
                }
                frameRef.current = requestAnimationFrame(processFrame);
            };
            frameRef.current = requestAnimationFrame(processFrame);
        } catch (error) {
            for (const track of streamRef.current?.getTracks() ?? [])track.stop();
            streamRef.current = null;
            if (videoRef.current) videoRef.current.srcObject = null;
            closeLandmarkers();
            setLandmarkState('waiting');
            const name = error instanceof DOMException ? error.name : '';
            setCameraError(name === 'NotAllowedError' || name === 'PermissionDeniedError' ? 'Camera permission was denied. Allow camera access in browser settings, or continue without webcam analysis.' : name === 'NotFoundError' || name === 'DevicesNotFoundError' ? 'No camera is available. The courtroom remains usable without webcam analysis.' : error instanceof Error ? `Webcam analysis could not start: ${error.message}` : 'Webcam analysis could not start. The courtroom remains usable.');
            setCameraState('error');
        } finally{
            startingRef.current = false;
        }
    }, [
        cameraState,
        closeLandmarkers,
        drawOverlay,
        loadLandmarkers,
        stopCamera
    ]);
    (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["useEffect"])(()=>{
        mountedRef.current = true;
        const videoElement = videoRef.current;
        return ()=>{
            mountedRef.current = false;
            activeRef.current = false;
            if (frameRef.current !== null) cancelAnimationFrame(frameRef.current);
            for (const track of streamRef.current?.getTracks() ?? [])track.stop();
            streamRef.current = null;
            if (videoElement) videoElement.srcObject = null;
            persistAggregate();
            closeLandmarkers();
        };
    }, [
        closeLandmarkers,
        persistAggregate
    ]);
    const latestSummary = summary;
    const isBusy = cameraState === 'requesting' || cameraState === 'loading';
    return /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("section", {
        className: "w-full min-w-0 rounded-xl border border-border bg-card/70 p-3",
        "aria-label": "Optional presentation analysis",
        "data-testid": "presentation-analysis",
        children: [
            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                className: "flex flex-wrap items-center justify-between gap-2",
                children: [
                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                        children: [
                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("h2", {
                                className: "text-xs font-semibold text-foreground",
                                children: "Optional Presentation Analysis"
                            }, void 0, false, {
                                fileName: "[project]/src/components/courtroom/PresentationAnalysis.tsx",
                                lineNumber: 328,
                                columnNumber: 11
                            }, this),
                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                className: "mt-0.5 text-[10px] text-muted-foreground",
                                children: "On-device face and posture landmarks only. No video or landmark history is saved; this does not affect legal scoring."
                            }, void 0, false, {
                                fileName: "[project]/src/components/courtroom/PresentationAnalysis.tsx",
                                lineNumber: 329,
                                columnNumber: 11
                            }, this)
                        ]
                    }, void 0, true, {
                        fileName: "[project]/src/components/courtroom/PresentationAnalysis.tsx",
                        lineNumber: 327,
                        columnNumber: 9
                    }, this),
                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                        className: "flex flex-wrap items-center gap-2",
                        children: [
                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$badge$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Badge"], {
                                variant: cameraState === 'active' && [
                                    'both',
                                    'face',
                                    'pose'
                                ].includes(landmarkState) ? 'default' : 'outline',
                                className: "text-[9px]",
                                "aria-live": "polite",
                                children: cameraState === 'loading' ? 'Loading models' : cameraState === 'requesting' ? 'Requesting permission' : cameraState === 'error' ? 'Unavailable' : cameraState === 'off' ? 'Camera off' : landmarkState === 'waiting' ? 'Inference starting' : landmarkState === 'none' ? 'No landmarks detected' : landmarkState === 'both' ? 'Face and pose detected' : landmarkState === 'face' ? 'Face detected' : 'Pose detected'
                            }, void 0, false, {
                                fileName: "[project]/src/components/courtroom/PresentationAnalysis.tsx",
                                lineNumber: 332,
                                columnNumber: 11
                            }, this),
                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$button$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Button"], {
                                type: "button",
                                size: "sm",
                                variant: "ghost",
                                onClick: ()=>setIsExpanded((value)=>!value),
                                "aria-expanded": isExpanded,
                                "aria-controls": `presentation-analysis-content-${sessionId}`,
                                className: "h-8 text-[11px]",
                                children: [
                                    isExpanded ? /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$chevron$2d$up$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__ChevronUp$3e$__["ChevronUp"], {
                                        className: "mr-1.5 h-3.5 w-3.5"
                                    }, void 0, false, {
                                        fileName: "[project]/src/components/courtroom/PresentationAnalysis.tsx",
                                        lineNumber: 336,
                                        columnNumber: 27
                                    }, this) : /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$chevron$2d$down$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__ChevronDown$3e$__["ChevronDown"], {
                                        className: "mr-1.5 h-3.5 w-3.5"
                                    }, void 0, false, {
                                        fileName: "[project]/src/components/courtroom/PresentationAnalysis.tsx",
                                        lineNumber: 336,
                                        columnNumber: 74
                                    }, this),
                                    isExpanded ? 'Hide camera panel' : 'Camera & delivery'
                                ]
                            }, void 0, true, {
                                fileName: "[project]/src/components/courtroom/PresentationAnalysis.tsx",
                                lineNumber: 335,
                                columnNumber: 11
                            }, this),
                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$src$2f$components$2f$ui$2f$button$2e$tsx__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["Button"], {
                                type: "button",
                                size: "sm",
                                variant: cameraState === 'active' ? 'destructive' : 'outline',
                                onClick: cameraState === 'active' ? ()=>stopCamera() : ()=>void startCamera(),
                                disabled: isBusy,
                                className: "h-8 text-[11px]",
                                children: [
                                    isBusy ? /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$loader$2d$circle$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__Loader2$3e$__["Loader2"], {
                                        className: "mr-1.5 h-3.5 w-3.5 animate-spin"
                                    }, void 0, false, {
                                        fileName: "[project]/src/components/courtroom/PresentationAnalysis.tsx",
                                        lineNumber: 340,
                                        columnNumber: 23
                                    }, this) : cameraState === 'active' ? /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$camera$2d$off$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__CameraOff$3e$__["CameraOff"], {
                                        className: "mr-1.5 h-3.5 w-3.5"
                                    }, void 0, false, {
                                        fileName: "[project]/src/components/courtroom/PresentationAnalysis.tsx",
                                        lineNumber: 340,
                                        columnNumber: 108
                                    }, this) : /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])(__TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$lucide$2d$react$2f$dist$2f$esm$2f$icons$2f$camera$2e$mjs__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$export__default__as__Camera$3e$__["Camera"], {
                                        className: "mr-1.5 h-3.5 w-3.5"
                                    }, void 0, false, {
                                        fileName: "[project]/src/components/courtroom/PresentationAnalysis.tsx",
                                        lineNumber: 340,
                                        columnNumber: 155
                                    }, this),
                                    cameraState === 'active' ? 'Disable camera' : cameraState === 'error' ? 'Try camera again' : 'Enable camera'
                                ]
                            }, void 0, true, {
                                fileName: "[project]/src/components/courtroom/PresentationAnalysis.tsx",
                                lineNumber: 339,
                                columnNumber: 11
                            }, this)
                        ]
                    }, void 0, true, {
                        fileName: "[project]/src/components/courtroom/PresentationAnalysis.tsx",
                        lineNumber: 331,
                        columnNumber: 9
                    }, this)
                ]
            }, void 0, true, {
                fileName: "[project]/src/components/courtroom/PresentationAnalysis.tsx",
                lineNumber: 326,
                columnNumber: 7
            }, this),
            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                id: `presentation-analysis-content-${sessionId}`,
                hidden: !isExpanded,
                className: `${cameraState === 'off' || cameraState === 'error' ? 'hidden ' : ''}mt-3 grid min-w-0 gap-3`,
                children: [
                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                        className: "relative aspect-video overflow-hidden rounded-lg bg-slate-950",
                        children: [
                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("video", {
                                ref: videoRef,
                                muted: true,
                                playsInline: true,
                                autoPlay: true,
                                className: "absolute inset-0 h-full w-full scale-x-[-1] object-cover",
                                "aria-label": "Your live camera preview"
                            }, void 0, false, {
                                fileName: "[project]/src/components/courtroom/PresentationAnalysis.tsx",
                                lineNumber: 348,
                                columnNumber: 13
                            }, this),
                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("canvas", {
                                ref: canvasRef,
                                className: `pointer-events-none absolute inset-0 h-full w-full scale-x-[-1] ${showOverlay ? '' : 'hidden'}`,
                                "aria-hidden": "true"
                            }, void 0, false, {
                                fileName: "[project]/src/components/courtroom/PresentationAnalysis.tsx",
                                lineNumber: 349,
                                columnNumber: 13
                            }, this)
                        ]
                    }, void 0, true, {
                        fileName: "[project]/src/components/courtroom/PresentationAnalysis.tsx",
                        lineNumber: 347,
                        columnNumber: 11
                    }, this),
                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                        className: "space-y-2 text-[11px]",
                        children: [
                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("label", {
                                className: "flex items-center gap-2 text-muted-foreground",
                                children: [
                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("input", {
                                        type: "checkbox",
                                        checked: showOverlay,
                                        onChange: (event)=>setShowOverlay(event.target.checked)
                                    }, void 0, false, {
                                        fileName: "[project]/src/components/courtroom/PresentationAnalysis.tsx",
                                        lineNumber: 353,
                                        columnNumber: 15
                                    }, this),
                                    "Show face and upper-body landmark overlay"
                                ]
                            }, void 0, true, {
                                fileName: "[project]/src/components/courtroom/PresentationAnalysis.tsx",
                                lineNumber: 352,
                                columnNumber: 13
                            }, this),
                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("div", {
                                className: "grid grid-cols-1 gap-1.5 sm:grid-cols-2",
                                children: [
                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                        children: [
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("span", {
                                                className: "font-medium",
                                                children: "Face visibility:"
                                            }, void 0, false, {
                                                fileName: "[project]/src/components/courtroom/PresentationAnalysis.tsx",
                                                lineNumber: 357,
                                                columnNumber: 18
                                            }, this),
                                            " ",
                                            observationLabel(live?.faceVisible ?? null, 'Detected', 'Not detected')
                                        ]
                                    }, void 0, true, {
                                        fileName: "[project]/src/components/courtroom/PresentationAnalysis.tsx",
                                        lineNumber: 357,
                                        columnNumber: 15
                                    }, this),
                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                        children: [
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("span", {
                                                className: "font-medium",
                                                children: "Head orientation proxy:"
                                            }, void 0, false, {
                                                fileName: "[project]/src/components/courtroom/PresentationAnalysis.tsx",
                                                lineNumber: 358,
                                                columnNumber: 18
                                            }, this),
                                            " ",
                                            observationLabel(live?.approximatelyForwardFacing ?? null, 'Approximately toward camera', 'Turned away from camera')
                                        ]
                                    }, void 0, true, {
                                        fileName: "[project]/src/components/courtroom/PresentationAnalysis.tsx",
                                        lineNumber: 358,
                                        columnNumber: 15
                                    }, this),
                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                        children: [
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("span", {
                                                className: "font-medium",
                                                children: "Camera framing:"
                                            }, void 0, false, {
                                                fileName: "[project]/src/components/courtroom/PresentationAnalysis.tsx",
                                                lineNumber: 359,
                                                columnNumber: 18
                                            }, this),
                                            " ",
                                            observationLabel(live?.cameraFramed ?? null, 'Face and shoulders in frame', 'Adjust framing')
                                        ]
                                    }, void 0, true, {
                                        fileName: "[project]/src/components/courtroom/PresentationAnalysis.tsx",
                                        lineNumber: 359,
                                        columnNumber: 15
                                    }, this),
                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                        children: [
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("span", {
                                                className: "font-medium",
                                                children: "Shoulders:"
                                            }, void 0, false, {
                                                fileName: "[project]/src/components/courtroom/PresentationAnalysis.tsx",
                                                lineNumber: 360,
                                                columnNumber: 18
                                            }, this),
                                            " ",
                                            observationLabel(live?.shoulderAligned ?? null, 'Approximately level', 'Not level in this view')
                                        ]
                                    }, void 0, true, {
                                        fileName: "[project]/src/components/courtroom/PresentationAnalysis.tsx",
                                        lineNumber: 360,
                                        columnNumber: 15
                                    }, this),
                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                        children: [
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("span", {
                                                className: "font-medium",
                                                children: "Upper-body posture proxy:"
                                            }, void 0, false, {
                                                fileName: "[project]/src/components/courtroom/PresentationAnalysis.tsx",
                                                lineNumber: 361,
                                                columnNumber: 18
                                            }, this),
                                            " ",
                                            observationLabel(live?.upright ?? null, 'Approximately upright', 'Leaning in this view')
                                        ]
                                    }, void 0, true, {
                                        fileName: "[project]/src/components/courtroom/PresentationAnalysis.tsx",
                                        lineNumber: 361,
                                        columnNumber: 15
                                    }, this),
                                    /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                        children: [
                                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("span", {
                                                className: "font-medium",
                                                children: "Movement:"
                                            }, void 0, false, {
                                                fileName: "[project]/src/components/courtroom/PresentationAnalysis.tsx",
                                                lineNumber: 362,
                                                columnNumber: 18
                                            }, this),
                                            " ",
                                            observationLabel(live?.movementStable ?? null, 'Position steady', 'Position changed')
                                        ]
                                    }, void 0, true, {
                                        fileName: "[project]/src/components/courtroom/PresentationAnalysis.tsx",
                                        lineNumber: 362,
                                        columnNumber: 15
                                    }, this)
                                ]
                            }, void 0, true, {
                                fileName: "[project]/src/components/courtroom/PresentationAnalysis.tsx",
                                lineNumber: 356,
                                columnNumber: 13
                            }, this),
                            /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                className: "text-[10px] text-muted-foreground",
                                children: "Orientation is approximate head direction, not eye-contact detection. Indicators describe visible landmarks only."
                            }, void 0, false, {
                                fileName: "[project]/src/components/courtroom/PresentationAnalysis.tsx",
                                lineNumber: 364,
                                columnNumber: 13
                            }, this),
                            landmarkState === 'none' && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                                role: "status",
                                className: "text-[10px] text-amber-700 dark:text-amber-300",
                                children: "No face or pose landmarks are visible yet. Adjust lighting and camera framing; analysis resumes automatically."
                            }, void 0, false, {
                                fileName: "[project]/src/components/courtroom/PresentationAnalysis.tsx",
                                lineNumber: 365,
                                columnNumber: 42
                            }, this)
                        ]
                    }, void 0, true, {
                        fileName: "[project]/src/components/courtroom/PresentationAnalysis.tsx",
                        lineNumber: 351,
                        columnNumber: 11
                    }, this)
                ]
            }, void 0, true, {
                fileName: "[project]/src/components/courtroom/PresentationAnalysis.tsx",
                lineNumber: 346,
                columnNumber: 7
            }, this),
            isExpanded && (cameraState === 'off' || cameraState === 'error') && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                className: "mt-3 rounded-lg bg-muted/30 px-3 py-2 text-xs text-muted-foreground",
                children: "Enable the camera to see an optional live preview and observable delivery indicators. Courtroom participation and legal scoring work without it."
            }, void 0, false, {
                fileName: "[project]/src/components/courtroom/PresentationAnalysis.tsx",
                lineNumber: 370,
                columnNumber: 9
            }, this),
            cameraError && /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                role: "status",
                className: "mt-2 text-[11px] text-amber-700 dark:text-amber-300",
                children: cameraError
            }, void 0, false, {
                fileName: "[project]/src/components/courtroom/PresentationAnalysis.tsx",
                lineNumber: 375,
                columnNumber: 23
            }, this),
            cameraState === 'off' && latestSummary?.sampleCount ? /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("p", {
                className: "mt-2 text-[10px] text-muted-foreground",
                "data-testid": "presentation-capture-summary",
                children: latestSummary.available ? `Saved ${latestSummary.sampleCount} observations across ${latestSummary.trackingDurationSeconds}s of tracking for this session.` : 'Presentation analysis unavailable: the camera session did not provide enough reliable observations.'
            }, void 0, false, {
                fileName: "[project]/src/components/courtroom/PresentationAnalysis.tsx",
                lineNumber: 377,
                columnNumber: 9
            }, this) : null
        ]
    }, void 0, true, {
        fileName: "[project]/src/components/courtroom/PresentationAnalysis.tsx",
        lineNumber: 325,
        columnNumber: 5
    }, this);
}
}),
"[project]/src/components/courtroom/mediapipe-logging.mjs [app-ssr] (ecmascript)", ((__turbopack_context__) => {
"use strict";

__turbopack_context__.s([
    "withTFLiteInfoFiltered",
    ()=>withTFLiteInfoFiltered,
    "withTFLiteInfoFilteredAsync",
    ()=>withTFLiteInfoFilteredAsync
]);
const TFLITE_CPU_DELEGATE_INFO = 'INFO: Created TensorFlow Lite XNNPACK delegate for CPU.';
function installFilter() {
    const original = console.error;
    if (typeof original !== 'function') return ()=>{};
    const filtered = function filteredTFLiteInfo(...args) {
        const remaining = args.filter((value)=>!(typeof value === 'string' && value.trim() === TFLITE_CPU_DELEGATE_INFO));
        if (remaining.length) return original.apply(console, remaining);
    };
    console.error = filtered;
    return ()=>{
        if (console.error === filtered) console.error = original;
    };
}
function withTFLiteInfoFiltered(callback) {
    const restore = installFilter();
    try {
        return callback();
    } finally{
        restore();
    }
}
async function withTFLiteInfoFilteredAsync(callback) {
    const restore = installFilter();
    try {
        return await callback();
    } finally{
        restore();
    }
}
}),
"[project]/src/components/courtroom/presentation-analysis.mjs [app-ssr] (ecmascript)", ((__turbopack_context__) => {
"use strict";

__turbopack_context__.s([
    "addPresentationSample",
    ()=>addPresentationSample,
    "buildPresentationSummary",
    ()=>buildPresentationSummary,
    "createPresentationAggregate",
    ()=>createPresentationAggregate,
    "derivePresentationObservation",
    ()=>derivePresentationObservation,
    "parsePresentationAggregate",
    ()=>parsePresentationAggregate,
    "presentationStorageKey",
    ()=>presentationStorageKey,
    "smoothPresentationObservation",
    ()=>smoothPresentationObservation
]);
const MIN_REPORT_SAMPLES = 15;
const MIN_REPORT_SECONDS = 5;
const visible = (point, threshold = 0.5)=>point && (point.visibility ?? point.presence ?? 1) >= threshold;
function derivePresentationObservation(faceLandmarks, poseLandmarks, previousCenter = null) {
    const faceVisible = Array.isArray(faceLandmarks) && faceLandmarks.length > 454;
    let yawProxy = null;
    if (faceVisible) {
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
    const leftHip = pose[23];
    const rightHip = pose[24];
    const shouldersVisible = visible(leftShoulder) && visible(rightShoulder);
    const hipsVisible = visible(leftHip) && visible(rightHip);
    let cameraFramed = null;
    let shoulderAligned = null;
    let upright = null;
    let torsoLeanRatio = null;
    let movementStable = null;
    let center = null;
    if (shouldersVisible) {
        const shoulderWidth = Math.abs(rightShoulder.x - leftShoulder.x);
        const shoulderMid = {
            x: (leftShoulder.x + rightShoulder.x) / 2,
            y: (leftShoulder.y + rightShoulder.y) / 2
        };
        center = shoulderMid;
        if (shoulderWidth > 0.04) {
            shoulderAligned = Math.abs(rightShoulder.y - leftShoulder.y) / shoulderWidth <= 0.12;
            if (hipsVisible) {
                const hipMid = {
                    x: (leftHip.x + rightHip.x) / 2,
                    y: (leftHip.y + rightHip.y) / 2
                };
                const torsoHeight = Math.abs(hipMid.y - shoulderMid.y);
                if (torsoHeight > 0.06) {
                    torsoLeanRatio = Math.abs(hipMid.x - shoulderMid.x) / torsoHeight;
                    upright = torsoLeanRatio <= 0.28;
                }
                if (faceVisible) {
                    cameraFramed = faceLandmarks[1].x >= 0.2 && faceLandmarks[1].x <= 0.8 && faceLandmarks[1].y >= 0.08 && faceLandmarks[1].y <= 0.55 && shoulderMid.x >= 0.2 && shoulderMid.x <= 0.8 && Math.max(leftShoulder.y, rightShoulder.y) <= 0.9;
                }
            }
        }
        if (previousCenter && center) {
            const delta = Math.hypot(center.x - previousCenter.x, center.y - previousCenter.y);
            movementStable = delta <= 0.035;
        }
    }
    return {
        faceVisible,
        yawProxy,
        approximatelyForwardFacing: yawProxy === null ? null : Math.abs(yawProxy) <= 0.22,
        cameraFramed,
        shoulderAligned,
        upright,
        torsoLeanRatio,
        movementStable,
        center
    };
}
function smoothPresentationObservation(observations, next, windowSize = 5) {
    const window = [
        ...observations,
        next
    ].slice(-windowSize);
    const averageBoolean = (key)=>{
        const measured = window.map((item)=>item[key]).filter((value)=>typeof value === 'boolean');
        if (!measured.length) return null;
        return measured.filter(Boolean).length / measured.length >= 0.5;
    };
    return {
        window,
        faceVisible: averageBoolean('faceVisible'),
        approximatelyForwardFacing: averageBoolean('approximatelyForwardFacing'),
        cameraFramed: averageBoolean('cameraFramed'),
        shoulderAligned: averageBoolean('shoulderAligned'),
        upright: averageBoolean('upright'),
        movementStable: averageBoolean('movementStable')
    };
}
function createPresentationAggregate() {
    return {
        sampleCount: 0,
        faceVisibleCount: 0,
        forwardFacingCount: 0,
        forwardFacingSamples: 0,
        framedCount: 0,
        framedSamples: 0,
        alignedCount: 0,
        alignedSamples: 0,
        uprightCount: 0,
        uprightSamples: 0,
        stableCount: 0,
        stableSamples: 0,
        trackingMilliseconds: 0,
        lastSampleAt: null,
        previousCenter: null
    };
}
function parsePresentationAggregate(raw) {
    const empty = createPresentationAggregate();
    try {
        const value = JSON.parse(raw);
        const numericKeys = Object.keys(empty).filter((key)=>key !== 'lastSampleAt' && key !== 'previousCenter');
        if (!value || numericKeys.some((key)=>typeof value[key] !== 'number' || !Number.isFinite(value[key]) || value[key] < 0)) return empty;
        return {
            ...empty,
            ...value,
            lastSampleAt: null,
            previousCenter: null
        };
    } catch  {
        return empty;
    }
}
function addPresentationSample(aggregate, observation, timestampMs) {
    const next = {
        ...aggregate
    };
    if (next.lastSampleAt !== null && timestampMs > next.lastSampleAt) {
        next.trackingMilliseconds += Math.min(timestampMs - next.lastSampleAt, 500);
    }
    next.lastSampleAt = timestampMs;
    next.sampleCount += 1;
    if (observation.faceVisible) next.faceVisibleCount += 1;
    if (observation.approximatelyForwardFacing !== null) {
        next.forwardFacingSamples += 1;
        if (observation.approximatelyForwardFacing) next.forwardFacingCount += 1;
    }
    if (observation.cameraFramed !== null) {
        next.framedSamples += 1;
        if (observation.cameraFramed) next.framedCount += 1;
    }
    if (observation.shoulderAligned !== null) {
        next.alignedSamples += 1;
        if (observation.shoulderAligned) next.alignedCount += 1;
    }
    if (observation.upright !== null) {
        next.uprightSamples += 1;
        if (observation.upright) next.uprightCount += 1;
    }
    if (observation.movementStable !== null) {
        next.stableSamples += 1;
        if (observation.movementStable) next.stableCount += 1;
    }
    next.previousCenter = observation.center ?? aggregate.previousCenter;
    return next;
}
function buildPresentationSummary(aggregate, sessionId) {
    const trackingDurationSeconds = Math.round(aggregate.trackingMilliseconds / 1000);
    const available = aggregate.sampleCount >= MIN_REPORT_SAMPLES && trackingDurationSeconds >= MIN_REPORT_SECONDS;
    const percent = (count, total)=>total ? Math.round(count / total * 100) : null;
    const suggestions = [];
    if (available) {
        const faceVisibility = percent(aggregate.faceVisibleCount, aggregate.sampleCount);
        const facing = percent(aggregate.forwardFacingCount, aggregate.forwardFacingSamples);
        const framing = percent(aggregate.framedCount, aggregate.framedSamples);
        const shoulders = percent(aggregate.alignedCount, aggregate.alignedSamples);
        const movement = percent(aggregate.stableCount, aggregate.stableSamples);
        if (faceVisibility !== null && faceVisibility < 80) suggestions.push('Check lighting and keep your face visible to the camera.');
        if (facing !== null && facing < 65) suggestions.push('Try keeping your head oriented toward the camera while addressing the court; this is only an approximate orientation measure.');
        if (framing !== null && framing < 75) suggestions.push('Adjust the camera so your face and shoulders remain within the frame.');
        if (shoulders !== null && shoulders < 65) suggestions.push('Check camera placement and shoulder alignment during your presentation.');
        if (movement !== null && movement < 65) suggestions.push('If comfortable, keep a steady position so the camera can follow your upper body.');
        if (!suggestions.length) suggestions.push('Your face and upper-body framing were consistently visible in the captured observations.');
    }
    return {
        version: 1,
        sessionId: String(sessionId),
        available,
        sampleCount: aggregate.sampleCount,
        trackingDurationSeconds,
        faceVisibilityPercent: available ? percent(aggregate.faceVisibleCount, aggregate.sampleCount) : null,
        approximateForwardFacingPercent: available ? percent(aggregate.forwardFacingCount, aggregate.forwardFacingSamples) : null,
        cameraFramingPercent: available ? percent(aggregate.framedCount, aggregate.framedSamples) : null,
        shoulderAlignmentPercent: available ? percent(aggregate.alignedCount, aggregate.alignedSamples) : null,
        uprightPosturePercent: available ? percent(aggregate.uprightCount, aggregate.uprightSamples) : null,
        movementStabilityPercent: available ? percent(aggregate.stableCount, aggregate.stableSamples) : null,
        suggestions: available ? suggestions : []
    };
}
function presentationStorageKey(sessionId) {
    return `courtly.presentation.analysis.v1:${sessionId}`;
}
}),
"[project]/src/components/courtroom/presentation-camera.mjs [app-ssr] (ecmascript)", ((__turbopack_context__) => {
"use strict";

__turbopack_context__.s([
    "createCameraStartGate",
    ()=>createCameraStartGate,
    "isVideoFrameEligible",
    ()=>isVideoFrameEligible
]);
function createCameraStartGate() {
    let held = false;
    return {
        acquire () {
            if (held) return false;
            held = true;
            return true;
        },
        release () {
            held = false;
        }
    };
}
function isVideoFrameEligible(video, now, lastAnalysisAt, lastVideoTime, intervalMs) {
    return Boolean(video && video.readyState >= 2 && video.videoWidth > 0 && video.videoHeight > 0 && now - lastAnalysisAt >= intervalMs && video.currentTime !== lastVideoTime);
}
}),
"[project]/src/components/ui/textarea.tsx [app-ssr] (ecmascript)", ((__turbopack_context__) => {
"use strict";

__turbopack_context__.s([
    "Textarea",
    ()=>Textarea
]);
var __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__ = __turbopack_context__.i("[project]/node_modules/next/dist/server/route-modules/app-page/vendored/ssr/react-jsx-dev-runtime.js [app-ssr] (ecmascript)");
var __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$cn$2f$dist$2f$index$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$locals$3e$__ = __turbopack_context__.i("[project]/node_modules/cn/dist/index.js [app-ssr] (ecmascript) <locals>");
;
;
function Textarea({ className, ...props }) {
    return /*#__PURE__*/ (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$next$2f$dist$2f$server$2f$route$2d$modules$2f$app$2d$page$2f$vendored$2f$ssr$2f$react$2d$jsx$2d$dev$2d$runtime$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__["jsxDEV"])("textarea", {
        "data-slot": "textarea",
        className: (0, __TURBOPACK__imported__module__$5b$project$5d2f$node_modules$2f$cn$2f$dist$2f$index$2e$js__$5b$app$2d$ssr$5d$__$28$ecmascript$29$__$3c$locals$3e$__["cn"])("flex field-sizing-content min-h-16 w-full rounded-lg border border-input bg-transparent px-2.5 py-2 text-base transition-colors outline-none placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 disabled:cursor-not-allowed disabled:bg-input/50 disabled:opacity-50 aria-invalid:border-destructive aria-invalid:ring-3 aria-invalid:ring-destructive/20 md:text-sm dark:bg-input/30 dark:disabled:bg-input/80 dark:aria-invalid:border-destructive/50 dark:aria-invalid:ring-destructive/40", className),
        ...props
    }, void 0, false, {
        fileName: "[project]/src/components/ui/textarea.tsx",
        lineNumber: 6,
        columnNumber: 5
    }, this);
}
;
}),
"[project]/src/data/courtroom-script.ts [app-ssr] (ecmascript)", ((__turbopack_context__) => {
"use strict";

// ============================================================
// COURTLY — Scripted Courtroom Demo Engine & Dialogue Sequences
// ============================================================
__turbopack_context__.s([
    "COURTROOM_SCRIPT",
    ()=>COURTROOM_SCRIPT
]);
const COURTROOM_SCRIPT = [
    {
        stageIndex: 0,
        stageName: 'Preliminary Submissions',
        stageDescription: 'Formal appearance, preliminary procedural housekeeping, and identification of key issues in dispute.',
        lines: [
            {
                speakerId: 'part-judge',
                speakerName: 'The Hon. Justice Robert Vance',
                speakerRole: 'Presiding Judge',
                text: 'The High Court of Justice, Commercial Court is now in session. In the matter of Henderson v Caldwell Trading Ltd (Claim No. CL-2025-000842). Are counsel for the parties ready to proceed?',
                pauseMs: 4000,
                isKeyMoment: true,
                audioVoiceRole: 'judge'
            },
            {
                speakerId: 'part-student',
                speakerName: 'Alex Morgan',
                speakerRole: 'Claimant Counsel (You)',
                text: 'May it please the Court, Alex Morgan appearing on behalf of the Claimant, Mr. David Henderson trading as Henderson Precision Engineering. We are ready to proceed, My Lord.',
                pauseMs: 4500,
                audioVoiceRole: 'student'
            },
            {
                speakerId: 'part-opp-counsel',
                speakerName: 'Eleanor Davies KC',
                speakerRole: 'Defendant Counsel',
                text: 'And may it please your Lordship, Eleanor Davies appearing with junior counsel for the Defendant, Caldwell Trading Ltd. The Defendant is also ready.',
                pauseMs: 4000,
                audioVoiceRole: 'opposing_counsel'
            },
            {
                speakerId: 'part-judge',
                speakerName: 'The Hon. Justice Robert Vance',
                speakerRole: 'Presiding Judge',
                text: 'Very well. I have reviewed the pleadings and core bundle. The central dispute turns on whether Caldwell’s early termination was justified under Clause 8.1 of the Distribution Agreement. Claimant counsel, you may deliver your opening statement.',
                pauseMs: 5000,
                recommendedAction: 'Prepare to deliver opening submissions on breach of contract.',
                isKeyMoment: true,
                audioVoiceRole: 'judge'
            }
        ]
    },
    {
        stageIndex: 1,
        stageName: 'Claimant Opening Submissions',
        stageDescription: 'Setting out the legal theory, contractual obligations, and establishing the wrongful repudiation.',
        lines: [
            {
                speakerId: 'part-student',
                speakerName: 'Alex Morgan',
                speakerRole: 'Claimant Counsel (You)',
                text: 'My Lord, this is a clear case of wrongful repudiatory breach. On 15 January 2024, the parties entered into an exclusive 3-year distribution agreement. Henderson fulfilled all production benchmarks.',
                pauseMs: 5000,
                audioVoiceRole: 'student'
            },
            {
                speakerId: 'part-student',
                speakerName: 'Alex Morgan',
                speakerRole: 'Claimant Counsel (You)',
                text: 'On 20 April 2025, Caldwell unilaterally purported to terminate the contract without affording Henderson the mandatory 14-day cure period stipulated in Clause 8.1. We seek damages of £145,000 for lost profits.',
                pauseMs: 5500,
                isKeyMoment: true,
                audioVoiceRole: 'student'
            },
            {
                speakerId: 'part-judge',
                speakerName: 'The Hon. Justice Robert Vance',
                speakerRole: 'Presiding Judge',
                text: 'Counsel, what do you say to the defense allegation that the initial delivery on 12 March 2025 was fundamentally defective, thereby entitling them to treat the contract as repudiated under Section 14(2) of the Sale of Goods Act 1979?',
                pauseMs: 6000,
                recommendedAction: 'Refer to Exhibit A (Clause 4.2) and the technical inspection report.',
                isKeyMoment: true,
                audioVoiceRole: 'judge'
            },
            {
                speakerId: 'part-student',
                speakerName: 'Alex Morgan',
                speakerRole: 'Claimant Counsel (You)',
                text: 'My Lord, the minor calibration variance reported on 12 March was promptly rectified within 48 hours. Under Clause 4.2, the contract expressly contemplated minor adjustments without vitiating the core bargain.',
                pauseMs: 5500,
                audioVoiceRole: 'student'
            }
        ]
    },
    {
        stageIndex: 2,
        stageName: 'Examination-in-Chief & Evidence',
        stageDescription: 'Examining Claimant witness Mr. David Henderson and tendering Exhibit A into evidence.',
        lines: [
            {
                speakerId: 'part-student',
                speakerName: 'Alex Morgan',
                speakerRole: 'Claimant Counsel (You)',
                text: 'Mr. Henderson, turning to the delivery of 12 March 2025, could you explain the steps you took upon receiving Caldwell’s notice regarding the shipment tolerance?',
                pauseMs: 5000,
                audioVoiceRole: 'student'
            },
            {
                speakerId: 'part-witness',
                speakerName: 'David Henderson',
                speakerRole: 'Claimant (Witness)',
                text: 'I immediately dispatched our senior technician to their warehouse on 13 March. We recalibrated the entire batch at our own expense within 48 hours, and Caldwell signed the inspection release form.',
                pauseMs: 6000,
                isKeyMoment: true,
                audioVoiceRole: 'witness'
            },
            {
                speakerId: 'part-student',
                speakerName: 'Alex Morgan',
                speakerRole: 'Claimant Counsel (You)',
                text: 'My Lord, if I may formally direct the Court to Exhibit B, the signed warehouse inspection acceptance note dated 14 March 2025.',
                pauseMs: 4500,
                recommendedAction: 'Click Tender Evidence to mark Exhibit B as admitted.',
                audioVoiceRole: 'student'
            },
            {
                speakerId: 'part-judge',
                speakerName: 'The Hon. Justice Robert Vance',
                speakerRole: 'Presiding Judge',
                text: 'Exhibit B is admitted. Ms. Davies, any objection to the documentary record?',
                pauseMs: 3500,
                audioVoiceRole: 'judge'
            },
            {
                speakerId: 'part-opp-counsel',
                speakerName: 'Eleanor Davies KC',
                speakerRole: 'Defendant Counsel',
                text: 'No objection to the document’s authenticity, My Lord, though we contest the witness’s characterization of its legal effect.',
                pauseMs: 4000,
                audioVoiceRole: 'opposing_counsel'
            }
        ]
    },
    {
        stageIndex: 3,
        stageName: 'Defense Cross-Examination & Objections',
        stageDescription: 'Opposing counsel cross-examines the witness; opportunities to raise evidentiary objections.',
        lines: [
            {
                speakerId: 'part-opp-counsel',
                speakerName: 'Eleanor Davies KC',
                speakerRole: 'Defendant Counsel',
                text: 'Mr. Henderson, isn’t it true that your manufacturing plant was suffering from chronic supply chain bottlenecks throughout early 2025, and you knew you couldn’t meet the second quarter quota?',
                pauseMs: 5500,
                recommendedAction: 'Raise Objection: Speculation / Argumentative.',
                isKeyMoment: true,
                audioVoiceRole: 'opposing_counsel'
            },
            {
                speakerId: 'part-witness',
                speakerName: 'David Henderson',
                speakerRole: 'Claimant (Witness)',
                text: 'No, that is completely untrue. We had secured backup raw alloy inventory from Sheffield.',
                pauseMs: 4000,
                audioVoiceRole: 'witness'
            },
            {
                speakerId: 'part-opp-counsel',
                speakerName: 'Eleanor Davies KC',
                speakerRole: 'Defendant Counsel',
                text: 'Well, somebody in your warehouse told my client’s logistics director that you were running on empty, didn’t they?',
                pauseMs: 5000,
                recommendedAction: 'Raise Objection: Hearsay / CPR Evidence Rules.',
                isKeyMoment: true,
                audioVoiceRole: 'opposing_counsel'
            },
            {
                speakerId: 'part-judge',
                speakerName: 'The Hon. Justice Robert Vance',
                speakerRole: 'Presiding Judge',
                text: 'Ms. Davies, that is classic hearsay unless you intend to call this unnamed warehouse staff member. Let us move to matters within this witness’s direct knowledge.',
                pauseMs: 5000,
                audioVoiceRole: 'judge'
            }
        ]
    },
    {
        stageIndex: 4,
        stageName: 'Closing Submissions & Mitigation',
        stageDescription: 'Synthesizing evidence, addressing mitigation of loss under Hadley v Baxendale, and concluding advocacy.',
        lines: [
            {
                speakerId: 'part-student',
                speakerName: 'Alex Morgan',
                speakerRole: 'Claimant Counsel (You)',
                text: 'My Lord, in closing, the evidence demonstrates that Henderson was ready, willing, and able to perform. The termination by Caldwell was premature, unlawful, and executed in bad faith to switch to a cheaper offshore supplier.',
                pauseMs: 6000,
                isKeyMoment: true,
                audioVoiceRole: 'student'
            },
            {
                speakerId: 'part-student',
                speakerName: 'Alex Morgan',
                speakerRole: 'Claimant Counsel (You)',
                text: 'As established in Hadley v Baxendale, the loss of £145,000 flowed directly and naturally from this repudiation. Henderson took all reasonable steps to mitigate by seeking alternative buyers in a depressed specialist market.',
                pauseMs: 6000,
                audioVoiceRole: 'student'
            },
            {
                speakerId: 'part-opp-counsel',
                speakerName: 'Eleanor Davies KC',
                speakerRole: 'Defendant Counsel',
                text: 'My Lord, the commercial reality was that the goods failed quality thresholds on delivery. Caldwell was fully entitled to terminate to preserve its downstream reputation.',
                pauseMs: 5000,
                audioVoiceRole: 'opposing_counsel'
            }
        ]
    },
    {
        stageIndex: 5,
        stageName: 'Judicial Determination',
        stageDescription: 'The Hon. Justice Vance delivers oral reasons and enters judgment.',
        lines: [
            {
                speakerId: 'part-judge',
                speakerName: 'The Hon. Justice Robert Vance',
                speakerRole: 'Presiding Judge',
                text: 'I thank both counsel for their succinct oral submissions. Having considered the evidence, the Court finds that Clause 8.1 established a mandatory condition precedent requiring 14 days written notice of cure.',
                pauseMs: 6000,
                isKeyMoment: true,
                audioVoiceRole: 'judge'
            },
            {
                speakerId: 'part-judge',
                speakerName: 'The Hon. Justice Robert Vance',
                speakerRole: 'Presiding Judge',
                text: 'The Defendant failed to provide such notice, and the minor variance was remedied within 48 hours. Accordingly, judgment is entered for the Claimant with damages assessed at £145,000 plus statutory interest.',
                pauseMs: 6000,
                isKeyMoment: true,
                audioVoiceRole: 'judge'
            },
            {
                speakerId: 'part-judge',
                speakerName: 'The Hon. Justice Robert Vance',
                speakerRole: 'Presiding Judge',
                text: 'Counsel for the Claimant presented a structured, rigorous argument with commendable mastery of contract doctrine and evidence. The Court stands adjourned.',
                pauseMs: 5000,
                recommendedAction: 'Proceed to Performance & Judicial Scorecard.',
                isKeyMoment: true,
                audioVoiceRole: 'judge'
            }
        ]
    }
];
}),
"[project]/src/lib/audio.ts [app-ssr] (ecmascript)", ((__turbopack_context__) => {
"use strict";

__turbopack_context__.s([
    "speechService",
    ()=>speechService
]);
// ============================================================
// COURTLY — Speech Synthesis & Audio Visualizer Utilities
// ============================================================
class CourtlySpeechService {
    synth = null;
    isMuted = false;
    voices = [];
    constructor(){
        if ("TURBOPACK compile-time falsy", 0) //TURBOPACK unreachable
        ;
    }
    loadVoices() {
        if (this.synth) {
            this.voices = this.synth.getVoices();
        }
    }
    setMuted(muted) {
        this.isMuted = muted;
        if (muted && this.synth) {
            this.synth.cancel();
        }
    }
    speak(text, role, onStart, onEnd) {
        // Text remains the source of truth. If speech synthesis is unavailable or
        // muted, do not simulate speech with a timer or claim that audio played.
        if (!this.synth || this.isMuted) return;
        try {
            // Replace any queued or currently speaking participant utterance so
            // rapid AI turns never overlap or play stale speech after the latest turn.
            this.synth.cancel();
            const utterance = new SpeechSynthesisUtterance(text);
            utterance.rate = 1.0;
            utterance.volume = 0.9;
            // Assign realistic voice pitch and characteristics based on courtroom role
            if (role === 'judge') {
                utterance.pitch = 0.85; // Authoritative, deep
                utterance.rate = 0.95;
            } else if (role === 'opposing_counsel') {
                utterance.pitch = 1.1; // Sharp, articulate
                utterance.rate = 1.05;
            } else if (role === 'witness') {
                utterance.pitch = 1.0; // Conversational
                utterance.rate = 0.95;
            } else {
                utterance.pitch = 1.0;
                utterance.rate = 1.0;
            }
            // Try selecting an English voice (preferably UK or US natural)
            if (this.voices.length > 0) {
                const ukVoices = this.voices.filter((v)=>v.lang.includes('en-GB') || v.lang.includes('en-US'));
                if (ukVoices.length > 0) {
                    if (role === 'judge' && ukVoices[0]) {
                        utterance.voice = ukVoices[0];
                    } else if (role === 'opposing_counsel' && ukVoices.length > 1) {
                        utterance.voice = ukVoices[1];
                    } else {
                        utterance.voice = ukVoices[0];
                    }
                }
            }
            utterance.onstart = ()=>{
                if (onStart) onStart();
            };
            utterance.onend = ()=>{
                if (onEnd) onEnd();
            };
            utterance.onerror = ()=>{
                if (onEnd) onEnd();
            };
            this.synth.speak(utterance);
        } catch (e) {
            console.warn('Speech synthesis error, falling back', e);
            if (onEnd) onEnd();
        }
    }
    cancel() {
        if (this.synth) {
            this.synth.cancel();
        }
    }
}
const speechService = new CourtlySpeechService();
}),
];

//# sourceMappingURL=%5Broot-of-the-server%5D__1cdzqmu6dme2g._.js.map