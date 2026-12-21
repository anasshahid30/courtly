/**
 * Mock mode is opt-in. When NEXT_PUBLIC_USE_MOCKS is unset, Courtly uses the
 * configured backend and real authentication/session services.
 */
export const IS_MOCK_MODE = process.env.NEXT_PUBLIC_USE_MOCKS === 'true';
