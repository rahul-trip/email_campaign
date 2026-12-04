// Only the Rules of Hooks (a hook called after an early return, or in a condition, breaks a page at runtime).
// Types and style are checked by tsc and by scripts/check-tokens.mjs.
import hooks from "eslint-plugin-react-hooks";
import tseslint from "typescript-eslint";

export default [
  { files: ["src/**/*.{ts,tsx}"], languageOptions: { parser: tseslint.parser, parserOptions: { ecmaFeatures: { jsx: true } } }, plugins: { "react-hooks": hooks }, linterOptions: { reportUnusedDisableDirectives: "off" }, rules: { "react-hooks/rules-of-hooks": "error", "react-hooks/exhaustive-deps": "off" } },
];
