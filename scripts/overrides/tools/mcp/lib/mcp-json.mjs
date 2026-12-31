#!/usr/bin/env node
// mcp-json.mjs — JSON helper behind tools/mcp/setup-mcp.sh: edits plugin entries in a
// .uproject and bookkeeping entries in the DSH installer state JSON
// ($DSH_HOME/ue-studio-mcp-installer-state.json). Never writes a project .mcp.json.
// Keeps the file's indentation, line endings and BOM so diffs stay minimal.
//
// Usage: node mcp-json.mjs <command> <file> [args] [--dry-run]
//   uproject-status <uproject> <Plugin>...       one line per plugin: <Plugin>\t<enabled|disabled|absent>
//   uproject-enable <uproject> <Plugin>...       add or enable each; prints <Plugin>\t<added|enabled|unchanged>
//   uproject-disable <uproject> <Plugin>...      disable each present entry; prints <Plugin>\t<disabled|unchanged|absent>
//   mcp-list <state.json>                        one line per server: <name>\t<url or command + args>
//   mcp-get <state.json> <name>                  print stored server entry JSON (exit 0 if present, 3 if absent)
//   mcp-set <state.json> <name> <entry-json>     prints <name>\t<added|replaced|unchanged>
//   mcp-remove <state.json> <name>               prints <name>\t<removed|absent>
// --dry-run reports the same result lines and writes nothing.
// Exit: 0 done, 1 unreadable or invalid input, 2 usage, 3 absent (mcp-get).

import fs from "node:fs";
import path from "node:path";

// Entries added (never edited) get these extra keys: the MCP server module stays out
// of game, client and server targets (/ue5-mcp references/epic-server-setup.md §1).
const ADD_EXTRA = { ModelContextProtocol: { TargetAllowList: ["Editor"] } };

function fail(msg, code = 1) {
  process.stderr.write(`mcp-json: ${msg}\n`);
  process.exit(code);
}

function read(file, mustExist) {
  if (!fs.existsSync(file)) {
    if (mustExist) fail(`${file} does not exist`);
    return { data: {}, style: { bom: "", eol: "\n", indent: "  " }, existed: false };
  }
  let text = fs.readFileSync(file, "utf8");
  const bom = text.startsWith("\uFEFF") ? "\uFEFF" : "";
  if (bom) text = text.slice(1);
  const eol = text.includes("\r\n") ? "\r\n" : "\n";
  const m = text.match(/\n([ \t]+)\S/);
  const indent = m ? m[1] : "\t";
  let data;
  try {
    data = text.trim() === "" ? {} : JSON.parse(text);
  } catch (e) {
    fail(`${file} is not valid JSON: ${e.message}`);
  }
  if (data === null || typeof data !== "object" || Array.isArray(data)) fail(`${file} does not hold a JSON object`);
  return { data, style: { bom, eol, indent }, existed: true };
}

function write(file, data, style, dry) {
  if (dry) return;
  const dir = path.dirname(file);
  if (dir && dir !== ".") fs.mkdirSync(dir, { recursive: true });
  const body = JSON.stringify(data, null, style.indent).replace(/\n/g, style.eol);
  fs.writeFileSync(file, style.bom + body + style.eol, "utf8");
}

function summary(entry) {
  if (!entry || typeof entry !== "object") return "?";
  if (entry.url) return entry.url;
  return [entry.command, ...(Array.isArray(entry.args) ? entry.args : [])].filter(Boolean).join(" ");
}

const argv = process.argv.slice(2);
const dry = argv.includes("--dry-run");
const [cmd, file, ...rest] = argv.filter((a) => a !== "--dry-run");
if (!cmd || !file) fail("usage: mcp-json.mjs <command> <file> [args] [--dry-run]", 2);

switch (cmd) {
  case "uproject-status": {
    const { data } = read(file, true);
    const plugins = Array.isArray(data.Plugins) ? data.Plugins : [];
    for (const name of rest) {
      const p = plugins.find((x) => x && x.Name === name);
      console.log(`${name}\t${!p ? "absent" : p.Enabled === true ? "enabled" : "disabled"}`);
    }
    break;
  }
  case "uproject-enable": {
    if (rest.length === 0) fail("uproject-enable needs at least one plugin name", 2);
    const { data, style } = read(file, true);
    if (!Array.isArray(data.Plugins)) data.Plugins = [];
    let changed = false;
    for (const name of rest) {
      const p = data.Plugins.find((x) => x && x.Name === name);
      if (!p) {
        data.Plugins.push({ Name: name, Enabled: true, ...(ADD_EXTRA[name] || {}) });
        console.log(`${name}\tadded`);
        changed = true;
      } else if (p.Enabled !== true) {
        p.Enabled = true;
        console.log(`${name}\tenabled`);
        changed = true;
      } else {
        console.log(`${name}\tunchanged`);
      }
    }
    if (changed) write(file, data, style, dry);
    break;
  }
  case "uproject-disable": {
    if (rest.length === 0) fail("uproject-disable needs at least one plugin name", 2);
    const { data, style } = read(file, true);
    const plugins = Array.isArray(data.Plugins) ? data.Plugins : [];
    let changed = false;
    for (const name of rest) {
      const p = plugins.find((x) => x && x.Name === name);
      if (!p) console.log(`${name}\tabsent`);
      else if (p.Enabled === false) console.log(`${name}\tunchanged`);
      else {
        p.Enabled = false;
        console.log(`${name}\tdisabled`);
        changed = true;
      }
    }
    if (changed) write(file, data, style, dry);
    break;
  }
  case "mcp-list": {
    if (!fs.existsSync(file)) break;
    const { data } = read(file, true);
    if (data.mcpServers !== undefined && (!data.mcpServers || typeof data.mcpServers !== "object" || Array.isArray(data.mcpServers))) {
      fail(`${file}: mcpServers must be a JSON object`);
    }
    for (const [name, entry] of Object.entries(data.mcpServers || {})) console.log(`${name}\t${summary(entry)}`);
    break;
  }
  case "mcp-get": {
    const [name] = rest;
    if (!name) fail("mcp-get needs <name>", 2);
    if (!fs.existsSync(file)) process.exit(3);
    const { data } = read(file, true);
    if (data.mcpServers !== undefined && (!data.mcpServers || typeof data.mcpServers !== "object" || Array.isArray(data.mcpServers))) {
      fail(`${file}: mcpServers must be a JSON object`);
    }
    if (!data.mcpServers || !(name in data.mcpServers)) process.exit(3);
    console.log(JSON.stringify(data.mcpServers[name]));
    break;
  }
  case "mcp-set": {
    const [name, json] = rest;
    if (!name || !json) fail("mcp-set needs <name> <entry-json>", 2);
    let entry;
    try {
      entry = JSON.parse(json);
    } catch (e) {
      fail(`entry is not valid JSON: ${e.message}`, 2);
    }
    const { data, style } = read(file, false);
    if (data.mcpServers !== undefined && (!data.mcpServers || typeof data.mcpServers !== "object" || Array.isArray(data.mcpServers))) {
      fail(`${file}: mcpServers must be a JSON object`);
    }
    if (!data.mcpServers) data.mcpServers = {};
    const before = data.mcpServers[name];
    const state = before === undefined ? "added" : JSON.stringify(before) === JSON.stringify(entry) ? "unchanged" : "replaced";
    console.log(`${name}\t${state}`);
    if (state !== "unchanged") {
      data.mcpServers[name] = entry;
      write(file, data, style, dry);
    }
    break;
  }
  case "mcp-remove": {
    const [name] = rest;
    if (!name) fail("mcp-remove needs <name>", 2);
    if (!fs.existsSync(file)) {
      console.log(`${name}\tabsent`);
      break;
    }
    const { data, style } = read(file, true);
    if (data.mcpServers !== undefined && (!data.mcpServers || typeof data.mcpServers !== "object" || Array.isArray(data.mcpServers))) {
      fail(`${file}: mcpServers must be a JSON object`);
    }
    if (!data.mcpServers || !(name in data.mcpServers)) {
      console.log(`${name}\tabsent`);
      break;
    }
    delete data.mcpServers[name];
    console.log(`${name}\tremoved`);
    write(file, data, style, dry);
    break;
  }
  default:
    fail(`unknown command '${cmd}'`, 2);
}
