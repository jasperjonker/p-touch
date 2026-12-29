// The packaged editor loads classic scripts that share one global scope.
// Check them together so ESLint can catch misspellings across files.
import { readFileSync, readdirSync } from "node:fs";
import { Linter } from "eslint";
import js from "@eslint/js";
import globals from "globals";

const folder = new URL("../src/ptouch/assets/", import.meta.url);
const sources = readdirSync(folder, { recursive: true })
  .filter((path) => path.endsWith(".js"))
  .sort();
if (!sources.length) throw new Error("No editor scripts found");

let code = "/* exported receive, libraryData */\n";
const files = [];
let start = 2;
for (const path of sources) {
  const source = readFileSync(new URL(path, folder), "utf8");
  files.push({ path, start });
  code += source + "\n";
  start += source.split("\n").length;
}
const errors = new Linter().verify(code, {
  ...js.configs.recommended,
  languageOptions: { sourceType: "script", globals: globals.browser },
});
for (const { line, column, message, ruleId } of errors) {
  const file = files.findLast((entry) => entry.start <= line);
  const location = file ? `${file.path}:${line - file.start + 1}:${column}` : "editor";
  console.error(`${location}  ${message}  ${ruleId ?? "syntax"}`);
}
if (errors.length) process.exitCode = 1;
