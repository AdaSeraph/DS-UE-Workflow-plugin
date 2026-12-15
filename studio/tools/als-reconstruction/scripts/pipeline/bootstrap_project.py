"""Create an isolated UE 5.8 C++ project for ALS reconstruction work (filesystem step, not MCP).

Usage:
  py -3 bootstrap_project.py target     <ProjectDir> <ModuleName>   # ALS C++ only + declared input working copies + bridge
  py -3 bootstrap_project.py reference  <ProjectDir> <ModuleName>   # ALS at the pin WITH its content (evidence only) + bridge
  py -3 bootstrap_project.py inputs-pack                            # copy declared inputs to D:/ALSRecon/inputs/original
  py -3 bootstrap_project.py make-bundle <BundleDir>                # acceptance input bundle (no ALS architecture assets)
  ALSR_BUNDLE=<BundleDir> py -3 bootstrap_project.py target <ProjectDir> <ModuleName>   # target from a bundle

An acceptance bundle holds only what a reconstruction may receive: the ALS C++ module sources, config, resources and
plugin descriptor, the declared input originals and the extracted inputs, each listed with its sha256 in
bundle-manifest.json. make-bundle refuses any file whose package is a RECONSTRUCT item of the scope manifest, so a
session given only the bundle (and this repository) has no ALS Blueprint, AnimBP, Control Rig, blend space, montage or
level to copy. With ALSR_BUNDLE set, target mode reads from the bundle (manifest-checked) instead of the git checkout.

Rules enforced here:
- The ALS source checkout is only read. Its commit must equal reconstruction-inputs.json source.commit.
- A target receives from the ALS checkout only Source/, Config/, Resources/, ALS.uplugin and the files listed in
  reconstruction-inputs.json (sha256-verified). No other ALS content can reach a target through this script.
- Existing files are never overwritten unless they are byte-identical (idempotent re-run); a differing file stops the run.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.normpath(os.path.join(HERE, '..', '..'))
INPUTS_JSON = os.path.join(PKG, 'inputs', 'reconstruction-inputs.json')
BRIDGE_SRC = os.path.join(PKG, 'ALSAgentBridge')
ALS_SOURCE = os.environ.get('ALS_SOURCE', 'D:/ALSRecon/source/ALS-Refactored')
ORIGINALS = os.environ.get('ALSR_INPUTS', 'D:/ALSRecon/inputs/original')
ENGINE_ASSOCIATION = '{CF23AC08-420C-31B8-4FEA-A9AED913839B}'  # UE 5.8.3 at D:/EpicGames/UE_5.8 (same as ALSRefactored)
ALS_CODE_ITEMS = ['Source', 'Config', 'Resources', 'ALS.uplugin', 'LICENSE.md']


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def write_text(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        if open(path, encoding='utf-8').read() == text:
            return
        raise SystemExit(f'refusing to overwrite differing file: {path}')
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)


def copy_file(src, dst, expect_sha=None):
    if expect_sha and sha256(src) != expect_sha:
        raise SystemExit(f'sha256 mismatch for {src}')
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if os.path.exists(dst):
        if sha256(dst) == sha256(src):
            return False
        raise SystemExit(f'refusing to overwrite differing file: {dst}')
    shutil.copy2(src, dst)
    return True


def copy_tree(src, dst, skip_dirs=()):
    n = 0
    for root, dirs, files in os.walk(src):
        dirs[:] = [d for d in dirs if d not in skip_dirs]
        for fn in files:
            s = os.path.join(root, fn)
            n += copy_file(s, os.path.join(dst, os.path.relpath(s, src)))
    return n


def check_pin():
    inputs = json.load(open(INPUTS_JSON, encoding='utf-8'))
    head = subprocess.check_output(['git', '-C', ALS_SOURCE, 'rev-parse', 'HEAD'], text=True).strip()
    if head != inputs['source']['commit']:
        raise SystemExit(f'ALS checkout is at {head}, spec pins {inputs["source"]["commit"]}')
    dirty = subprocess.check_output(['git', '-C', ALS_SOURCE, 'status', '--porcelain'], text=True).strip()
    if dirty:
        raise SystemExit('ALS checkout has local modifications; the reference must stay pristine')
    return inputs


BUNDLE = os.environ.get('ALSR_BUNDLE')


def make_bundle(bundle_dir, inputs):
    scope = json.load(open(os.path.join(PKG, 'manifest', 'scope-manifest.json'), encoding='utf-8'))
    reconstruct = {i['source_path'] for i in scope['items'] if i['disposition'] == 'RECONSTRUCT'
                   and i['category'] not in ('cpp', 'config', 'plugin_descriptor')}
    files = {}

    def add(src, rel, expected=None):
        if rel.startswith('als-code/Content') or rel.startswith('inputs/original/Content'):
            package = '/ALS/' + rel.split('/Content/', 1)[1].rsplit('.', 1)[0]
            if package in reconstruct:
                raise SystemExit(f'{rel} is a RECONSTRUCT package ({package}); refused')
        copy_file(src, os.path.join(bundle_dir, *rel.split('/')), expected)
        files[rel] = sha256(src)
    for item in ALS_CODE_ITEMS:
        s = os.path.join(ALS_SOURCE, item)
        if os.path.isdir(s):
            for r, _, names in os.walk(s):
                for n in names:
                    full = os.path.join(r, n)
                    add(full, 'als-code/' + os.path.relpath(full, ALS_SOURCE).replace(os.sep, '/'))
        elif os.path.exists(s):
            add(s, 'als-code/' + item)
    for i in inputs['inputs']:
        add(os.path.join(ALS_SOURCE, i['file']), 'inputs/original/' + i['file'], i['sha256'])
    manifest = os.path.join(PKG, 'inputs', 'extracted-inputs.json')
    if os.path.exists(manifest):
        data = json.load(open(manifest, encoding='utf-8'))
        for e in data['inputs']:
            add(os.path.join(data['root'], *e['file'].split('/')), 'inputs/extracted/' + e['file'], e['sha256'])
    with open(os.path.join(bundle_dir, 'bundle-manifest.json'), 'w', encoding='utf-8') as f:
        json.dump({'source': inputs['source'], 'created': __import__('time').strftime('%Y-%m-%dT%H:%M:%S'),
                   'excludes': 'every RECONSTRUCT package of manifest/scope-manifest.json', 'files': files}, f, indent=1)
    return len(files)


def check_bundle():
    """Bundle mode: every listed file present with its sha256, pinned to the commit the inputs manifest names."""
    inputs = json.load(open(INPUTS_JSON, encoding='utf-8'))
    m = json.load(open(os.path.join(BUNDLE, 'bundle-manifest.json'), encoding='utf-8'))
    if m['source'].get('commit') != inputs['source']['commit']:
        raise SystemExit(f'bundle is from {m["source"].get("commit")}, spec pins {inputs["source"]["commit"]}')
    for rel, digest in m['files'].items():
        if sha256(os.path.join(BUNDLE, *rel.split('/'))) != digest:
            raise SystemExit(f'bundle file changed or missing: {rel}')
    return inputs


def project_files(project_dir, module, extra_plugins):
    plugins = [
        {'Name': 'ALS', 'Enabled': True},
        {'Name': 'ALSAgentBridge', 'Enabled': True, 'TargetAllowList': ['Editor']},
        {'Name': 'ModelContextProtocol', 'Enabled': True, 'TargetAllowList': ['Editor']},
        {'Name': 'ToolsetRegistry', 'Enabled': True, 'TargetAllowList': ['Editor']},
        {'Name': 'AllToolsets', 'Enabled': True, 'TargetAllowList': ['Editor']},
    ] + extra_plugins
    uproject = {
        'FileVersion': 3, 'EngineAssociation': ENGINE_ASSOCIATION, 'Category': '', 'Description': 'ALS reconstruction project',
        'Modules': [{'Name': module, 'Type': 'Runtime', 'LoadingPhase': 'Default'}],
        'Plugins': plugins,
    }
    write_text(os.path.join(project_dir, f'{module}.uproject'), json.dumps(uproject, indent='\t') + '\n')
    src = os.path.join(project_dir, 'Source')
    for kind, name in (('Game', module), ('Editor', module + 'Editor')):
        write_text(os.path.join(src, f'{name}.Target.cs'), f'''using UnrealBuildTool;

public class {name}Target : TargetRules
{{
	public {name}Target(TargetInfo Target) : base(Target)
	{{
		Type = TargetType.{kind};
		DefaultBuildSettings = BuildSettingsVersion.Latest;
		IncludeOrderVersion = EngineIncludeOrderVersion.Latest;
		ExtraModuleNames.Add("{module}");
	}}
}}
''')
    write_text(os.path.join(src, module, f'{module}.Build.cs'), f'''using UnrealBuildTool;

public class {module} : ModuleRules
{{
	public {module}(ReadOnlyTargetRules Target) : base(Target)
	{{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
		PublicDependencyModuleNames.AddRange(new[] {{ "Core", "CoreUObject", "Engine" }});
	}}
}}
''')
    write_text(os.path.join(src, module, f'{module}.cpp'), f'''#include "Modules/ModuleManager.h"

IMPLEMENT_PRIMARY_GAME_MODULE(FDefaultGameModuleImpl, {module}, "{module}");
''')
    for name, text in config_templates(module).items():
        write_text(os.path.join(project_dir, 'Config', name), text)


def config_templates(module):
    """The project config files bootstrap writes (also the baseline of acceptance_checks.py config)."""
    return {'DefaultEngine.ini': '''[/Script/EngineSettings.GameMapsSettings]
GameDefaultMap=/Engine/Maps/Templates/OpenWorld

[/Script/Engine.RendererSettings]
r.AllowStaticLighting=False
r.GenerateMeshDistanceFields=True
r.DynamicGlobalIlluminationMethod=1
r.ReflectionMethod=1

[/Script/WindowsTargetPlatform.WindowsTargetSettings]
DefaultGraphicsRHI=DefaultGraphicsRHI_DX12
''',
            'DefaultGame.ini': f'''[/Script/EngineSettings.GeneralProjectSettings]
ProjectName={module}
''',
            'DefaultEditor.ini': '''[/Script/UnrealEd.EditorLoadingSavingSettings]
bMonitorContentDirectories=False
'''}


def copy_als_code(project_dir):
    dst = os.path.join(project_dir, 'Plugins', 'ALS')
    n = 0
    for item in ALS_CODE_ITEMS:
        s = os.path.join(ALS_SOURCE, item)
        if os.path.isdir(s):
            n += copy_tree(s, os.path.join(dst, item))
        elif os.path.exists(s):
            n += copy_file(s, os.path.join(dst, item))
    return n


def copy_bridge(project_dir):
    return copy_tree(BRIDGE_SRC, os.path.join(project_dir, 'Plugins', 'ALSAgentBridge'),
                     skip_dirs=('Binaries', 'Intermediate'))


def inputs_pack(inputs):
    n = 0
    for i in inputs['inputs']:
        n += copy_file(os.path.join(ALS_SOURCE, i['file']), os.path.join(ORIGINALS, i['file']), i['sha256'])
    return n


def install_inputs(project_dir, inputs):
    n = 0
    for i in inputs['inputs']:
        src = os.path.join(ORIGINALS, i['file'])
        if sha256(src) != i['sha256']:
            raise SystemExit(f'original input changed: {src}')
        # Content/<rel> of the ALS plugin mount (/ALS/...) -> Plugins/ALS/Content/<rel>
        n += copy_file(src, os.path.join(project_dir, 'Plugins', 'ALS', i['file']))
    return n


def install_extracted(project_dir):
    """Data extracted from pinned evidence that builders import as files (inputs/extracted-inputs.json) ->
    <project>/ALSRInputs/<file>, sha256-checked. Returns the number of files copied."""
    manifest = os.path.join(PKG, 'inputs', 'extracted-inputs.json')
    if not os.path.exists(manifest):
        return 0
    data = json.load(open(manifest, encoding='utf-8'))
    root = os.path.join(BUNDLE, 'inputs', 'extracted') if BUNDLE else data['root']
    n = 0
    for e in data['inputs']:
        src = os.path.join(root, *e['file'].split('/'))
        if sha256(src) != e['sha256']:
            raise SystemExit(f'extracted input changed or missing: {src}')
        n += copy_file(src, os.path.join(project_dir, 'ALSRInputs', *e['file'].split('/')), e['sha256'])
    return n


def sync_bridge(project_dir):
    """Mirror the bridge source into a project (our own code: overwrite and delete stale files, never Binaries/Intermediate)."""
    dst_root = os.path.join(project_dir, 'Plugins', 'ALSAgentBridge')
    wanted = set()
    changed = 0
    for root, dirs, files in os.walk(BRIDGE_SRC):
        dirs[:] = [d for d in dirs if d not in ('Binaries', 'Intermediate')]
        for fn in files:
            s = os.path.join(root, fn)
            rel = os.path.relpath(s, BRIDGE_SRC)
            wanted.add(rel)
            d = os.path.join(dst_root, rel)
            if not os.path.exists(d) or sha256(d) != sha256(s):
                os.makedirs(os.path.dirname(d), exist_ok=True)
                shutil.copy2(s, d)
                changed += 1
    for sub in ('Source', 'Resources', 'Config'):
        base = os.path.join(dst_root, sub)
        for root, _, files in os.walk(base):
            for fn in files:
                rel = os.path.relpath(os.path.join(root, fn), dst_root)
                if rel not in wanted:
                    os.remove(os.path.join(root, fn))
                    changed += 1
    return changed


def main():
    mode = sys.argv[1]
    if mode == 'sync-bridge':
        print('bridge files updated:', sync_bridge(sys.argv[2]))
        return
    if mode == 'install-extracted':
        print('extracted inputs installed:', install_extracted(sys.argv[2]))
        return
    global ALS_SOURCE, ORIGINALS
    if BUNDLE and mode == 'target':
        inputs = check_bundle()
        ALS_SOURCE = os.path.join(BUNDLE, 'als-code')
        ORIGINALS = os.path.join(BUNDLE, 'inputs', 'original')
    else:
        inputs = check_pin()
    if mode == 'make-bundle':
        print('bundle files:', make_bundle(sys.argv[2], inputs), '->', sys.argv[2])
        return
    if mode == 'inputs-pack':
        print('copied', inputs_pack(inputs), 'input originals to', ORIGINALS)
        return
    project_dir, module = sys.argv[2], sys.argv[3]
    os.makedirs(project_dir, exist_ok=True)
    project_files(project_dir, module, [])
    print('ALS code files copied:', copy_als_code(project_dir))
    print('bridge files copied:', copy_bridge(project_dir))
    if mode == 'reference':
        print('ALS content copied (reference only):',
              copy_tree(os.path.join(ALS_SOURCE, 'Content'), os.path.join(project_dir, 'Plugins', 'ALS', 'Content')))
    elif mode == 'target':
        if not BUNDLE:
            inputs_pack(inputs)
        print('input working copies installed:', install_inputs(project_dir, inputs))
        print('extracted inputs installed:', install_extracted(project_dir))
    else:
        raise SystemExit('mode must be target, reference or inputs-pack')


if __name__ == '__main__':
    main()
