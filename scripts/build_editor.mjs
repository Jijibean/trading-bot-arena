import fs from "node:fs";
import { build } from "esbuild";
await build({
  entryPoints: ["frontend/editor.js"],
  outfile: "static/vendor/editor.js",
  bundle: true,
  format: "esm",
  target: "es2020",
  minify: true,
  legalComments: "external",
});

const packages = [
  "@codemirror/autocomplete", "@codemirror/commands", "@codemirror/lang-python", "@codemirror/language",
  "@codemirror/search", "@codemirror/state", "@codemirror/view", "@lezer/common", "@lezer/highlight",
  "@lezer/lr", "@lezer/python", "@marijn/find-cluster-break", "crelt", "style-mod", "w3c-keyname",
];
fs.writeFileSync("static/vendor/editor.LICENSE.txt", packages.map(name => `${name}\n${"=".repeat(name.length)}\n${fs.readFileSync(`node_modules/${name}/LICENSE`, "utf8")}`).join("\n\n"));
