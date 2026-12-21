const NOVA_STAGE_METADATA = [
  {
    stageName: 'Preliminary Submissions',
    stageDescription: 'Formal appearance, procedural housekeeping, and identification of the key issues in dispute.',
  },
  {
    stageName: 'Opening Submissions',
    stageDescription: 'Setting out the legal theory, the material breach of the Master Freight Agreement, and the resulting damages.',
  },
  {
    stageName: 'Examination-in-Chief',
    stageDescription: 'Leading the first witness through their direct evidence regarding the damaged optical sensors.',
  },
  {
    stageName: 'Cross-Examination',
    stageDescription: 'Opposing counsel cross-examines the witness; opportunities to raise evidentiary objections.',
  },
  {
    stageName: 'Closing Submissions',
    stageDescription: 'Synthesising evidence, addressing force majeure and mitigation arguments, and concluding advocacy.',
  },
  {
    stageName: 'Judicial Determination',
    stageDescription: 'The presiding judge delivers oral reasons and enters judgment.',
  },
];

const GENERAL_STAGE_METADATA = [
  {
    stageName: 'Preliminary Submissions',
    stageDescription: 'Formal appearances, procedural housekeeping, and identification of the issues in dispute.',
  },
  {
    stageName: 'Opening Submissions',
    stageDescription: 'The claimant presents its position, supporting facts, and requested relief.',
  },
  {
    stageName: 'Examination-in-Chief',
    stageDescription: 'The claimant examines a witness about matters within that witness’s knowledge.',
  },
  {
    stageName: 'Cross-Examination',
    stageDescription: 'Opposing counsel tests the witness evidence and may raise relevant objections.',
  },
  {
    stageName: 'Closing Submissions',
    stageDescription: 'The parties address how the hearing record supports their positions and requested outcomes.',
  },
  {
    stageName: 'Judicial Determination',
    stageDescription: 'The Judge gives a reasoned decision based on the case record.',
  },
];

export function getCourtroomStageMetadata(caseFile, stageIndex, selectedRole = 'plaintiff_counsel') {
  const caseId = String(caseFile?.simulationId ?? caseFile?.slug ?? caseFile?.id ?? '')
    .toLowerCase()
    .replaceAll('-', '_');
  const isNovaCase = caseId === 'contract_breach_demo'
    || caseFile?.title === 'Nova Systems v. Solis Logistics';
  const stages = isNovaCase ? NOVA_STAGE_METADATA : GENERAL_STAGE_METADATA;
  const index = Number.isInteger(stageIndex) ? Math.max(0, Math.min(stageIndex, stages.length - 1)) : 0;
  if (selectedRole === 'defendant_counsel' && index === 1) {
    return { stageName: 'Opening Submissions', stageDescription: 'Set out the defendant party’s position, answer the claimant’s case, and identify the relief sought or opposed.' };
  }
  if (selectedRole === 'defendant_counsel' && index === 2) {
    return { stageName: 'Examination-in-Chief', stageDescription: 'Examine a witness for the defendant party about matters within that witness’s knowledge.' };
  }
  if (selectedRole === 'defendant_counsel' && index === 3) {
    return { stageName: 'Cross-Examination', stageDescription: 'Test the claimant party witness’s evidence while respecting the record and procedural rules.' };
  }
  return stages[index];
}

/**
 * Select case content without allowing a real session to fall back to a
 * different case left in client state. Mock mode intentionally uses its
 * selected local case file.
 */
export function selectCourtroomCaseData({
  isRealSession,
  expectedSimulationId,
  fetchedDossier,
  activeCaseFile,
}) {
  if (!isRealSession) return activeCaseFile || null;

  const matchesSession = (caseFile) => Boolean(
    caseFile &&
    expectedSimulationId &&
    (String(caseFile.simulationId) === String(expectedSimulationId) ||
      String(caseFile.id) === String(expectedSimulationId)),
  );

  if (matchesSession(fetchedDossier)) return fetchedDossier;
  if (matchesSession(activeCaseFile)) return activeCaseFile;
  return null;
}
