export const MIN_SUBSTANTIVE_TURN_WORDS = 8;

const isSubstantive = (text) =>
  typeof text === 'string' && text.trim().split(/\s+/).filter(Boolean).length >= MIN_SUBSTANTIVE_TURN_WORDS;

/** Mirror the backend's persisted-transcript minimums for immediate UI feedback. */
export function calculateEvaluationEligibility(transcript = [], responseRetryPending = false) {
  const judgeOpening = transcript.some((turn) =>
    turn?.speakerId === 'part-judge' && Number(turn.stage) === 0 && isSubstantive(turn.text),
  );
  const studentSubmissions = transcript.filter((turn) =>
    turn?.speakerId === 'part-student' && isSubstantive(turn.text),
  ).length;
  const counselResponses = transcript.filter((turn) =>
    turn?.speakerId === 'part-opp-counsel' && isSubstantive(turn.text),
  ).length;

  const missing = [];
  if (!judgeOpening) missing.push('a saved Judge opening');
  if (studentSubmissions < 2) {
    missing.push(`${2 - studentSubmissions} more substantive Student Advocate submission${studentSubmissions === 1 ? '' : 's'}`);
  }
  if (counselResponses < 1) missing.push('one substantive Opposing Counsel response');
  if (responseRetryPending) missing.push('the saved argument still needs an AI response retry');

  return {
    judgeOpening,
    studentSubmissions,
    counselResponses,
    eligible: missing.length === 0,
    missing,
  };
}
