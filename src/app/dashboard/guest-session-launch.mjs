/** Verify the token-bound guest session before navigating back into a hearing. */
export async function resolveResumableGuestSession(session, getSession) {
  if (!session?.id) return null;

  const persisted = await getSession(session.id);
  if (!persisted || persisted.status === 'completed' || persisted.status === 'COMPLETED') {
    return null;
  }

  return { ...session, ...persisted, isGuestSession: true };
}
