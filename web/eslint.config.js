// ESLint (#128, M3): TypeScript rules for all of src, React hooks rules for the React code.
import tseslint from "typescript-eslint";
import reactHooks from "eslint-plugin-react-hooks";

export default tseslint.config(
  { ignores: ["dist/", "node_modules/", "public/", ".vite/"] },
  ...tseslint.configs.recommended,
  {
    // the code's convention (as tsc's noUnusedParameters): a leading underscore marks an intentionally unused name
    rules: {
      "@typescript-eslint/no-unused-vars": ["error",
        { argsIgnorePattern: "^_", varsIgnorePattern: "^_", destructuredArrayIgnorePattern: "^_", caughtErrorsIgnorePattern: "^_" }],
    },
  },
  {
    files: ["src/**/*.{ts,tsx}"],
    plugins: { "react-hooks": reactHooks },
    rules: reactHooks.configs.recommended.rules,
  },
);
