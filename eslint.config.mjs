import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";

const eslintConfig = defineConfig([
  ...nextVitals,
  globalIgnores([
    ".next/**",
    ".next-*/**",
    "out/**",
    "build/**",
    "next-env.d.ts",
    "node_modules/**",
    ".auth/**",
    ".debug/**",
    ".naver-browser*/**",
    ".tistory-browser/**",
    ".coupang-partners-browser/**",
    "generated-posts/**",
    "public/generated/**",
    "hermes-notes/**",
    "nvidia-agent-harness/**",
    "nvidia-nat-harness/**",
    "officeWorkspace/**",
  ]),
]);

export default eslintConfig;
