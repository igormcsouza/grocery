import jsxA11y from "eslint-plugin-jsx-a11y";
import reactHooks from "eslint-plugin-react-hooks";
import tseslint from "typescript-eslint";

export default tseslint.config(
  { ignores: [".next/**", "out/**", "coverage/**", "next-env.d.ts", "node_modules/**"] },
  ...tseslint.configs.recommended,
  jsxA11y.flatConfigs.recommended,
  {
    plugins: { "react-hooks": reactHooks },
    rules: { ...reactHooks.configs.recommended.rules, "@typescript-eslint/no-explicit-any": "error", "no-console": ["error", { allow: ["error", "warn"] }] },
  },
  { files: ["**/*.test.*", "tests/**"], rules: { "@typescript-eslint/no-explicit-any": "off" } },
);
