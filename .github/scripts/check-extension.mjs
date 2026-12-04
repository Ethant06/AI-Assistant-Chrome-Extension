// Validates the Chrome extension before it is packaged.
//
//   node .github/scripts/check-extension.mjs [expected-version]
//
// Checks: manifest.json parses, uses Manifest V3, has a dotted numeric
// version (matching expected-version when given), every file the manifest
// or popup.html references exists, and every .js file parses.

import { execFileSync } from "node:child_process";
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";

const dir = "extension";
const errors = [];

let manifest;
try {
  manifest = JSON.parse(readFileSync(join(dir, "manifest.json"), "utf8"));
} catch (err) {
  console.error(`::error file=${dir}/manifest.json::${err.message}`);
  process.exit(1);
}

if (manifest.manifest_version !== 3) {
  errors.push(`manifest_version must be 3, got ${manifest.manifest_version}`);
}
if (!/^\d+(\.\d+){0,3}$/.test(manifest.version ?? "")) {
  errors.push(`version "${manifest.version}" must be 1-4 dot-separated integers`);
}
for (const key of ["name", "description"]) {
  if (!manifest[key]) errors.push(`manifest is missing "${key}"`);
}

const expected = process.argv[2]?.replace(/^v/, "");
if (expected && manifest.version !== expected) {
  errors.push(`manifest version ${manifest.version} does not match tag v${expected}`);
}

const referenced = new Set();
if (manifest.action?.default_popup) referenced.add(manifest.action.default_popup);
for (const icon of Object.values(manifest.icons ?? {})) referenced.add(icon);
for (const icon of Object.values(manifest.action?.default_icon ?? {})) referenced.add(icon);
if (manifest.background?.service_worker) referenced.add(manifest.background.service_worker);

for (const page of [...referenced].filter((f) => f.endsWith(".html"))) {
  if (!existsSync(join(dir, page))) continue;
  const html = readFileSync(join(dir, page), "utf8");
  for (const [, ref] of html.matchAll(/(?:src|href)="([^"#?]+)"/g)) {
    if (!/^[a-z]+:/i.test(ref)) referenced.add(ref);
  }
}

for (const file of referenced) {
  if (!existsSync(join(dir, file))) errors.push(`referenced file is missing: ${file}`);
}

for (const file of readdirSync(dir).filter((f) => f.endsWith(".js"))) {
  try {
    execFileSync(process.execPath, ["--check", join(dir, file)], { stdio: "pipe" });
  } catch (err) {
    errors.push(`${file} does not parse:\n${err.stderr}`);
  }
}

if (errors.length) {
  for (const e of errors) console.error(`::error file=${dir}/manifest.json::${e}`);
  process.exit(1);
}

console.log(
  `${manifest.name} v${manifest.version}: Manifest V3, ${referenced.size} referenced files present, JS parses.`
);
