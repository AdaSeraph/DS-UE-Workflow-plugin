"""Mutation check of the offline gate tests: each entry reverts one rule in a temporary copy of the package and runs
test_gates.py there; every mutant must be caught (a gate that has never been seen failing is not a gate).

Run: py -3 tools/als-reconstruction/tests/mutation_check.py      (exit code 1 if any mutant is not caught)"""
import os
import shutil
import subprocess
import sys
import tempfile

PKG = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
MUTANTS = {
    'no construction-output compare': ('scripts/pipeline/semantic_diff.py',
        "            if eo or ao:\n", "            if False:\n"),
    'owners deleted parents first': ('scripts/pipeline/pipeline.py',
        "for pkg in sorted(blocked, key=lambda p: -index[p]):", "for pkg in sorted(blocked, key=lambda p: index[p]):"),
    'no STALE checkpoint before delete': ('scripts/pipeline/pipeline.py',
        "            self.mark_dependents_stale(plan, owner['source'])\n            self.save_state()\n",
        "            self.state['items'][owner['source']]['status'] = 'PASS'\n"),
    'non-pipeline owner deleted anyway': ('scripts/pipeline/pipeline.py',
        "or prev.get('target') != pkg or not prev.get('recipe_sha')", "or prev.get('target') != pkg"),
    'UCS list used to drop authored values': ('scripts/pipeline/normalize_levels.py',
        "            cprops = _filter_props(sub.get('props') or {}, record,",
        "            cprops = _filter_props({k: v for k, v in (sub.get('props') or {}).items() if k.split('@')[0] not in (c.get('ucs_modified') or [])}, record,"),
    'all component subobjects as construction output': ('scripts/pipeline/normalize_levels.py',
        "        if f'.{cname}.{s[\"name\"]}' in referenced:", "        if True:"),
    'cycle partner marked stale': ('scripts/pipeline/pipeline.py',
        "        partners = cycle_partners(plan, source)", "        partners = set()"),
    'load-changed values kept as stored': ('scripts/pipeline/normalize_levels.py',
        "        _settle_on_load(norm, recipe, postload, record)\n", "        pass\n"),
    'evidence-only change rebuilt': ('scripts/pipeline/pipeline.py', "if is_built(prev.get('status')) and prev.get('build_sha') == bh and exists and not rebuild:", "if False:"),
    'runtime: sweep not compared': ('scripts/pipeline/runtime_tests.py', "        if sw_a is not None or sw_b is not None:", "        if False:"),
    'runtime: compiled transitions not compared': ('scripts/pipeline/runtime_tests.py', "        if bt_a is not None or bt_b is not None:", "        if False:"),
    'runtime: paths not mapped': ('scripts/pipeline/runtime_tests.py', "    return PATH_RE.sub(", "    return text if True else PATH_RE.sub("),
    'level: packaging not compared': ('scripts/pipeline/semantic_diff.py', "        if 'external' in e and bool(e['external']) != bool(a.get('external', False)):", "        if False:"),
    'level: nav data not compared': ('scripts/pipeline/semantic_diff.py', "        if ('navmesh' in e or 'navmesh' in a) and e.get('navmesh') != a.get('navmesh'):", "        if False:"),
    'runtime: envelope never exceeded': ('scripts/pipeline/runtime_tests.py', "            elif mag > env[key] + 1e-9:", "            elif False:"),
    'runtime: platform motion not required': ('scripts/pipeline/runtime_tests.py', "            if change is None or change < e['min']:", "            if False:"),
    'crashed item retried': ('scripts/pipeline/pipeline.py',
        "and not retry_crashed:", "and False:"),
    'metasound: edges not compared': ('scripts/pipeline/semantic_diff.py',
        "    for section in ('class_name', 'document_version', 'interfaces', 'edges'):",
        "    for section in ('class_name', 'document_version', 'interfaces'):"),
    'metasound: nodes not compared': ('scripts/pipeline/semantic_diff.py',
        "    for section in ('inputs', 'outputs', 'variables', 'nodes'):", "    for section in ('inputs', 'outputs', 'variables'):"),
    'D-11: any variable node name accepted': ('scripts/pipeline/semantic_diff.py',
        "        if entry and (mapping.get(var) or {}).get('verified') and node.get('name') == derived:", "        if True:"),
    'heightmap: mip 0 normals not compared': ('scripts/pipeline/semantic_diff.py',
        "                    normals_diff(d, tw, e_t, a_t)", "                    pass"),
    'heightmap: outer-edge normal texels ignored': ('scripts/pipeline/semantic_diff.py',
        "              if (e[2 * i], e[2 * i + 1]) != (a[2 * i], a[2 * i + 1])]",
        "              if (e[2 * i], e[2 * i + 1]) != (a[2 * i], a[2 * i + 1]) and not (i % w in (0, w - 1) or i // w in (0, h - 1))]"),
    'heightmap: one-step normal differences ignored': ('scripts/pipeline/semantic_diff.py',
        "              if (e[2 * i], e[2 * i + 1]) != (a[2 * i], a[2 * i + 1])]",
        "              if max(abs(e[2 * i] - a[2 * i]), abs(e[2 * i + 1] - a[2 * i + 1])) > 1]"),
    'landscape: lower mips not compared': ('scripts/pipeline/semantic_diff.py',
        "                    heightmap_mips_diff(d, tw, e_t, a_t)", "                    pass"),
    'heightmap: mips past the last LOD not compared': ('scripts/pipeline/semantic_diff.py',
        "    for e_m, a_m in zip(em, am):", "    for e_m, a_m in [x for x in zip(em, am) if x[0]['mip'] <= 5]:"),
    'heightmap: one-unit mip height differences ignored': ('scripts/pipeline/semantic_diff.py',
        "              if eh[2 * i:2 * i + 2] != ah[2 * i:2 * i + 2]]",
        "              if abs(((eh[2 * i] << 8) | eh[2 * i + 1]) - ((ah[2 * i] << 8) | ah[2 * i + 1])) > 1]"),
    'heightmap texture settings reported as a deviation': ('scripts/pipeline/semantic_diff.py',
        "                        d.add(f'{where}/landscape/heightmap_textures/{role}', f'heightmap texture settings differ: {changed}', e_s, a_s)",
        "                        d.items.append({'where': where, 'what': 'texture settings', 'deviation': 'D-10'})"),
    'D-7: accepted exception applied to the field anywhere': ('scripts/pipeline/semantic_diff.py',
        "                    entry = ACCEPTED.get((self.package, where, k))",
        "                    entry = next((e for (pk, w, f), e in ACCEPTED.items() if f == k), None)"),
    'D-11: name accepted without a verified mapping': ('scripts/pipeline/semantic_diff.py',
        "        if entry and (mapping.get(var) or {}).get('verified') and node.get('name') == derived:",
        "        if entry and node.get('name') == derived:"),
    'D-11: unverified mapping not reported': ('scripts/pipeline/semantic_diff.py',
        "        if not m['verified']:", "        if False:"),
    'landscape: actor values not compared': ('scripts/pipeline/semantic_diff.py',
        "            if 'actor_values' in el_:", "            if False:"),
    'landscape: components not compared': ('scripts/pipeline/semantic_diff.py',
        "            if 'components' in el_:", "            if False:"),
    'landscape: edit layer weightmap allocations not compared': ('scripts/pipeline/semantic_diff.py',
        "                return [(x['name'], x.get('weightmap_allocations'), ", "                return [(x['name'], "),
    'landscape: engine texture settings not compared': ('scripts/pipeline/semantic_diff.py',
        "            if 'heightmap_texture_settings' in el_:", "            if False:"),
    'open deviation counted as PASS': ('scripts/pipeline/pipeline.py',
        "    return OPEN_DEVIATION if all(d.get('deviation') for d in diffs) else 'FAIL'", "    return 'PASS'"),
    'runtime: audio not compared': ('scripts/pipeline/runtime_tests.py',
        "    compare_audio(out, ref, tgt, scen, tolerance)", "    pass"),
    'runtime: decals not compared': ('scripts/pipeline/runtime_tests.py',
        "            if ka != kb:", "            if False:"),
    'runtime: required decals not enforced': ('scripts/pipeline/runtime_tests.py',
        "        if scen.get('require_decals') and len(decals) < scen['require_decals']:", "        if False:"),
    'runtime: AI movement not required': ('scripts/pipeline/runtime_tests.py',
        "                if moved is None or moved < e['min_cm']:", "                if False:"),
    'runtime: required sounds not enforced': ('scripts/pipeline/runtime_tests.py',
        "            if played < want.get('min', 1):", "            if False:"),
    'rig hierarchy not compared': ('scripts/pipeline/semantic_diff.py',
        "        rig_hierarchy(d, expected, actual)\n", "        pass\n"),
    'rig hierarchy compared within tolerance': ('scripts/pipeline/semantic_diff.py',
        "                if e[key].get(field) != a[key].get(field):", "                if e[key].get(field).split()[:1] != a[key].get(field).split()[:1]:"),
    'runtime: harness 2 not applied': ('scripts/pipeline/runtime_tests.py',
        "    if scen.get('harness', 1) >= 2:", "    if False:"),
    'core protocol: frames on one side only ignored': ('scripts/acceptance/core_protocol.py',
        "            return f, ['frame present on one side only']", "            continue"),
    'core protocol: frame delta not compared': ('scripts/acceptance/core_protocol.py',
        "            out[k] = (row.get('wt') or '').split()[1:2]", "            out[k] = None"),
    'D-12 v2: lag stratification ignored': ('scripts/acceptance/d12_protocol_v2.py',
        "            strat = cond in ep.get('stratify_by_lag', [])", "            strat = False"),
    'D-12 v2: equivalence judged on the point estimate': ('scripts/acceptance/d12_protocol_v2.py',
        "        if -margin < lo and hi < margin:", "        if -margin < d < margin:"),
    'D-12 v2: rare events by the session t interval': ('scripts/acceptance/d12_protocol_v2.py',
        "            if ep.get('method') == 'newcombe':", "            if False:"),
    'runtime: unexplained control rotation change not flagged': ('scripts/pipeline/runtime_tests.py',
        "        if key in last and t['cr'] != last[key] and \\", "        if False and \\"),
    'runtime: viewport input allowed in measured runs': ('scripts/pipeline/runtime_tests.py',
        "    if scen.get('allow_viewport_input'):", "    if True:"),
    'core v2: physics step records not compared': ('scripts/acceptance/core_protocol_v2.py',
        "        sa, sb = step_rows(a), step_rows(b)", "        sa, sb = [], []"),
    'core v2: simulating body velocities excluded': ('scripts/acceptance/core_protocol_v2.py',
        "    if body in simulating(row):", "    if False:"),
    'core v2: transition window ignored': ('scripts/acceptance/core_protocol_v2.py',
        "    return any(s - TRANSITION_BEFORE <= f <= s for s in windows)", "    return False"),
    'core v2: physics-contact frames excluded': ('scripts/acceptance/core_protocol_v2.py',
        "    if row.get('mce') in PHYSICS_CONTACT:", "    if False:"),
    'core v2: body transforms not compared': ('scripts/acceptance/core_protocol_v2.py',
        "            if ta != tb:", "            if False:"),
    'core v2: invalid runs counted': ('scripts/acceptance/core_protocol_v2.py',
        "    if harness_issues(result):", "    if False:"),
    'core v2: target step issues not compared': ('scripts/acceptance/core_protocol_v2.py',
        "    if step_issues(a) != step_issues(b):", "    if False:"),
    'core v2: target step issue treated as invalid': ('scripts/acceptance/core_protocol_v2.py',
        "    return [i for i in result.get('issues') or [] if not i.startswith('frame ')]", "    return list(result.get('issues') or [])"),
    'core v2: too few runs outranks a known failure': ('scripts/acceptance/core_protocol_v2.py',
        "    out['verdict'] = 'FAIL' if failed else ('INCONCLUSIVE' if not enough else 'PASS')",
        "    out['verdict'] = 'INCONCLUSIVE' if not enough else ('FAIL' if failed else 'PASS')"),
    'core v2: reference anomalies dropped': ('scripts/acceptance/core_protocol_v2.py',
        "            out['anomalies'] += [dict(x, a=a, b=b) for x in an]", "            pass"),
    'core v2: wall clock compared': ('scripts/acceptance/core_protocol_v2.py',
        "FRAME_FIELDS = ['xb',", "FRAME_FIELDS = ['wc', 'xb',"),
    'core v2: control rotation not compared': ('scripts/acceptance/core_protocol_v2.py',
        "FRAME_FIELDS = ['xb', 'cr',", "FRAME_FIELDS = ['xb',"),
    'D-12 v3: effective settings not verified': ('scripts/acceptance/d12_protocol_v3.py',
        "        if n.get('packet_simulation', '') != expected_text:", "        if False:"),
    'D-12 v3: pacing mean not verified': ('scripts/acceptance/d12_protocol_v3.py',
        "        if not (c['mean_ms_range'][0] <= mean <= c['mean_ms_range'][1]):", "        if False:"),
    'D-12 v3: long frames not verified': ('scripts/acceptance/d12_protocol_v3.py',
        "        if long:", "        if False:"),
    'D-12 v3: unverified runs counted valid': ('scripts/acceptance/d12_protocol_v3.py',
        "            pm['valid'] = False", "            pm['valid'] = pm.get('valid')"),
    'D-12 v3: early turns not counted': ('scripts/acceptance/d12_protocol_v3.py',
        "        sp['phase_early'] = 1.0 if sp['phase'] <= -1 else 0.0", "        sp['phase_early'] = 0.0"),
    'D-12 v3: unexpected lags not listed': ('scripts/acceptance/d12_protocol_v3.py',
        "            if pm.get('phase_early') or lag != want:", "            if pm.get('phase_early'):"),
    'footsteps spawn observed in the first-render race window': ('scripts/pipeline/runtime_tests.py',
        "             observe(9, 'spawn', bones=False)]", "             observe(4, 'spawn', bones=False)]"),
    'first-render race window narrowed': ('scripts/pipeline/runtime_tests.py',
        "RENDER_RACE_WINDOW = (3, 7)", "RENDER_RACE_WINDOW = (5, 7)"),
    'skeleton sanitized during async builds': ('ALSAgentBridge/Source/ALSAgentBridge/Private/ALSBridgeAssetBuilder.cpp',
        '\t{\n\t\tFinishAsyncBuilds();\n\t\tSkeleton->Modify();\n\t\tTArray<FName> Curves;', '\t{\n\t\tSkeleton->Modify();\n\t\tTArray<FName> Curves;'),
    'SaveAssets saves during async builds': ('ALSAgentBridge/Source/ALSAgentBridge/Private/ALSBridgeAssetToolset.cpp',
        '\tFAssetCompilingManager::Get().FinishAllCompilation();\n\tif (Packages.Num() && !UEditorLoadingAndSavingUtils::SavePackages(Packages, /*bOnlyDirty*/ false))', '\tif (Packages.Num() && !UEditorLoadingAndSavingUtils::SavePackages(Packages, /*bOnlyDirty*/ false))'),
    'cycle second pass skipped': ('scripts/pipeline/run_resilient.py',
        "            out.append(it)", "            pass"),
    'cycle second pass ignores partner status': ('scripts/pipeline/run_resilient.py',
        "        if all(is_built(state.get('items', {}).get(p, {}).get('status')) for p in partners):", "        if True:"),
    'cycle partners not reloaded': ('scripts/pipeline/pipeline.py',
        "            if p in by_source and is_built(state['items'].get(p, {}).get('status'))]", "            if False]"),
    'sequence properties reset during async builds': ('ALSAgentBridge/Source/ALSAgentBridge/Private/ALSBridgeAssetBuilder.cpp',
        '\t\t\tController.RemoveAllCurvesOfType(ERawCurveTrackTypes::RCT_Float);\n\t\t}\n\t\tFinishAsyncBuilds();\n', '\t\t\tController.RemoveAllCurvesOfType(ERawCurveTrackTypes::RCT_Float);\n\t\t}\n'),
    'modifier output reconciled during async builds': ('ALSAgentBridge/Source/ALSAgentBridge/Private/ALSBridgeAssetBuilder.cpp',
        '\t\t\tFinishAsyncBuilds();\n\t\t\tReconcileModifierOutput(', '\t\t\tReconcileModifierOutput('),
    'cycle partners saved instead of reloaded': ('scripts/pipeline/pipeline.py',
        "                r = self.mcp.bridge(AS, 'DiscardAndReloadAssets', {'assetPaths': partners})", "                r = self.mcp.bridge(AS, 'SaveAssets', {'assetPaths': partners})"),
    'idempotence counts an empty cycle pass': ('scripts/pipeline/acceptance_checks.py',
        "    empty = ('crashed on: []', 'cycle second pass: []')", "    empty = ('crashed on: []',)"),
    'idempotence ignores a cycle member built again': ('scripts/pipeline/acceptance_checks.py',
        "    return [l for l in lines if not l.startswith(unchanged) and l.strip() not in empty]",
        "    return [l for l in lines if not l.startswith(unchanged) and l.strip() not in empty and not l.startswith('cycle second pass')]"),
    'harness 3 render_ready not requested': ('scripts/pipeline/runtime_tests.py',
        "        timeline['render_ready'] = True", "        pass"),
    'respawned characters not stamped rendered': ('ALSAgentBridge/Source/ALSAgentBridge/Private/ALSBridgePlaySession.cpp',
        '\t\t\tif (GRun.bRenderReady)\n\t\t\t{\n\t\t\t\tStampRendered(World);\n\t\t\t}\n\t\t}\n\t\telse if (Op == TEXT("track"))', '\t\t}\n\t\telse if (Op == TEXT("track"))'),
    'core v3 accepts runs without render_ready': ('scripts/acceptance/core_protocol_v3.py',
        "    if result.get('render_ready') is not True:", "    if False:"),
    'core v3 validity recurses through the swapped v2 function': ('scripts/acceptance/core_protocol_v3.py',
        "    problems = V2_VALIDITY(result, proto, side)", "    problems = v2.validity(result, proto, side)"),
    'derived-data check ignores differing values': ('scripts/acceptance/derived_data_check.py',
        "        if va[curve] != vb[curve]:", "        if False:"),
    'sanitize without the build-cache check': ('scripts/pipeline/pipeline.py',
        "        self.require_build_cache()\n        report_file", "        report_file"),
    'build without the build-cache check': ('scripts/pipeline/pipeline.py',
        "            self.require_build_cache()\n            bridge = self.bridge_build()", "            bridge = self.bridge_build()"),
    'build-cache check accepts any cache': ('scripts/pipeline/pipeline.py',
        "        if not root.endswith('/' + BUILD_CACHE_DIR):", "        if False:"),
    'launch_editor ignores --build-cache': ('scripts/pipeline/launch_editor.py',
        "    return (DDC.rstrip('/\\\\') + '/build-session') if build_cache else DDC", "    return DDC"),
    'run_resilient relaunches on the real cache': ('scripts/pipeline/run_resilient.py',
        "uproject, port, '--wait', '--build-cache']", "uproject, port, '--wait']"),
    'bridge does not report its cache root': ('ALSAgentBridge/Source/ALSAgentBridge/Private/ALSBridgeAssetToolset.cpp',
        "\tData->SetStringField(TEXT(\"ddc_root\"), FPlatformMisc::GetEnvironmentVariable(TEXT(\"UE-LocalDataCachePath\")));\n", ""),
    'H request allows background tasks': ('scripts/acceptance/prepare_h_workspace.py',
        "for it (the longest steps take under 10 minutes); never start a background task and wait for it.", "for it."),
    'harness 4 game_thread_anim not requested': ('scripts/pipeline/runtime_tests.py',
        "        timeline['game_thread_anim'] = True", "        pass"),
    'parallel evaluation not restored after a run': ('ALSAgentBridge/Source/ALSAgentBridge/Private/ALSBridgePlaySession.cpp',
        "		ClearStepHook();\n		RestoreParallelAnimEvaluation();", "		ClearStepHook();"),
    'core v4 accepts runs without game_thread_anim': ('scripts/acceptance/core_protocol_v4.py',
        "    if result.get('game_thread_anim') is not True:", "    if False:"),
    'D-7 engine stamps skipped': ('scripts/pipeline/semantic_diff.py',
        "    struct_members: {(VarGuid, VarName)} of the user-defined struct being compared (None outside one).\"\"\"\n",
        "    struct_members: {(VarGuid, VarName)} of the user-defined struct being compared (None outside one).\"\"\"\n    return None\n"),
}
# Every directory the tests read. A test that cannot find its data errors in every mutant run and would count as a catch
# for all of them (2026-10-06: without inputs/, two BuildCacheGate tests errored in all 96 runs), so the unmutated copy
# must pass first.
COPIED = ('spec', 'manifest', 'inputs', 'scripts', 'tests', 'procedures', 'ALSAgentBridge')


def copy_package(tmp):
    root = os.path.join(tmp, 'als-reconstruction')
    for d in COPIED:
        shutil.copytree(os.path.join(PKG, d), os.path.join(root, d))
    return root


with tempfile.TemporaryDirectory() as tmp:
    root = copy_package(tmp)
    base = subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', os.path.join(root, 'tests')],
                          capture_output=True, text=True)
    broken = [l for l in base.stderr.splitlines() if l.startswith(('FAIL:', 'ERROR:'))]
    if base.returncode != 0 or broken:
        print('baseline: the unmutated copy does not pass; a mutant could not be judged:', broken[:10])
        sys.exit(2)
    print('baseline: the unmutated copy passes')

missed = 0
for name, (rel, old, new) in MUTANTS.items():
    with tempfile.TemporaryDirectory() as tmp:
        root = copy_package(tmp)
        path = os.path.join(root, *rel.split('/'))
        text = open(path, encoding='utf-8').read()
        assert old in text, (name, old)
        open(path, 'w', encoding='utf-8').write(text.replace(old, new))
        r = subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', os.path.join(root, 'tests')],
                           capture_output=True, text=True)
        failed = [l for l in r.stderr.splitlines() if l.startswith(('FAIL:', 'ERROR:'))]
        print(f'{name}: {"CAUGHT" if failed else "NOT CAUGHT"} {failed}')
        missed += 0 if failed else 1

sys.exit(1 if missed else 0)
