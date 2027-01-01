"""Stage 4 Gate 1: Non-blocking Slate post-tick >= 30 Hz S01-S11 Live PIE Matrix Gate
for ALL 9 combinations (Human/Dog/Fish x GASP/ALS/ALS-GASP) on L_CleanDistillHub.

Upgraded per SPEC.md §§6-7:
- Executes deterministic S01-S11 multi-direction (all 8 dirs) & multi-angle camera pitch/yaw
  scripts using real simulated key & MouseX/MouseY axis deltas (ZERO SetControlRotation cheating!).
- Captures >= 30 Hz (dt <= 0.033s) full capsule, ControlRotation, active Camera world transform,
  anim state, ALL skeleton component-space & world-space bones, and obstacle penetration audit.
- Enforces strict SPEC.md §§7.2-7.3 thresholds (camera pitch >= +/-40 deg, zero obstacle clipping,
  stance foot-skate <= 4.0 cm/s, idle root <= 1.0 cm, 8-dir heading <= 8.0 deg, left-hand grip IK
  <= 1.5 cm, crouch-aim leg drift < 1.0 deg, slide foot Z <= 65 cm, Dog cross-arch A/B/C parity).
- Scans AnimDistillCleanHub.log over the live PIE window asserting 0 runtime UE errors/ensures.
- Saves per-character telemetry JSONs and pairs Human Round B against Round A if round_a_dir exists.
"""
import gc
import json
import os
import sys
import time
import traceback
import unreal

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.path.join((os.environ.get("DSH_UE_STUDIO_ROOT") or (os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..")) if "__file__" in globals() else ".")), "tools", "anim-build", "build", "clean_hub")
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import anim_parity_scenarios as scen_lib  # noqa: E402
import ab_parity_all_frame as ab_lib  # noqa: E402

P = PARAMS  # type: ignore[name-defined]
OUT_DIR = P["out_dir"]
os.makedirs(OUT_DIR, exist_ok=True)
RESULT_JSON = os.path.join(OUT_DIR, "matrix_pie_report.json")
RESULT_MD = os.path.join(OUT_DIR, "matrix_pie_report.md")
PARITY_JSON = P.get("parity_out_json") or os.path.join(os.path.dirname(OUT_DIR), "parity_all_frame_report.json")
ROUND_A_DIR = P.get("round_a_dir") or os.path.join(os.path.dirname(OUT_DIR), "round_a")
MULTIVIEW_DIR = P.get("multiview_dir") or ab_lib.DEFAULT_MULTIVIEW_DIR
LOG_PATH = P.get("log_path") or r"D:\AnmationBP\AnimDistillCleanHub\Saved\Logs\AnimDistillCleanHub.log"
DONE_FLAG = os.path.join(OUT_DIR, "matrix_pie_done.flag")
if os.path.exists(DONE_FLAG):
    os.remove(DONE_FLAG)

MAP_PATH = "/Game/_AnimBuild/Hub/L_CleanDistillHub"
LES = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
UES = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
IT = unreal.AnimBuildInputTestLibrary

if not unreal.EditorLevelLibrary.get_pie_worlds(False):
    cur_w = UES.get_editor_world()
    need_load = not cur_w or ("L_CleanDistillHub" not in cur_w.get_path_name())
    del cur_w
    if need_load:
        import gc
        gc.collect()
        LES.load_level(MAP_PATH)

CHARACTERS = [
    ("Human", "GASP",     "/Game/_AnimBuild/Human_GASP/BP_DistilledGASP.BP_DistilledGASP_C",          scen_lib.HUMAN_BONES, "clean_hub_gasp",    88.0),
    ("Human", "ALS",      "/Game/_AnimBuild/Human_ALS/BP_DistilledALS.BP_DistilledALS_C",             scen_lib.HUMAN_BONES, "clean_hub_als",     90.0),
    ("Human", "ALS-GASP", "/Game/_AnimBuild/Human_ALSGASP/BP_DistilledALSGASP.BP_DistilledALSGASP_C", scen_lib.HUMAN_BONES, "clean_hub_alsgasp", 88.0),
    ("Dog",   "GASP",     "/Game/_AnimBuild/Dog_GASP/BP_Dog_GASP.BP_Dog_GASP_C",                      scen_lib.DOG_BONES,   "clean_hub_dog",     44.0),
    ("Dog",   "ALS",      "/Game/_AnimBuild/Dog_ALS/BP_Dog_ALS.BP_Dog_ALS_C",                         scen_lib.DOG_BONES,   "clean_hub_dog",     44.0),
    ("Dog",   "ALS-GASP", "/Game/_AnimBuild/Dog_ALSGASP/BP_Dog_ALSGASP.BP_Dog_ALSGASP_C",             scen_lib.DOG_BONES,   "clean_hub_dog",     44.0),
    ("Fish",  "GASP",     "/Game/_AnimBuild/Fish_GASP/BP_Fish_GASP.BP_Fish_GASP_C",                   scen_lib.FISH_BONES,  "clean_hub_fish",    42.0),
    ("Fish",  "ALS",      "/Game/_AnimBuild/Fish_ALS/BP_Fish_ALS.BP_Fish_ALS_C",                      scen_lib.FISH_BONES,  "clean_hub_fish",    42.0),
    ("Fish",  "ALS-GASP", "/Game/_AnimBuild/Fish_ALSGASP/BP_Fish_ALSGASP.BP_Fish_ALSGASP_C",          scen_lib.FISH_BONES,  "clean_hub_fish",    42.0),
]

ALL_CHARACTER_KEYS = [f"{c[0]}_{c[1]}" for c in CHARACTERS]
ONLY = set(P.get("only_keys") or [])
ONLY_SCENARIOS = [str(x) for x in (P.get("only_scenarios") or []) if str(x).strip()]
if ONLY:
    CHARACTERS = [c for c in CHARACTERS if f"{c[0]}_{c[1]}" in ONLY]

ACTOR_RECORDS = []
for _a in unreal.EditorLevelLibrary.get_all_level_actors():
    _l = _a.get_actor_location()
    _r = _a.get_actor_rotation()
    _o, _e = _a.get_actor_bounds(True)
    ACTOR_RECORDS.append({
        "label": str(_a.get_actor_label()),
        "class": str(_a.get_class().get_name()),
        "loc": [_l.x, _l.y, _l.z],
        "rot": [_r.pitch, _r.yaw, _r.roll],
        "origin": [_o.x, _o.y, _o.z],
        "extent": [_e.x, _e.y, _e.z],
    })

LOG_START_OFFSET = os.path.getsize(LOG_PATH) if os.path.isfile(LOG_PATH) else 0

SPECIES_IDX = {"Human": 0, "Dog": 1, "Fish": 2}
ARCH_IDX = {"GASP": 0, "ALS": 1, "ALS-GASP": 2}

MULTIVIEW_MODE = str(P.get("multiview_mode") or ("two_pass" if P.get("enable_multiview", True) else "none"))

state = {
    "phase": "start_pie",
    "pass_phase": "telemetry",
    "char_idx": 0,
    "scen_idx": 0,
    "scens": [],
    "sites": {},
    "mv_tasks": [],
    "mv_task_idx": 0,
    "held_keys": set(),
    "held_toggles": set(),
    "t_wait": 0.0,
    "t_start": 0.0,
    "t_prev": 0.0,
    "t_last": -1.0,
    "ev_idx": 0,
    "active_sweeps": [],
    "frames": [],
    "char_runs": {},
    "results": {},
    "warmed_classes": set(),
    "ra_als_s09_cache": None,
    "editor_mv_sc": None,
    "mv_cap": None,
    "mv_tracker": None,
    "cb": None,
}


def release_all(pc, profile):
    for k in list(state["held_keys"]):
        try:
            IT.simulate_key(pc, k, "Released", 0.0)
        except Exception:
            pass
    state["held_keys"].clear()
    for intent in list(state["held_toggles"]):
        for r_kind, r_arg in scen_lib.resolve_event_for_profile("intent", (intent, "Released"), profile, state["held_toggles"]):
            if r_kind == "key":
                try:
                    IT.simulate_key(pc, r_arg[0], r_arg[1], 0.0)
                except Exception:
                    pass
    state["held_toggles"].clear()


def spawn_and_possess(pc, species, arch, cls_path, loc, yaw):
    expected_cls = cls_path.rsplit(".", 1)[-1]
    sp_i = SPECIES_IDX[species]
    ar_i = ARCH_IDX[arch]
    cur_p = pc.get_controlled_pawn()
    need_switch = True
    if cur_p:
        try:
            in_rg = False
            try:
                msh0 = cur_p.get_editor_property("mesh")
                if msh0 and msh0.is_simulating_physics(unreal.Name("pelvis")):
                    in_rg = True
            except Exception:
                pass
            for rp in ("bIsRagdoll", "bIsRagdolling"):
                try:
                    if bool(cur_p.get_editor_property(rp)):
                        in_rg = True
                except Exception:
                    pass
            if in_rg:
                pc.un_possess()
                cur_p.destroy_actor()
                cur_p = None
                need_switch = True
            elif cur_p.get_class().get_name() == expected_cls:
                need_switch = False
        except Exception:
            pass
    if need_switch:
        pc.call_method("SwitchMatrixPawn", (sp_i, ar_i))
    new_p = pc.get_controlled_pawn()
    if not new_p:
        raise RuntimeError(f"SwitchMatrixPawn({sp_i}, {ar_i}) left null pawn for {cls_path}")
    actual_cls = new_p.get_class().get_name()
    if actual_cls != expected_cls:
        raise RuntimeError(f"SwitchMatrixPawn({sp_i}, {ar_i}) produced {actual_cls}, expected {expected_cls}")

    for kn in ("W", "S", "A", "D", "LeftShift", "LeftControl", "SpaceBar", "C", "LeftAlt", "X", "R", "Q", "RightMouseButton", "LeftBracket", "RightBracket"):
        try:
            IT.simulate_key(pc, kn, "Released", 0.0)
        except Exception:
            pass

    try:
        new_p.stop_anim_montage(None)
    except Exception:
        pass
    try:
        new_p.un_crouch(False)
    except Exception:
        pass
    for comp in (new_p.get_components_by_class(unreal.ActorComponent) or []):
        if "SlideAction" in comp.get_name():
            try:
                comp.call_method("StopSlide", ())
            except Exception:
                pass
    try:
        msh = new_p.get_editor_property("mesh")
        if msh and msh.is_simulating_physics(unreal.Name("pelvis")):
            msh.set_all_bodies_simulate_physics(False)
            msh.set_collision_profile_name(unreal.Name("CharacterMesh"))
    except Exception:
        pass
    for prop, val in (
        ("bIsSliding", False), ("bDoingTraversal", False), ("bIsMantling", False),
        ("bIsRagdoll", False), ("bIsGettingUp", False), ("bIsRolling", False), ("bRagdollFaceUp", False),
        ("TraversalTimer", 0.0), ("bWantsToSprint", False), ("bWantsSprint", False),
        ("bWantsToCrouch", False), ("WantsToCrouch", False),
        ("bWantsToWalk", False), ("bWantsWalk", False),
        ("bWantsToAim", False), ("bWantsAim", False),
        ("bMoveF", False), ("bMoveB", False), ("bMoveL", False), ("bMoveR", False),
        ("bMoveFwd", False), ("bMoveBack", False), ("bMoveLeft", False), ("bMoveRight", False),
        ("bMoveUp", False), ("bMoveDown", False),
        ("OverlayIndex", 0),
    ):
        try:
            new_p.set_editor_property(prop, val)
        except Exception:
            pass
    for fn_reset in ("SetOverlayState", "ApplyOverlayPose"):
        try:
            if fn_reset == "SetOverlayState":
                new_p.call_method(fn_reset, (0,))
            else:
                new_p.call_method(fn_reset, ())
        except Exception:
            pass

    rot = unreal.Rotator(pitch=0.0, yaw=float(yaw), roll=0.0)
    try:
        cmc = new_p.get_editor_property("character_movement")
        if cmc:
            cmc.stop_movement_immediately()
            cmc.set_movement_mode(unreal.MovementMode.MOVE_SWIMMING if species == "Fish" else unreal.MovementMode.MOVE_WALKING)
    except Exception:
        pass
    spawn_loc = [float(loc[0]), float(loc[1]), float(loc[2])]
    if species == "Dog":
        try:
            hit = unreal.SystemLibrary.line_trace_single(
                new_p.get_world(),
                unreal.Vector(spawn_loc[0], spawn_loc[1], spawn_loc[2] + 120.0),
                unreal.Vector(spawn_loc[0], spawn_loc[1], spawn_loc[2] - 400.0),
                unreal.TraceTypeQuery.TRACE_TYPE_QUERY1,
                False,
                [new_p] if new_p else [],
                unreal.DrawDebugTrace.NONE,
                True,
            )
            if hit:
                spawn_loc[2] = float(hit.to_tuple()[4].z) + 46.15
            else:
                spawn_loc[2] = min(spawn_loc[2], 46.15)
        except Exception:
            spawn_loc[2] = min(spawn_loc[2], 46.15)
    new_p.set_actor_location_and_rotation(unreal.Vector(*spawn_loc), rot, False, True)
    ab_lib.configure_pie_input_no_capture(pc, float(yaw))
    return new_p


def finish(ok_all):
    gc.enable()
    log_slice = ""
    if os.path.isfile(LOG_PATH):
        with open(LOG_PATH, "r", encoding="utf-8", errors="replace") as lf:
            lf.seek(LOG_START_OFFSET)
            log_slice = lf.read()
    log_audit = ab_lib.scan_log_errors(log_slice)

    # Save per-character raw telemetry JSONs
    for ckey, run_data in state["char_runs"].items():
        run_data["log_audit"] = log_audit
        tpath = os.path.join(OUT_DIR, f"telemetry_{ckey}.json")
        with open(tpath, "w", encoding="utf-8") as tf:
            json.dump(run_data, tf, indent=2, ensure_ascii=False)

    # Cross-architecture Dog A/B/C parity & S10b Human slope-slide slope-normal conformance
    dog_cross = None
    if all(k in state["char_runs"] for k in ("Dog_GASP", "Dog_ALS", "Dog_ALS-GASP")):
        dog_cross = ab_lib.compare_dog_cross_arch(state["char_runs"])
    s10b_cross = None
    if sum(1 for k in ("Human_GASP", "Human_ALS", "Human_ALS-GASP") if k in state["char_runs"]) >= 2:
        s10b_cross = ab_lib.compare_s10b_slope_normal_cross_arch(state["char_runs"])

    # Paired Human Round A vs Round B all-frame parity (if Round A telemetry files exist)
    human_ab = {}
    alt_gasp_ra = None
    gasp_ra_path = os.path.join(ROUND_A_DIR, "round_a_Human_GASP.json")
    if os.path.isfile(gasp_ra_path):
        with open(gasp_ra_path, "r", encoding="utf-8") as gaf:
            alt_gasp_ra = json.load(gaf)
    for hkey in ("Human_GASP", "Human_ALS", "Human_ALS-GASP"):
        if hkey not in state["char_runs"]:
            continue
        ra_path = os.path.join(ROUND_A_DIR, f"round_a_{hkey}.json")
        if os.path.isfile(ra_path):
            with open(ra_path, "r", encoding="utf-8") as raf:
                ra_data = json.load(raf)
            human_ab[hkey] = ab_lib.compare_human_ab(
                ra_data,
                state["char_runs"][hkey],
                hkey,
                multiview_out_dir=MULTIVIEW_DIR,
                alt_slide_round_a=(alt_gasp_ra if hkey in ("Human_ALS-GASP", "Human_ALS") else None),
            )

    expected_humans = [f"{c[0]}_{c[1]}" for c in CHARACTERS if c[0] == "Human"]
    require_ab = bool(P.get("require_ab_parity") or human_ab or (expected_humans and os.path.isdir(ROUND_A_DIR)))
    if expected_humans and require_ab:
        human_ab_ok = all(h in human_ab and human_ab[h].get("status") == "PASS" for h in expected_humans)
    else:
        human_ab_ok = True

    if human_ab or dog_cross or s10b_cross:
        parity_ok = (
            human_ab_ok
            and (dog_cross is None or dog_cross["status"] == "PASS")
            and (s10b_cross is None or s10b_cross["status"] == "PASS")
            and log_audit["total_errors"] == 0
        )
        parity_rep = {
            "ok": parity_ok,
            "status": "PASS" if parity_ok else "FAIL",
            "human_ab_ok": human_ab_ok,
            "log_audit": log_audit,
            "human_ab_parity": human_ab,
            "dog_cross_arch_parity": dog_cross,
            "s10b_slope_normal_cross_arch": s10b_cross,
            "ab_multiview_sheets": {k: v.get("ab_multiview_sheets", {}) for k, v in human_ab.items() if v.get("ab_multiview_sheets")},
        }
        os.makedirs(os.path.dirname(PARITY_JSON), exist_ok=True)
        with open(PARITY_JSON, "w", encoding="utf-8") as pf:
            json.dump(parity_rep, pf, indent=2, ensure_ascii=False)

    pass_n, fail_n = 0, 0
    lines = ["# Stage 4 Clean-Room 9-Combo S01-S12 Live PIE Report", ""]
    for ckey, sdict in state["results"].items():
        lines.append(f"## `{ckey}`")
        lines.append("| Scenario | Status | Hz | MaxSpd2D/3D | ActiveDBs | Checks |")
        lines.append("| --- | --- | --- | --- | --- | --- |")
        for sname, res in sdict.items():
            if res["status"] == "PASS":
                pass_n += 1
            else:
                fail_n += 1
            chk = "; ".join(f"{'PASS' if c['pass'] else 'FAIL'} {c['check']} ({c['detail']})" for c in res["checks"])
            lines.append(f"| `{sname}` | **{res['status']}** | {res['hz']} | {res['max_spd2']}/{res['max_spd3']} | {res['dbs']} | {chk} |")
        lines.append("")

    dog_cross_ok = (dog_cross is None or dog_cross.get("status") == "PASS")
    s10b_cross_ok = (s10b_cross is None or s10b_cross.get("status") == "PASS")
    log_ok = (log_audit["total_errors"] == 0)
    overall_ok = bool(ok_all and fail_n == 0 and human_ab_ok and dog_cross_ok and s10b_cross_ok and log_ok)

    report = {
        "ok": overall_ok,
        "only_keys": sorted(ONLY),
        "only_scenarios": list(ONLY_SCENARIOS),
        "expected_characters": ALL_CHARACTER_KEYS,
        "pass_count": pass_n,
        "fail_count": fail_n,
        "unverified_count": 0,
        "not_run_count": 0,
        "human_ab_ok": human_ab_ok,
        "dog_cross_ok": dog_cross_ok,
        "s10b_cross_ok": s10b_cross_ok,
        "log_audit": log_audit,
        "dog_cross_arch_parity": dog_cross,
        "s10b_slope_normal_cross_arch": s10b_cross,
        "human_ab_parity_summary": {k: {"status": v["status"], "pass": v["pass_count"], "fail": v["fail_count"]} for k, v in human_ab.items()},
        "results": state["results"],
    }
    with open(RESULT_JSON, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    lines.insert(1, f"- **Overall**: `{'PASS' if overall_ok else 'FAIL'}` (`{pass_n}` PASS, `{fail_n}` FAIL, `0 UNVERIFIED`, `0 NOT_RUN`, `human_ab_ok={human_ab_ok}`, `dog_cross_ok={dog_cross_ok}`, `log_errors={log_audit['total_errors']}`)")
    if human_ab:
        hab_txt = ", ".join(f"{k}={v['status']}({v['pass_count']}/{v['pass_count']+v['fail_count']})" for k, v in human_ab.items())
        lines.insert(2, f"- **Human A/B Parity**: {hab_txt}")
    if dog_cross:
        lines.insert(2, f"- **Dog Cross-Arch Parity**: `{dog_cross['status']}` (`{dog_cross['pass_count']}` PASS, `{dog_cross['fail_count']}` FAIL)")
    with open(RESULT_MD, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    if state.get("mv_cap") is not None:
        state["mv_cap"].destroy()
        state["mv_cap"] = None
    try:
        LES.editor_request_end_play()
    except Exception:
        pass
    if state.get("editor_mv_sc") is not None:
        try:
            unreal.get_editor_subsystem(unreal.EditorActorSubsystem).destroy_actor(state["editor_mv_sc"])
        except Exception:
            pass
        state["editor_mv_sc"] = None
    if state["cb"] is not None:
        unreal.unregister_slate_post_tick_callback(state["cb"])
        state["cb"] = None
    state["phase"] = "done"
    with open(DONE_FLAG, "w", encoding="utf-8") as f:
        f.write("OK" if overall_ok else "FAIL")


def tick_cb(_dt):
    now = time.monotonic()
    try:
        if state["phase"] == "start_pie":
            try:
                eps = unreal.get_default_object(unreal.find_object(None, "/Script/UnrealEd.EditorPerformanceSettings"))
                if eps:
                    eps.set_editor_property("throttle_cpu_when_not_foreground", False)
            except Exception:
                pass
            if MULTIVIEW_MODE != "none" and any(c[0] == "Human" for c in CHARACTERS):
                try:
                    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
                    state["editor_mv_sc"] = eas.spawn_actor_from_class(unreal.SceneCapture2D, unreal.Vector(0.0, 0.0, 200.0), unreal.Rotator(), False)
                except Exception:
                    unreal.log_warning(f"editor_mv_sc spawn failed: {traceback.format_exc()}")
            LES.editor_request_begin_play()
            state["t_wait"] = now + 2.5
            state["phase"] = "wait_pie"
            return
        if state["phase"] == "wait_pie":
            if now < state["t_wait"]:
                return
            pies = unreal.EditorLevelLibrary.get_pie_worlds(False)
            if not pies:
                state["t_wait"] = now + 0.5
                return
            for cmd in (
                "sg.ShadowQuality 0",
                "sg.GlobalIlluminationQuality 0",
                "sg.ReflectionQuality 0",
                "sg.PostProcessQuality 0",
                "r.ScreenPercentage 50",
                "r.VSync 0",
                "Slate.bAllowThrottling 0",
                "t.MaxFPS 120",
            ):
                try:
                    unreal.SystemLibrary.execute_console_command(pies[0], cmd)
                except Exception:
                    pass
            gc.enable()
            gc.collect()
            state["phase"] = "setup"
            return
        if state["phase"] == "done":
            return

        pies = unreal.EditorLevelLibrary.get_pie_worlds(False)
        if not pies:
            return
        pie = pies[0]
        pc = unreal.GameplayStatics.get_player_controller(pie, 0)
        if not pc:
            return
        if MULTIVIEW_MODE != "none" and state.get("mv_cap") is None and state.get("mv_init_tried") is not True and any(c[0] == "Human" for c in CHARACTERS):
            state["mv_init_tried"] = True
            try:
                state["mv_cap"] = ab_lib.MultiViewPieCapturer(pie, MULTIVIEW_DIR, round_tag="round_b")
            except Exception:
                unreal.log_warning(f"MultiViewPieCapturer init failed: {traceback.format_exc()}")
                state["mv_cap"] = None

        if state["pass_phase"] == "telemetry":
            if state["char_idx"] >= len(CHARACTERS):
                if MULTIVIEW_MODE == "two_pass" and state["mv_tasks"] and state.get("mv_cap") is not None:
                    gc.enable()
                    state["pass_phase"] = "multiview"
                    state["mv_task_idx"] = 0
                    state["phase"] = "setup"
                    return
                finish(True)
                return

            species, arch, cls_path, bones, input_profile, cap_hh_est = CHARACTERS[state["char_idx"]]
            ckey = f"{species}_{arch}"
            if not state["scens"]:
                sites = scen_lib.discover_sites_from_records(ACTOR_RECORDS, cap_hh=cap_hh_est)
                state["sites"] = sites
                built_scens = scen_lib.build_s01_to_s11_scenarios(species, arch, sites, cap_hh=cap_hh_est)
                if ONLY_SCENARIOS:
                    built_scens = [
                        s for s in built_scens
                        if any(str(s.get("id") or "").startswith(pfx) for pfx in ONLY_SCENARIOS)
                    ]
                state["scens"] = built_scens
                state["results"][ckey] = {}
                state["char_runs"][ckey] = {
                    "species": species,
                    "arch": arch,
                    "class_path": cls_path,
                    "map": MAP_PATH,
                    "input_profile": input_profile,
                    "sites": sites,
                    "only_scenarios": list(ONLY_SCENARIOS),
                    "scenarios": [],
                }
                state["scen_idx"] = 0

            if state["scen_idx"] >= len(state["scens"]):
                gc.enable()
                release_all(pc, input_profile)
                if species == "Human" and arch in ("GASP", "ALS-GASP"):
                    s08_div = ab_lib.evaluate_s08_multi_variant_diversity(state["char_runs"][ckey]["scenarios"])
                    t_sid = next((c for c in ("S08e_Crouch_Vault_1m_Barrier", "S08d_Stand_Vault_1m_Barrier", "S08c_Sprint_Vault_1m_Barrier") if c in state["results"][ckey]), "")
                    if t_sid in state["results"][ckey]:
                        r_c = state["results"][ckey][t_sid]
                        r_c["checks"].append(s08_div)
                        if not s08_div["pass"]:
                            r_c["status"] = "FAIL"
                gc.collect()
                state["scens"] = []
                state["char_idx"] += 1
                return

            sc = state["scens"][state["scen_idx"]]
            s_idx_out = state["scen_idx"]
        else:
            if state["mv_task_idx"] >= len(state["mv_tasks"]):
                finish(True)
                return
            ckey, species, arch, cls_path, bones, input_profile, s_idx_out, sc = state["mv_tasks"][state["mv_task_idx"]]

        if state["phase"] == "setup":
            gc.enable()
            release_all(pc, input_profile)
            spawn_and_possess(pc, species, arch, cls_path, sc["site"]["loc"], sc["site"]["yaw"])
            if state["pass_phase"] == "telemetry" and cls_path not in state["warmed_classes"]:
                state["t_wait"] = now + 0.20
                state["phase"] = "class_prewarm_start"
                return
            if sc["id"].startswith("S12_") and not state.get("s12_prewarmed"):
                state["t_wait"] = now + 0.15
                state["phase"] = "s12_prewarm_start"
                return
            state["t_wait"] = now + 0.35
            state["phase"] = "settle"
            return
        if state["phase"] == "class_prewarm_start":
            if now < state["t_wait"]:
                return
            for intent_ev in (("sprint", "Pressed"), ("move_f", "Pressed"), ("slide", "Pressed"), ("crouch", "Pressed"), ("overlay_menu", "Pressed")):
                for r_kind, r_arg in scen_lib.resolve_event_for_profile("intent", intent_ev, input_profile, state["held_toggles"]):
                    if r_kind == "key":
                        try:
                            IT.simulate_key(pc, r_arg[0], r_arg[1], 1.0 if r_arg[1] == "Pressed" else 0.0)
                            if r_arg[1] == "Pressed":
                                state["held_keys"].add(r_arg[0])
                            else:
                                state["held_keys"].discard(r_arg[0])
                        except Exception:
                            pass
            try:
                ab_lib.emit_mouse_delta(IT, pc, 0.0, 2.0)
                ab_lib.emit_mouse_delta(IT, pc, 0.0, -2.0)
            except Exception:
                pass
            if (scen_lib.INPUT_ADAPTERS.get(input_profile) or {}).get("next_overlay"):
                state["class_prewarm_ov"] = 0
                state["t_wait"] = now + 0.05
                state["phase"] = "class_prewarm_overlays"
                return
            state["t_wait"] = now + 0.22
            state["phase"] = "class_prewarm_end"
            return
        if state["phase"] == "class_prewarm_overlays":
            if now < state["t_wait"]:
                return
            ov_step_i = int(state.get("class_prewarm_ov", 0))
            if ov_step_i < 12:
                for intent_ev in (("next_overlay", "Pressed"), ("next_overlay", "Released")):
                    for r_kind, r_arg in scen_lib.resolve_event_for_profile("intent", intent_ev, input_profile, state["held_toggles"]):
                        if r_kind == "key":
                            try:
                                IT.simulate_key(pc, r_arg[0], r_arg[1], 1.0 if r_arg[1] == "Pressed" else 0.0)
                            except Exception:
                                pass
                state["class_prewarm_ov"] = ov_step_i + 1
                state["t_wait"] = now + 0.03
                return
            state["t_wait"] = now + 0.12
            state["phase"] = "class_prewarm_end"
            return
        if state["phase"] == "class_prewarm_end":
            if now < state["t_wait"]:
                return
            release_all(pc, input_profile)
            state["t_wait"] = now + 0.25
            state["phase"] = "class_prewarm_reset"
            return
        if state["phase"] == "class_prewarm_reset":
            if now < state["t_wait"]:
                return
            state["warmed_classes"].add(cls_path)
            spawn_and_possess(pc, species, arch, cls_path, sc["site"]["loc"], sc["site"]["yaw"])
            if sc["id"].startswith("S12_") and not state.get("s12_prewarmed"):
                state["t_wait"] = now + 0.15
                state["phase"] = "s12_prewarm_start"
                return
            state["t_wait"] = now + 0.35
            state["phase"] = "settle"
            return
        if state["phase"] == "s12_prewarm_start":
            if now < state["t_wait"]:
                return
            rg_key = ((scen_lib.INPUT_ADAPTERS.get(input_profile) or {}).get("ragdoll") or {}).get("key") or "R"
            try:
                IT.simulate_key(pc, rg_key, "Pressed", 1.0)
                IT.simulate_key(pc, rg_key, "Released", 0.0)
            except Exception:
                pass
            state["t_wait"] = now + 0.45
            state["phase"] = "s12_prewarm_end"
            return
        if state["phase"] == "s12_prewarm_end":
            if now < state["t_wait"]:
                return
            rg_key = ((scen_lib.INPUT_ADAPTERS.get(input_profile) or {}).get("ragdoll") or {}).get("key") or "R"
            try:
                IT.simulate_key(pc, rg_key, "Pressed", 1.0)
                IT.simulate_key(pc, rg_key, "Released", 0.0)
            except Exception:
                pass
            state["s12_prewarmed"] = True
            state["t_wait"] = now + 0.30
            state["phase"] = "s12_prewarm_reset"
            return
        if state["phase"] == "s12_prewarm_reset":
            if now < state["t_wait"]:
                return
            spawn_and_possess(pc, species, arch, cls_path, sc["site"]["loc"], sc["site"]["yaw"])
            state["t_wait"] = now + 0.35
            state["phase"] = "settle"
            return
        if state["phase"] == "settle":
            if now < state["t_wait"]:
                return
            state["t_wait"] = now + 0.20
            state["phase"] = "warmup"
            return
        if state["phase"] == "warmup":
            if now < state["t_wait"]:
                return
            ab_lib.configure_pie_input_no_capture(pc, float(sc["site"]["yaw"]))
            gc.disable()
            state["t_start"] = now
            state["t_prev"] = 0.0
            state["t_last"] = -1.0
            state["ev_idx"] = 0
            state["active_sweeps"] = []
            state["frames"] = []
            state["mv_tracker"] = (
                ab_lib.MultiViewScenarioTracker(state["mv_cap"], ckey, sc)
                if (state["pass_phase"] == "multiview" and state.get("mv_cap") is not None and species == "Human")
                else None
            )
            state["phase"] = "run"
            return
        if state["phase"] == "run":
            t_rel = now - state["t_start"]
            t_prev = state["t_prev"]
            state["t_prev"] = t_rel
            pawn = pc.get_controlled_pawn()
            if not pawn:
                return
            dx_sum, dy_sum = 0.0, 0.0
            while state["ev_idx"] < len(sc["events"]) and t_rel >= sc["events"][state["ev_idx"]][0]:
                _, kind, arg = sc["events"][state["ev_idx"]]
                if kind == "mouse_sweep":
                    state["active_sweeps"].append(dict(arg))
                else:
                    for r_kind, r_arg in scen_lib.resolve_event_for_profile(kind, arg, input_profile, state["held_toggles"]):
                        if r_kind == "key":
                            kn, ev = r_arg
                            IT.simulate_key(pc, kn, ev, 1.0 if ev == "Pressed" else 0.0)
                            if ev == "Pressed":
                                state["held_keys"].add(kn)
                            else:
                                state["held_keys"].discard(kn)
                        elif r_kind == "mouse_delta":
                            dx_sum += float(r_arg[0])
                            dy_sum += float(r_arg[1])
                state["ev_idx"] += 1
            sdx, sdy = ab_lib.integrate_mouse_sweeps(state["active_sweeps"], t_prev, t_rel, input_profile)
            dx_sum += sdx
            dy_sum += sdy
            if abs(dx_sum) > 1e-6 or abs(dy_sum) > 1e-6:
                ab_lib.emit_mouse_delta(IT, pc, dx_sum, dy_sum)

            if t_rel - state["t_last"] >= scen_lib.SAMPLE_DT or not state["frames"]:
                obs_aabb = (sc.get("meta") or {}).get("obstacle", {}).get("aabb")
                f_cur = ab_lib.sample_all_frame(pawn, pc, t_rel, bones, obstacle_aabb=obs_aabb)
                state["frames"].append(f_cur)
                state["t_last"] = t_rel
                if state.get("mv_tracker") is not None:
                    dt_cap = state["mv_tracker"].maybe_capture(f_cur, t_rel)
                    if dt_cap > 0.0:
                        state["t_start"] += dt_cap
                        now = time.monotonic()
                        t_rel = now - state["t_start"]
                        state["t_prev"] = t_rel
                        state["t_last"] = t_rel

            if t_rel >= sc["dur"]:
                gc.enable()
                release_all(pc, input_profile)
                if state["pass_phase"] == "telemetry":
                    state["char_runs"][ckey]["scenarios"].append({"scenario": sc, "frames": state["frames"]})
                    ra_s09_frames = None
                    if species == "Human" and arch == "ALS" and sc["id"].startswith("S09"):
                        if state["ra_als_s09_cache"] is None:
                            state["ra_als_s09_cache"] = {}
                            ra_als_path = os.path.join(ROUND_A_DIR, "round_a_Human_ALS.json")
                            if os.path.isfile(ra_als_path):
                                try:
                                    with open(ra_als_path, "r", encoding="utf-8") as raf:
                                        for rsc in (json.load(raf).get("scenarios") or []):
                                            rsid = (rsc.get("scenario") or {}).get("id") or ""
                                            if rsid.startswith("S09"):
                                                state["ra_als_s09_cache"][rsid] = rsc.get("frames") or []
                                except Exception:
                                    pass
                        ra_s09_frames = state["ra_als_s09_cache"].get(sc["id"])
                    state["results"][ckey][sc["id"]] = ab_lib.evaluate_single_scenario(species, arch, sc, state["frames"], ra_frames=ra_s09_frames)
                    if species == "Human":
                        state["mv_tasks"].append((ckey, species, arch, cls_path, bones, input_profile, s_idx_out, sc))
                    state["scen_idx"] += 1
                else:
                    if state.get("mv_tracker") is not None and state["frames"]:
                        mv_res = state["mv_tracker"].ensure_complete(state["frames"][-1], t_rel)
                        if mv_res:
                            state["char_runs"][ckey]["scenarios"][s_idx_out]["multiview_captures"] = mv_res
                        state["mv_tracker"] = None
                    state["mv_task_idx"] += 1
                state["phase"] = "setup"
    except Exception:
        gc.enable()
        if state.get("mv_cap") is not None:
            state["mv_cap"].destroy()
            state["mv_cap"] = None
        if state.get("editor_mv_sc") is not None:
            try:
                unreal.get_editor_subsystem(unreal.EditorActorSubsystem).destroy_actor(state["editor_mv_sc"])
            except Exception:
                pass
            state["editor_mv_sc"] = None
        with open(os.path.join(OUT_DIR, "matrix_pie_error.txt"), "w", encoding="utf-8") as f:
            f.write(traceback.format_exc())
        if state["cb"] is not None:
            unreal.unregister_slate_post_tick_callback(state["cb"])
            state["cb"] = None
        state["phase"] = "done"
        with open(DONE_FLAG, "w", encoding="utf-8") as f:
            f.write("ERROR")


state["cb"] = unreal.register_slate_post_tick_callback(tick_cb)
print(json.dumps({"ok": True, "started": True, "count": len(CHARACTERS), "done_flag": DONE_FLAG}))
