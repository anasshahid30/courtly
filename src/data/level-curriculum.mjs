export const LEVEL_CURRICULUM = Object.freeze({
  1: { title: 'Foundation law student', focus: 'Identify the main facts and explain a basic contract dispute' },
  2: { title: 'Developing law student', focus: 'Analyze commercial documents and present a clear case theory' },
  3: { title: 'Advanced law student', focus: 'Examine witnesses and distinguish records from inference' },
  4: { title: 'Final-year law student', focus: 'Handle complex evidence, competing explanations, and judicial questions' },
  5: { title: 'New advocate', focus: 'Present a complete, evidence-based commercial case' },
});

export function getLevelAccessState(levelNumber, accessibleLevelNumbers = [1, 2]) {
  const unlocked = Array.isArray(accessibleLevelNumbers) && accessibleLevelNumbers.includes(levelNumber);
  return { unlocked, requiresPro: levelNumber > 2 && !unlocked };
}
