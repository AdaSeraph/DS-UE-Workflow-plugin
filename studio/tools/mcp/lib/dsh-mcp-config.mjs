#!/usr/bin/env node
// dsh-mcp-config.mjs — generate DSH cordis.patch.yml rows or Settings JSON
// mcpServers entries for Unreal Studio MCP channels. Pure Node.js stdlib; writes nothing.
//
// Usage: node dsh-mcp-config.mjs [options]
//   --format <yaml|json>      output format (default: yaml)
//   --project <path>          .uproject file or directory containing exactly one
//   --channels <csv|all>      channels to emit (default: from state JSON if present, else
//                             unreal-mcp,animloco,als-agent-bridge)
//   --proxy                   emit unreal-mcp-proxy (stdio) instead of direct HTTP unreal-mcp
//   --port <n>                Epic server port (default: 8000, range 1..65535)
//   --als-port <n>            ALSAgentBridge port (default: 8012, range 8011..8029)
//   --animloco-port <n>       AnimLoco port (default: 8017, range 8011..8029)
//   --host-dir <dir>          anim-dump host clone directory (default: <projectDir>/.studio-mcp/unreal-mcp)
//   --engine <dir>            Unreal Engine root for --proxy (falls back to --pin-file)
//   --pin-file <path>         path to engine-path.local
//   --state <path>            DSH installer state JSON (default: $DSH_HOME/ue-studio-mcp-installer-state.json)
//   --ue-mcp-version <x.y.z>  ue-mcp package version pin (default: 1.4.11)
//   --platform <name>         win32|darwin|linux (proxy binary selection override)
//   --arch <name>             x64|arm64|aarch64 (proxy binary selection override)
//   -h, --help                print this text
// Exit: 0 ok, 1 missing prerequisite or invalid state JSON, 2 usage/validation error.

import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const DEFAULT_UE_MCP_VERSION = "1.4.11";
const ROW_IDS = {
  "unreal-mcp": "ue-studio-mcp-unreal",
  "unreal-mcp-proxy": "ue-studio-mcp-unreal-proxy",
  "ue-mcp": "ue-studio-mcp-ue-mcp",
  "anim-dump": "ue-studio-mcp-anim-dump",
  animloco: "ue-studio-mcp-animloco",
  "als-agent-bridge": "ue-studio-mcp-als-bridge",
};
const KNOWN_CHANNELS = new Set([
  "all",
  "epic",
  "vibeue",
  "unreal-mcp",
  "unreal-mcp-proxy",
  "ue-mcp",
  "uemcp",
  "blueprint-dump",
  "bpdump",
  "anim-dump",
  "animloco",
  "als-agent-bridge",
  "als-bridge",
]);
const YAML_BARE_SAFE = /^[A-Za-z0-9_./:-]+$/;
const YAML_RESERVED = /^(?:true|false|yes|no|on|off|null|~|y|n)$/i;
const YAML_NUMBER = /^(?:[+-]?(?:\d[\d_]*(?:\.[\d_]*)?|\.\d[\d_]*)(?:[eE][+-]?\d[\d_]*)?|[+-]?0[xXoObB][0-9A-Fa-f_]+|[+-]?\.(?:inf|nan)|[+-]?\d[\d_]*(?::[0-5]?\d)+(?:\.[\d_]*)?|---|\.\.\.)$/i;
const YAML_TIMESTAMP = /^\d{4}-\d{1,2}-\d{1,2}(?:(?:[Tt]|[ \t]+)\d{1,2}:\d{2}:\d{2}(?:\.\d+)?(?:[ \t]*(?:[Zz]|[+-]\d{1,2}(?::\d{2})?))?)?$/;
const ALLOWED_PLATFORMS = new Set(["win32", "darwin", "linux"]);
const ALLOWED_ARCHES = new Set(["x64", "arm64", "aarch64"]);

function fail(msg, code = 1) {
  process.stderr.write(`dsh-mcp-config: ${msg}\n`);
  process.exit(code);
}

function usage() {
  const lines = fs.readFileSync(new URL(import.meta.url), "utf8").split("\n").slice(1);
  for (const line of lines) {
    if (!line.startsWith("//")) break;
    process.stdout.write(line.replace(/^\/\/ ?/, "") + "\n");
  }
}

function parsePort(raw, flag, min, max) {
  const s = String(raw);
  if (!/^[1-9]\d*$/.test(s)) fail(`${flag} needs an integer without leading zeros (${min}..${max}), got '${raw}'`, 2);
  const n = Number(s);
  if (!Number.isInteger(n) || n < min || n > max) {
    fail(`${flag} must be in ${min}..${max}, got ${raw}`, 2);
  }
  return n;
}

function parseArgs(argv) {
  const opts = {
    format: "yaml",
    project: "",
    channels: "",
    channelsSet: false,
    proxy: false,
    port: 8000,
    portSet: false,
    alsPort: 8012,
    alsPortSet: false,
    animlocoPort: 8017,
    animlocoPortSet: false,
    hostDir: "",
    engine: "",
    pinFile: "",
    state: process.env.DSH_HOME
      ? path.join(process.env.DSH_HOME, "ue-studio-mcp-installer-state.json")
      : path.join(os.homedir(), ".dsh", "ue-studio-mcp-installer-state.json"),
    ueMcpVersion: DEFAULT_UE_MCP_VERSION,
    platform: process.platform,
    arch: process.arch,
  };

  const readVal = (i, flag, inline) => {
    if (inline !== null) return [inline, i];
    if (i + 1 >= argv.length) fail(`${flag} requires a value`, 2);
    return [argv[i + 1], i + 1];
  };

  for (let i = 0; i < argv.length; i++) {
    const arg = argv[i];
    if (arg === "-h" || arg === "--help") {
      usage();
      process.exit(0);
    }
    if (arg === "--proxy") {
      opts.proxy = true;
      continue;
    }
    const eq = arg.indexOf("=");
    const flag = eq >= 0 ? arg.slice(0, eq) : arg;
    const inline = eq >= 0 ? arg.slice(eq + 1) : null;
    let val;
    switch (flag) {
      case "--format":
        [val, i] = readVal(i, flag, inline);
        if (val !== "yaml" && val !== "json") fail(`--format must be 'yaml' or 'json', got '${val}'`, 2);
        opts.format = val;
        break;
      case "--project":
        [val, i] = readVal(i, flag, inline);
        opts.project = val;
        break;
      case "--channels":
        [val, i] = readVal(i, flag, inline);
        opts.channels = val;
        opts.channelsSet = true;
        break;
      case "--port":
        [val, i] = readVal(i, flag, inline);
        opts.port = parsePort(val, "--port", 1, 65535);
        opts.portSet = true;
        break;
      case "--als-port":
        [val, i] = readVal(i, flag, inline);
        opts.alsPort = parsePort(val, "--als-port", 8011, 8029);
        opts.alsPortSet = true;
        break;
      case "--animloco-port":
        [val, i] = readVal(i, flag, inline);
        opts.animlocoPort = parsePort(val, "--animloco-port", 8011, 8029);
        opts.animlocoPortSet = true;
        break;
      case "--host-dir":
        [val, i] = readVal(i, flag, inline);
        opts.hostDir = val;
        break;
      case "--engine":
        [val, i] = readVal(i, flag, inline);
        opts.engine = val;
        break;
      case "--pin-file":
        [val, i] = readVal(i, flag, inline);
        opts.pinFile = val;
        break;
      case "--state":
        [val, i] = readVal(i, flag, inline);
        opts.state = val;
        break;
      case "--ue-mcp-version":
        [val, i] = readVal(i, flag, inline);
        if (!/^\d+\.\d+\.\d+$/.test(val)) fail(`--ue-mcp-version needs x.y.z, got '${val}'`, 2);
        opts.ueMcpVersion = val;
        break;
      case "--platform":
        [val, i] = readVal(i, flag, inline);
        if (!ALLOWED_PLATFORMS.has(val)) fail(`--platform must be win32|darwin|linux, got '${val}'`, 2);
        opts.platform = val;
        break;
      case "--arch":
        [val, i] = readVal(i, flag, inline);
        if (!ALLOWED_ARCHES.has(val)) fail(`--arch must be x64|arm64|aarch64, got '${val}'`, 2);
        opts.arch = val;
        break;
      default:
        fail(`unknown option '${arg}' (see --help)`, 2);
    }
  }
  return opts;
}

function normalizeDisplayPath(p) {
  if (/^[A-Za-z]:\\/.test(p)) return p.replace(/\\/g, "/");
  return p;
}

function joinSubpath(base, ...parts) {
  const norm = normalizeDisplayPath(base).replace(/\/+$/, "");
  if (/^[A-Za-z]:\//.test(norm)) return [norm, ...parts].join("/");
  return path.join(base, ...parts);
}

function resolveUproject(explicitPath) {
  const isWinAbs = /^[A-Za-z]:[\\/]/.test(explicitPath);
  if (explicitPath) {
    if (isWinAbs && !fs.existsSync(explicitPath)) {
      if (!explicitPath.toLowerCase().endsWith(".uproject")) {
        fail(`--project directory does not exist: ${explicitPath}`);
      }
      return { uproject: normalizeDisplayPath(explicitPath), projectDir: path.posix.dirname(normalizeDisplayPath(explicitPath)) };
    }
    let target = path.resolve(explicitPath);
    if (fs.existsSync(target) && fs.statSync(target).isDirectory()) {
      const matches = fs.readdirSync(target).filter((f) => f.toLowerCase().endsWith(".uproject"));
      if (matches.length !== 1) fail(`expected exactly one .uproject in ${target}, found ${matches.length}`);
      target = path.join(target, matches[0]);
    }
    if (!target.toLowerCase().endsWith(".uproject")) {
      fail(`--project must name a .uproject file or its directory, got '${explicitPath}'`, 2);
    }
    return { uproject: normalizeDisplayPath(target), projectDir: normalizeDisplayPath(path.dirname(target)) };
  }
  const cwd = process.cwd();
  const matches = fs.readdirSync(cwd).filter((f) => f.toLowerCase().endsWith(".uproject"));
  if (matches.length === 1) {
    const target = path.join(cwd, matches[0]);
    return { uproject: normalizeDisplayPath(target), projectDir: normalizeDisplayPath(cwd) };
  }
  return { uproject: "", projectDir: "" };
}

function readStateServers(statePath) {
  if (!statePath || !fs.existsSync(statePath)) return {};
  let text = fs.readFileSync(statePath, "utf8");
  if (text.startsWith("\uFEFF")) text = text.slice(1);
  if (!text.trim()) return {};
  let data;
  try {
    data = JSON.parse(text);
  } catch (e) {
    fail(`${statePath} is not valid JSON: ${e.message}`);
  }
  if (!data || typeof data !== "object" || Array.isArray(data)) {
    fail(`${statePath} does not hold a JSON object`);
  }
  if (data.mcpServers === undefined) return {};
  if (!data.mcpServers || typeof data.mcpServers !== "object" || Array.isArray(data.mcpServers)) {
    fail(`${statePath}: mcpServers must be a JSON object`);
  }
  return data.mcpServers;
}

function extractUrlPort(url) {
  if (typeof url !== "string") return null;
  const m = url.match(/^https?:\/\/(?:127\.0\.0\.1|localhost):(\d+)(?:\/|$)/i);
  return m ? Number(m[1]) : null;
}

function readEngineRoot(opts) {
  if (opts.engine) return normalizeDisplayPath(opts.engine);
  if (opts.pinFile && fs.existsSync(opts.pinFile)) {
    const lines = fs.readFileSync(opts.pinFile, "utf8").split(/\r?\n/);
    const hit = lines.map((l) => l.trim()).find((l) => l && !l.startsWith("#"));
    if (hit) return normalizeDisplayPath(hit);
  }
  return "";
}

function resolveProxyBinary(engineRoot, platform, arch) {
  let root = engineRoot.replace(/\/+$/, "");
  if (fs.existsSync(root)) {
    if (!fs.existsSync(path.join(root, "Engine")) && fs.existsSync(path.join(root, "..", "Engine"))) {
      root = normalizeDisplayPath(path.resolve(root, ".."));
    }
  }
  let platDir = "Linux";
  let exe = "unreal_mcp_proxy";
  if (platform === "win32") {
    platDir = "Win64";
    exe = "unreal_mcp_proxy.exe";
  } else if (platform === "darwin") {
    platDir = "Mac";
  } else if (arch === "arm64" || arch === "aarch64") {
    platDir = "LinuxArm64";
  }
  return joinSubpath(root, "Engine", "Plugins", "Experimental", "ModelContextProtocol", "Extras", "Proxy", "Bin", platDir, exe);
}

function expandServerList(opts, stateServers) {
  const ordered = [];
  const addUnique = (name) => {
    if (!ordered.includes(name)) ordered.push(name);
  };

  let rawTokens;
  if (opts.channelsSet) {
    if (opts.channels === "") fail("--channels cannot be empty", 2);
    rawTokens = [];
    for (const part of opts.channels.split(",")) {
      const tok = part.trim();
      if (!tok) fail(`empty channel entry in --channels '${opts.channels}'`, 2);
      rawTokens.push(tok);
    }
    if (rawTokens.length === 0) fail("--channels cannot be empty", 2);
  } else if (Object.keys(stateServers).length > 0) {
    rawTokens = Object.keys(stateServers);
  } else {
    rawTokens = ["unreal-mcp", "animloco", "als-agent-bridge"];
  }

  for (const tok of rawTokens) {
    if (!KNOWN_CHANNELS.has(tok)) {
      fail(`unknown channel '${tok}' (valid: epic, vibeue, unreal-mcp, unreal-mcp-proxy, ue-mcp, animloco, als-agent-bridge, anim-dump, blueprint-dump, all)`, 2);
    }
    switch (tok) {
      case "all":
        addUnique(opts.proxy ? "unreal-mcp-proxy" : "unreal-mcp");
        addUnique("ue-mcp");
        addUnique("anim-dump");
        addUnique("animloco");
        addUnique("als-agent-bridge");
        break;
      case "epic":
      case "vibeue":
      case "unreal-mcp":
        addUnique(opts.proxy ? "unreal-mcp-proxy" : "unreal-mcp");
        break;
      case "unreal-mcp-proxy":
        addUnique("unreal-mcp-proxy");
        break;
      case "ue-mcp":
      case "uemcp":
        addUnique("ue-mcp");
        break;
      case "anim-dump":
        addUnique("anim-dump");
        break;
      case "animloco":
        addUnique("animloco");
        break;
      case "als-agent-bridge":
      case "als-bridge":
        addUnique("als-agent-bridge");
        break;
      case "blueprint-dump":
      case "bpdump":
        process.stderr.write("dsh-mcp-config: note: blueprint-dump has no MCP server (console commands only); skipped.\n");
        break;
    }
  }

  // Never emit both direct HTTP and stdio proxy together.
  if (ordered.includes("unreal-mcp-proxy") && ordered.includes("unreal-mcp")) {
    ordered.splice(ordered.indexOf("unreal-mcp"), 1);
  }
  return ordered;
}

function validateEnv(serverName, env) {
  if (env === undefined) return undefined;
  if (!env || typeof env !== "object" || Array.isArray(env)) {
    fail(`installer state '${serverName}'.env must be a JSON object`, 1);
  }
  return env;
}

function buildEntry(name, opts, stateServers, proj) {
  const existing = stateServers[name];
  if (name === "unreal-mcp") {
    const port = opts.portSet ? opts.port : (extractUrlPort(existing?.url) ?? opts.port);
    return {
      transport: "streamable-http",
      url: `http://127.0.0.1:${port}/mcp`,
      disabled: true,
    };
  }
  if (name === "animloco") {
    const statePort = extractUrlPort(existing?.url);
    if (!opts.animlocoPortSet && statePort !== null && (statePort < 8011 || statePort > 8029)) {
      fail(`installer state 'animloco' port ${statePort} is outside isolated range 8011..8029`, 2);
    }
    const port = opts.animlocoPortSet ? opts.animlocoPort : (statePort ?? opts.animlocoPort);
    return {
      transport: "streamable-http",
      url: `http://127.0.0.1:${port}/mcp`,
      disabled: true,
    };
  }
  if (name === "als-agent-bridge") {
    const statePort = extractUrlPort(existing?.url);
    if (!opts.alsPortSet && statePort !== null && (statePort < 8011 || statePort > 8029)) {
      fail(`installer state 'als-agent-bridge' port ${statePort} is outside isolated range 8011..8029`, 2);
    }
    const port = opts.alsPortSet ? opts.alsPort : (statePort ?? opts.alsPort);
    return {
      transport: "streamable-http",
      url: `http://127.0.0.1:${port}/mcp`,
      disabled: true,
    };
  }
  if (name === "unreal-mcp-proxy") {
    if (existing && typeof existing.command === "string" && existing.command) {
      const entry = {
        transport: "stdio",
        command: existing.command,
        args: Array.isArray(existing.args) ? existing.args : [],
        disabled: true,
      };
      const env = validateEnv(name, existing.env);
      if (env) entry.env = env;
      if (typeof existing.cwd === "string" && existing.cwd) entry.cwd = existing.cwd;
      return { entry, comment: "" };
    }
    const engineRoot = readEngineRoot(opts);
    if (!engineRoot) {
      fail("unreal-mcp-proxy requires --engine <UE root> (or an existing unreal-mcp-proxy entry in installer state)");
    }
    const bin = resolveProxyBinary(engineRoot, opts.platform, opts.arch);
    process.stderr.write(
      `dsh-mcp-config: note: unreal-mcp-proxy flags are engine-build-specific; run 'setup-mcp.sh epic --proxy --engine <UE root>' to populate exact args in installer state.\n`
    );
    return {
      entry: {
        transport: "stdio",
        command: bin,
        args: [],
        disabled: true,
      },
      comment: "Verify/populate exact proxy args by running setup-mcp.sh epic --proxy (reads installer state).",
    };
  }
  if (name === "ue-mcp") {
    if (!opts.project && existing && typeof existing.command === "string" && existing.command) {
      const entry = {
        transport: "stdio",
        command: existing.command,
        args: Array.isArray(existing.args) ? existing.args : [],
        disabled: true,
      };
      const env = validateEnv(name, existing.env);
      if (env) entry.env = env;
      if (typeof existing.cwd === "string" && existing.cwd) entry.cwd = existing.cwd;
      return entry;
    }
    if (!proj.uproject) {
      fail("channel 'ue-mcp' requires --project <path to .uproject> (or a single *.uproject in the current directory)");
    }
    return {
      transport: "stdio",
      command: "npx",
      args: ["-y", "--min-release-age=0", `ue-mcp@${opts.ueMcpVersion}`, proj.uproject],
      disabled: true,
    };
  }
  if (name === "anim-dump") {
    if (!opts.hostDir && existing && typeof existing.command === "string" && existing.command) {
      const entry = {
        transport: "stdio",
        command: existing.command,
        args: Array.isArray(existing.args) ? existing.args : [],
        disabled: true,
      };
      const env = validateEnv(name, existing.env);
      if (env) entry.env = env;
      if (typeof existing.cwd === "string" && existing.cwd) entry.cwd = existing.cwd;
      return entry;
    }
    const baseHost = opts.hostDir
      ? (/^[A-Za-z]:[\\/]/.test(opts.hostDir) ? normalizeDisplayPath(opts.hostDir) : normalizeDisplayPath(path.resolve(opts.hostDir)))
      : joinSubpath(proj.projectDir || process.cwd(), ".studio-mcp", "unreal-mcp");
    return {
      transport: "stdio",
      command: "uv",
      args: ["--directory", joinSubpath(baseHost, "Python"), "run", "unreal_mcp_server.py"],
      disabled: true,
    };
  }
  fail(`unhandled channel '${name}'`, 1);
}

function yamlScalar(val) {
  const s = String(val);
  if (
    s.length === 0 ||
    s === "-" ||
    s.trim() !== s ||
    !YAML_BARE_SAFE.test(s) ||
    YAML_RESERVED.test(s) ||
    YAML_NUMBER.test(s) ||
    YAML_TIMESTAMP.test(s) ||
    s.includes(": ") ||
    s.endsWith(":") ||
    s.includes("#")
  ) {
    return JSON.stringify(s)
      .replace(/\u0085/g, "\\u0085")
      .replace(/\u2028/g, "\\u2028")
      .replace(/\u2029/g, "\\u2029");
  }
  return s;
}

function renderYaml(records) {
  const out = [
    "# Generated by setup-mcp.sh dsh-config. Enable rows in DSH Plugins after starting Unreal Editor.",
    "- insert:",
  ];
  for (const { serverName, entry, comment } of records) {
    const id = ROW_IDS[serverName] || `ue-studio-mcp-${serverName}`;
    if (comment) out.push(`    # ${comment}`);
    out.push(`    - id: ${yamlScalar(id)}`);
    out.push("      name: '@deepseek-ai/dsh-mcp-manager/server'");
    out.push("      disabled: true");
    out.push("      config:");
    out.push(`        serverName: ${yamlScalar(serverName)}`);
    out.push(`        transport: ${yamlScalar(entry.transport)}`);
    if (entry.transport === "streamable-http") {
      out.push(`        url: ${yamlScalar(entry.url)}`);
    } else {
      out.push(`        command: ${yamlScalar(entry.command)}`);
      if (!entry.args || entry.args.length === 0) {
        out.push("        args: []");
      } else {
        out.push("        args:");
        for (const a of entry.args) out.push(`          - ${yamlScalar(a)}`);
      }
      if (entry.cwd) out.push(`        cwd: ${yamlScalar(entry.cwd)}`);
      if (entry.env && Object.keys(entry.env).length > 0) {
        out.push("        env:");
        for (const [k, v] of Object.entries(entry.env)) {
          out.push(`          ${yamlScalar(k)}: ${yamlScalar(v)}`);
        }
      }
    }
    out.push("");
  }
  while (out.length > 0 && out[out.length - 1] === "") out.pop();
  return out.join("\n") + "\n";
}

function main() {
  const opts = parseArgs(process.argv.slice(2));
  const stateServers = readStateServers(opts.state);
  const proj = resolveUproject(opts.project);
  const serverNames = expandServerList(opts, stateServers);
  if (serverNames.length === 0) fail("no MCP server entries selected (blueprint-dump has no MCP server)", 1);

  const records = [];
  for (const name of serverNames) {
    const built = buildEntry(name, opts, stateServers, proj);
    if (built && "entry" in built) {
      records.push({ serverName: name, entry: built.entry, comment: built.comment || "" });
    } else {
      records.push({ serverName: name, entry: built, comment: "" });
    }
  }

  const animRec = records.find((r) => r.serverName === "animloco");
  const alsRec = records.find((r) => r.serverName === "als-agent-bridge");
  if (animRec && alsRec && animRec.entry.url === alsRec.entry.url) {
    const dupPort = extractUrlPort(animRec.entry.url);
    fail(`port collision: animloco and als-agent-bridge cannot share port ${dupPort} (use distinct ports in 8011..8029)`, 2);
  }

  if (opts.format === "yaml") {
    process.stdout.write(renderYaml(records));
  } else {
    const mcpServers = {};
    for (const { serverName, entry } of records) mcpServers[serverName] = entry;
    process.stdout.write(JSON.stringify({ mcpServers }, null, 2) + "\n");
  }
}

main();
