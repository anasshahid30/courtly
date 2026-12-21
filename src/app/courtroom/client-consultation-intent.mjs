const PRIVATE_OPEN = /\b(?:consult|speak with|talk to)\s+(?:my|our)\s+client\b/i;
const PRIVATE_ASK = /\b(?:ask|please ask|let me ask)\s+(?:my|our)\s+client\b\s*(?::|,|about)?\s*(.*)$/i;
const PRIVATE_DIRECT = /^\s*(?:my|our)\s+client\s*[:,]\s*(.+)$/i;

export function classifyPrivateClientUtterance(text) {
  if (typeof text !== 'string' || !text.trim()) return null;
  const value = text.trim();
  const ask = value.match(PRIVATE_ASK);
  if (ask) {
    const question = (ask[1] || '').trim();
    return question ? { kind: 'question', question } : { kind: 'open' };
  }
  const direct = value.match(PRIVATE_DIRECT);
  if (direct) return { kind: 'question', question: direct[1].trim() };
  if (PRIVATE_OPEN.test(value)) return { kind: 'open' };
  return null;
}
