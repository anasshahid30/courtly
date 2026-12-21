'use client';

import { useCallback, useEffect, useRef } from 'react';
import { usePathname, useRouter } from 'next/navigation';
import { authService } from '@/services';
import { ApiRequestError, apiFetch, getStoredAuthToken, setAuthToken, setCsrfToken } from '@/services/http/client';
import { useAppStore } from '@/lib/store';
import { IS_MOCK_MODE } from '@/lib/runtime-mode';

/** In real mode, restore auth only after the backend confirms the HttpOnly cookie session. */
export function AuthSessionBootstrap() {
  const router = useRouter();
  const pathname = usePathname();
  const setValidatedAuth = useAppStore((state) => state.setValidatedAuth);
  const clearAuthSession = useAppStore((state) => state.clearAuthSession);
  const finishAuthInitialization = useAppStore((state) => state.finishAuthInitialization);
  const openAuthModal = useAppStore((state) => state.openAuthModal);
  const pathnameRef = useRef(pathname);

  useEffect(() => {
    pathnameRef.current = pathname;
  }, [pathname]);

  const redirectToLogin = useCallback(() => {
    if (pathnameRef.current !== '/') router.replace('/');
    openAuthModal('login');
  }, [openAuthModal, router]);

  useEffect(() => {
    if (IS_MOCK_MODE) return;
    let cancelled = false;

    const validate = async () => {
      getStoredAuthToken(); // Remove credentials left by the previous localStorage-based browser flow.
      const hadRestoredUser = Boolean(useAppStore.getState().currentUser);
      try {
        const csrf = await apiFetch<{ csrf_token: string }>('/api/v1/auth/csrf');
        setCsrfToken(csrf.csrf_token);
        const user = await authService.getCurrentUser();
        if (cancelled) return;
        setAuthToken('cookie-session');
        const persistedGuest = useAppStore.getState().guestSession;
        const validGuest = user?.role === 'guest' && persistedGuest?.userId === user.id
          ? persistedGuest
          : null;
        setValidatedAuth(user, validGuest);
      } catch (error) {
        if (!cancelled) {
          if (error instanceof ApiRequestError && error.status === 401) {
            setAuthToken(null);
            setCsrfToken(null);
            clearAuthSession();
            if (hadRestoredUser) redirectToLogin();
          } else {
            // A network/server failure is not proof that the cookie session expired.
            // Avoid clearing courtroom/account state until the backend can be checked.
            finishAuthInitialization();
          }
        }
      }
    };

    void validate();
    const handleOnline = () => { void validate(); };
    window.addEventListener('online', handleOnline);
    return () => {
      cancelled = true;
      window.removeEventListener('online', handleOnline);
    };
  }, [clearAuthSession, finishAuthInitialization, redirectToLogin, setValidatedAuth]);

  useEffect(() => {
    if (IS_MOCK_MODE) return;
    const handleInvalid = () => {
      setAuthToken(null);
      setCsrfToken(null);
      clearAuthSession();
      redirectToLogin();
    };
    window.addEventListener('courtly:auth-invalid', handleInvalid);
    return () => {
      window.removeEventListener('courtly:auth-invalid', handleInvalid);
    };
  }, [clearAuthSession, redirectToLogin]);

  return null;
}
