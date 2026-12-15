#!/usr/bin/env node
// patch-host.mjs — apply the studio's anim-dump extension to a clone of chongdashu/unreal-mcp.
//
// Usage: node tools/anim-dump/patch-host.mjs <unreal-mcp clone> [--dry-run]
//
// Does by machine what tools/anim-dump/INSTALL.md §2–§5 describe by hand: copies the C++
// handler and the Python tool module into the clone, then inserts the bridge include,
// member, construction, reset and dispatch branch, the 5.4 StructUtils dependency, and the
// Python registration. Every insertion is anchored on a line of upstream's code at the
// pinned commit (HOST_COMMIT); a missing anchor stops the run before anything is written,
// and names the file and the anchor, so an upstream change can never be patched halfway.
// Re-running on a patched clone changes nothing (each insertion carries MARK).
//
// Prints one line per file: <path>\t<patched|copied|unchanged>. Exit: 0 done, 1 an anchor
// or file is missing (nothing written), 2 usage.

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

export const HOST_COMMIT = "4e5f00d";
const MARK = "studio:anim-dump";
const HERE = path.dirname(fileURLToPath(import.meta.url));
const PLUGIN = "MCPGameProject/Plugins/UnrealMCP";
const SRC = `${PLUGIN}/Source/UnrealMCP`;

// [file, anchor (exact substring, must occur once), text, "before" | "after"]
const EDITS = [
  [`${SRC}/Public/UnrealMCPBridge.h`, `#include "Commands/UnrealMCPUMGCommands.h"\n`,
    `#include "Commands/UnrealMCPAnimDumpCommands.h" // ${MARK}\n`, "after"],
  [`${SRC}/Public/UnrealMCPBridge.h`, `\tTSharedPtr<FUnrealMCPUMGCommands> UMGCommands;\n`,
    `\tTSharedPtr<FUnrealMCPAnimDumpCommands> AnimDumpCommands; // ${MARK}\n`, "after"],
  [`${SRC}/Private/UnrealMCPBridge.cpp`, `#include "Commands/UnrealMCPProjectCommands.h"\n`,
    `#include "Commands/UnrealMCPAnimDumpCommands.h" // ${MARK}\n`, "after"],
  [`${SRC}/Private/UnrealMCPBridge.cpp`, `    UMGCommands = MakeShared<FUnrealMCPUMGCommands>();\n`,
    `    AnimDumpCommands = MakeShared<FUnrealMCPAnimDumpCommands>(); // ${MARK}\n`, "after"],
  [`${SRC}/Private/UnrealMCPBridge.cpp`, `    UMGCommands.Reset();\n`,
    `    AnimDumpCommands.Reset(); // ${MARK}\n`, "after"],
  [`${SRC}/Private/UnrealMCPBridge.cpp`,
    `                ResultJson = UMGCommands->HandleCommand(CommandType, Params);\n            }\n`,
    `            // Anim dump commands (read-only) - ${MARK}\n` +
    `            else if (FUnrealMCPAnimDumpCommands::Handles(CommandType))\n` +
    `            {\n` +
    `                ResultJson = AnimDumpCommands->HandleCommand(CommandType, Params);\n` +
    `            }\n`, "after"],
  [`${SRC}/UnrealMCP.Build.cs`, `\t\tif (Target.bBuildEditor == true)\n`,
    `\t\t// ${MARK}: FInstancedStruct is in CoreUObject from UE 5.5; before that, the StructUtils plugin.\n` +
    `\t\tif (Target.Version.MajorVersion == 5 && Target.Version.MinorVersion < 5)\n` +
    `\t\t{\n` +
    `\t\t\tPrivateDependencyModuleNames.Add("StructUtils");\n` +
    `\t\t}\n\n`, "before"],
  [`Python/unreal_mcp_server.py`, `from tools.umg_tools import register_umg_tools\n`,
    `from tools.anim_dump_tools import register_anim_dump_tools  # ${MARK}\n`, "after"],
  [`Python/unreal_mcp_server.py`, `register_umg_tools(mcp)`,
    `\nregister_anim_dump_tools(mcp)  # ${MARK}`, "after"],
];

const COPIES = [
  ["mcp-extension/Cpp/UnrealMCPAnimDumpCommands.h", `${SRC}/Public/Commands/UnrealMCPAnimDumpCommands.h`],
  ["mcp-extension/Cpp/UnrealMCPAnimDumpCommands.cpp", `${SRC}/Private/Commands/UnrealMCPAnimDumpCommands.cpp`],
  ["mcp-extension/Python/anim_dump_tools.py", "Python/tools/anim_dump_tools.py"],
];

function fail(msg, code = 1) {
  process.stderr.write(`patch-host: ${msg}\n`);
  process.exit(code);
}

const args = process.argv.slice(2);
const dry = args.includes("--dry-run");
const host = args.find((a) => !a.startsWith("--"));
if (!host) fail("usage: node patch-host.mjs <unreal-mcp clone> [--dry-run]", 2);
if (!fs.existsSync(path.join(host, PLUGIN, "UnrealMCP.uplugin"))) {
  fail(`${host} is not a chongdashu/unreal-mcp clone (no ${PLUGIN}/UnrealMCP.uplugin)`);
}

// Plan everything first; write only when every anchor resolved.
const texts = new Map();
const results = new Map();
for (const [rel, anchor, text, where] of EDITS) {
  const file = path.join(host, rel);
  if (!texts.has(file)) {
    if (!fs.existsSync(file)) fail(`missing ${rel} — upstream layout changed since ${HOST_COMMIT}; nothing written`);
    texts.set(file, fs.readFileSync(file, "utf8"));
  }
  let body = texts.get(file);
  if (body.includes(text.trim())) {
    if (!results.has(rel)) results.set(rel, "unchanged");
    continue;
  }
  // Upstream files are LF at the pinned commit; tolerate a CRLF checkout.
  const crlf = body.includes("\r\n");
  const a = crlf ? anchor.replace(/\n/g, "\r\n") : anchor;
  const t = crlf ? text.replace(/\n/g, "\r\n") : text;
  const first = body.indexOf(a);
  if (first < 0 || body.indexOf(a, first + 1) >= 0) {
    fail(`${rel}: anchor ${first < 0 ? "not found" : "not unique"}: ${JSON.stringify(anchor.trim())} — ` +
      `upstream changed since ${HOST_COMMIT}; apply tools/anim-dump/INSTALL.md by hand. Nothing written.`);
  }
  body = where === "after" ? body.slice(0, first + a.length) + t + body.slice(first + a.length)
                           : body.slice(0, first) + t + body.slice(first);
  texts.set(file, body);
  results.set(rel, "patched");
}

const copies = [];
for (const [from, to] of COPIES) {
  const src = path.join(HERE, from);
  if (!fs.existsSync(src)) fail(`missing ${src} (repository copy)`);
  const dst = path.join(host, to);
  const same = fs.existsSync(dst) && fs.readFileSync(dst).equals(fs.readFileSync(src));
  copies.push([src, dst, to, same]);
}

if (!dry) {
  for (const [file, body] of texts) {
    const rel = path.relative(host, file).split(path.sep).join("/");
    if (results.get(rel) === "patched") fs.writeFileSync(file, body, "utf8");
  }
  for (const [src, dst, , same] of copies) {
    if (!same) { fs.mkdirSync(path.dirname(dst), { recursive: true }); fs.copyFileSync(src, dst); }
  }
}
for (const [rel, state] of results) process.stdout.write(`${rel}\t${state}\n`);
for (const [, , to, same] of copies) process.stdout.write(`${to}\t${same ? "unchanged" : "copied"}\n`);
