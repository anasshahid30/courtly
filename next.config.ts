import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  /* config options here */
  distDir: process.env.COURTLY_NEXT_DIST_DIR || '.next',
  allowedDevOrigins: ['192.168.1.42', 'localhost', '127.0.0.1'],
  // Nonce CSP requires request-time script rendering. Partial prerendering
  // emits bootstrap scripts before the request nonce is available.
  cacheComponents: false,
  partialPrefetching: false,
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
