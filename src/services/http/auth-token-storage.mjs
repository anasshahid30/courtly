const TOKEN_KEY = 'courtly_session_token';

export function shouldInvalidateAuthToken(httpStatus) {
  return httpStatus === 401;
}

function storage(owner, name) {
  try {
    return owner && owner[name] ? owner[name] : null;
  } catch {
    return null;
  }
}

export function readStoredAuthToken(owner = globalThis.window) {
  writeStoredAuthToken(null, owner);
  return null;
}

export function writeStoredAuthToken(token, owner = globalThis.window) {
  const persistent = storage(owner, 'localStorage');
  const legacy = storage(owner, 'sessionStorage');
  for (const target of [persistent, legacy]) {
    try {
      target?.removeItem(TOKEN_KEY);
    } catch {
      // Best-effort one-time cleanup of tokens from the legacy browser flow.
    }
  }
}
