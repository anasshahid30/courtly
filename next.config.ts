import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  poweredByHeader: false,
  distDir: process.env.COURTLY_NEXT_DIST_DIR || '.next',
  allowedDevOrigins: ['192.168.1.42', 'localhost', '127.0.0.1'],
  // Nonce CSP requires request-time script rendering. Partial prerendering
  // emits bootstrap scripts before the request nonce is available.
  cacheComponents: false,
  partialPrefetching: false,
  // The proxy skips static assets, so they need their own sniffing protection.
  async headers() {
    return [{ source: '/:path*', headers: [{ key: 'X-Content-Type-Options', value: 'nosniff' }] }];
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
