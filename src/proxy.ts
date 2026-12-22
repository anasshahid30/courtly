import { NextRequest, NextResponse } from 'next/server';

function trustedApiOrigins(httpsDeployment: boolean): string[] {
  const values = [
    process.env.COURTLY_API_ORIGIN,
    process.env.NEXT_PUBLIC_API_URL,
    // Plain-HTTP local demo addresses have no place in an HTTPS deployment.
    ...(httpsDeployment ? [] : [
      'http://localhost:8001',
      'http://127.0.0.1:8001',
      'http://192.168.1.42:8001',
    ]),
  ];
  return [...new Set(values.flatMap((value) => {
    if (!value) return [];
    try {
      const parsed = new URL(value);
      return ['http:', 'https:'].includes(parsed.protocol) ? [parsed.origin] : [];
    } catch {
      return [];
    }
  }))];
}

export function proxy(request: NextRequest) {
  const nonce = Buffer.from(crypto.randomUUID()).toString('base64');
  const development = process.env.NODE_ENV === 'development';
  const httpsDeployment = process.env.COURTLY_HTTPS_DEPLOYMENT === 'true';
  const connectSources = [
    "'self'",
    ...trustedApiOrigins(httpsDeployment),
    // Hot reload exists only in development.
    ...(development ? ['ws://localhost:3000', 'ws://127.0.0.1:3000', 'ws://192.168.1.42:3000'] : []),
  ];
  const directives = [
    "default-src 'self'",
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic' 'wasm-unsafe-eval'${development ? " 'unsafe-eval'" : ''}`,
    `style-src 'self' 'nonce-${nonce}' 'unsafe-inline'`,
    "style-src-attr 'unsafe-inline'",
    "img-src 'self' data: blob:",
    "font-src 'self' data:",
    `connect-src ${connectSources.join(' ')}`,
    "worker-src 'self' blob:",
    "media-src 'self' blob:",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
  ];
  if (httpsDeployment) directives.push('upgrade-insecure-requests');
  const csp = directives.join('; ');

  const requestHeaders = new Headers(request.headers);
  requestHeaders.set('x-nonce', nonce);
  requestHeaders.set(development ? 'Content-Security-Policy-Report-Only' : 'Content-Security-Policy', csp);

  const response = NextResponse.next({ request: { headers: requestHeaders } });
  response.headers.set(development ? 'Content-Security-Policy-Report-Only' : 'Content-Security-Policy', csp);
  response.headers.set('X-Content-Type-Options', 'nosniff');
  response.headers.set('Referrer-Policy', 'strict-origin-when-cross-origin');
  response.headers.set('Permissions-Policy', 'camera=(self), microphone=(self), autoplay=(self), geolocation=()');
  response.headers.set('X-Frame-Options', 'DENY');
  response.headers.set('Cross-Origin-Opener-Policy', 'same-origin');
  response.headers.set('Cache-Control', 'private, no-store');
  if (httpsDeployment) response.headers.set('Strict-Transport-Security', 'max-age=15552000');
  return response;
}

export const config = {
  matcher: [
    {
      source: '/((?!api|_next/static|_next/image|favicon.ico).*)',
      missing: [
        { type: 'header', key: 'next-router-prefetch' },
        { type: 'header', key: 'purpose', value: 'prefetch' },
      ],
    },
  ],
};
