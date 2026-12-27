import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

const eslintConfig = defineConfig([
  ...nextVitals,
  ...nextTs,
  // Override default ignores of eslint-config-next.
  globalIgnores([
    // Default ignores of eslint-config-next:
    ".next/**",
    ".next-verification/**",
    ".next-courtly-presentation/**",
    "**/.next/**",
    "**/.next-verification/**",
    "**/.next-courtly-presentation/**",
    // Ignore every dedicated/per-phase Next.js build output directory
    // (e.g. .next-courtly-*, .next-*-verification). These hold generated
    // bundles, not frontend source, and must not be linted.
    ".next-*/**",
    "**/.next-*/**",
    "courtly-worktree-security-upgrade/**",
    "public/mediapipe/wasm/**",
    "out/**",
    "build/**",
    "next-env.d.ts",
    "backend/**",
    ".venv/**",
    // Tool caches and derived PDF data are not frontend source and may be ACL restricted.
    ".pytest_cache/**",
    "backend/.phase9a-test-scratch/**",
    "data/legal_sources/processed/**",
    // Local model conversion output may contain CMake-generated .ts dependency
    // files that are not TypeScript source and cannot be parsed by ESLint.
    "data/conversion_recovery/**/llama.cpp/build/**",
    "llama.cpp/**/build/**",
  ]),
]);

export default eslintConfig;
