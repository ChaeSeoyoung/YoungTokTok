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
    "out/**",
    "build/**",
    "next-env.d.ts",
  ]),
  {
    rules: {
      // This app deploys as a static export (output: 'export'), where
      // next/image's default loader is officially unsupported — there is no
      // optimization server. CLS is prevented instead by explicit
      // width/height attributes on every <img>.
      "@next/next/no-img-element": "off",
    },
  },
]);

export default eslintConfig;
