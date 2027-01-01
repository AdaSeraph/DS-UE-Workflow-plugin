import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath, pathToFileURL } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const studio = path.join(root, 'studio');

// The Host half registers one environment fact and only opens its service hook.
const host = await import(pathToFileURL(path.join(root, 'index.js')));
assert.equal(typeof host.apply, 'function');
let envRegistration;
host.apply({
  shellEnv: {
    register(registration) {
      envRegistration = registration;
    },
  },
});
assert.ok(envRegistration, 'host plugin did not register a shell env contributor');
assert.equal(envRegistration.name, 'ue-studio-runtime-root');
assert.ok(envRegistration.variables.DSH_UE_STUDIO_ROOT.description);
const envValue = envRegistration.resolve({}).DSH_UE_STUDIO_ROOT;
assert.equal(envValue, studio.replaceAll('\\', '/'));
assert.equal(fs.existsSync(envValue), true);

// The preset half adds exactly one prompt section.
const context = await import(pathToFileURL(path.join(root, 'context.js')));
let section;
context.apply({
  systemPrompt: {
    section(value) {
      section = value;
    },
  },
});
assert.equal(section.name, 'ue-studio-runtime');
assert.equal(section.interpolate, false);
assert.ok(section.text.includes(envValue), 'context does not include the runtime path');
assert.ok(section.text.includes('DSH_UE_STUDIO_ROOT'));
assert.ok(section.text.includes('agent_preset'));
assert.ok(section.text.includes('ue-studio-'));
assert.ok(section.text.includes('DSH preflight'));
assert.ok(section.text.includes('not active'));
assert.ok(section.text.includes('read_file') && section.text.includes('`read`'), 'context misses read_file -> read mapping');
assert.ok(section.text.includes('dsh-config'), 'context misses setup-mcp.sh dsh-config guidance');
assert.ok(section.text.includes('standalone') && section.text.includes('8011..8029'), 'context misses standalone CLI guardrail notes');
assert.ok(section.text.includes('als-agent-bridge') && section.text.includes('8012'), 'context misses als-agent-bridge MCP row');
assert.ok(section.text.includes('settings.json') && section.text.includes('statusline.sh'), 'context misses v2.0.0 removal note');

// Self-reference from a preset patch must resolve this package. This is the
// expression the generated presets use for their skill provider.
const baseUrl = pathToFileURL(path.join(root, 'presets', 'ue-studio.patch.yml'));
const requireFromPreset = createRequire(baseUrl);
const pkgPath = requireFromPreset.resolve('@adaseraph/dsh-ue-studio/package.json');
assert.equal(fs.realpathSync(pkgPath), fs.realpathSync(path.join(root, 'package.json')));
const skillsDir = path.join(path.dirname(pkgPath), 'studio', 'skills');
assert.equal(fs.existsSync(skillsDir), true);
assert.equal(fs.existsSync(path.join(skillsDir, 'start', 'SKILL.md')), true);
const contextExport = await import('@adaseraph/dsh-ue-studio/context');
assert.equal(typeof contextExport.apply, 'function');

console.log('js smoke: ok');
