export function readStoredAuthToken(owner?: Window): string | null;
export function writeStoredAuthToken(token: string | null, owner?: Window): void;
export function shouldInvalidateAuthToken(httpStatus: number): boolean;
