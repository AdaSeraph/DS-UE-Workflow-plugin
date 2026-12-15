"""Shared envelope, write-guard context manager, and digest utilities for AnimLoco Python Toolsets."""
from contextlib import contextmanager
import json
import re
from typing import Any
import unreal

_CACHED_ENGINE_VER: str | None = None


def _get_engine_version() -> str:
    global _CACHED_ENGINE_VER
    if _CACHED_ENGINE_VER is None:
        try:
            _CACHED_ENGINE_VER = str(unreal.SystemLibrary.get_engine_version()).split("-")[0]
        except Exception:
            _CACHED_ENGINE_VER = "5.8"
    return _CACHED_ENGINE_VER


def get_ready_asset_registry():
    """Returns AssetRegistry after ensuring commandlet/startup background asset discovery is complete."""
    try:
        unreal.AnimLocoAdapterLibrary.ensure_asset_registry_ready()
    except Exception:
        pass
    ar = unreal.AssetRegistryHelpers.get_asset_registry()
    if ar.is_loading_assets():
        ar.wait_for_completion()
    return ar


def envelope(tool: str, data: Any, ok: bool = True, asset: str = "", detail: str = "summary",
             warnings: list[str] | None = None, guard: dict[str, Any] | None = None,
             errors: list[str] | None = None) -> str:
    """Standard JSON response envelope across all AnimLoco toolsets."""
    eng_ver = _get_engine_version()
    payload: dict[str, Any] = {
        "ok": ok,
        "engine": eng_ver,
        "engine_version": eng_ver,
        "tool": tool,
        "detail": detail,
        "data": data,
    }
    if asset:
        payload["asset"] = asset
    if warnings:
        payload["warnings"] = warnings
    if errors:
        payload["errors"] = errors
    if guard is not None:
        payload["guard"] = guard
    return json.dumps(payload, ensure_ascii=False, indent=2)


@contextmanager
def guarded_write(
    tool: str,
    allowed_roots: list[str] | None = None,
    dry_run: bool = True,
    target_path: str = "",
):
    """Server-side write guard wrapping C++ UAnimLocoGuardLibrary (UTransBuffer + upfront & transacted package audit)."""
    def _content_path(value: str, label: str) -> str:
        # Guard inputs are UE package paths, never host filesystem paths.  Keep
        # this check in Python so invalid requests fail before a transaction is
        # opened in the editor.
        path = str(value or "").replace("\\", "/").strip()
        if not path:
            raise ValueError(f"{label} must be a non-empty Unreal content path")
        if not path.startswith("/Game/") and path != "/Game":
            raise ValueError(f"{label} must be under /Game/: {value}")
        if "/../" in f"{path}/" or path.endswith("/..") or "/./" in f"{path}/":
            raise ValueError(f"{label} contains a traversal segment: {value}")
        return path.rstrip("/") or "/Game"

    raw_roots = allowed_roots if allowed_roots is not None else ["/Game/_AnimBuild/"]
    if not isinstance(raw_roots, (list, tuple)) or not raw_roots:
        raise ValueError("allowed_roots must be a non-empty list of /Game/ package roots")
    roots = [_content_path(root, "allowed_roots entry") for root in raw_roots]
    target = ""
    if target_path:
        target = _content_path(target_path, "target_path")
        if not any(target == root or target.startswith(root + "/") for root in roots):
            raise ValueError(f"target_path is outside allowed_roots: {target_path}")
    unreal.AnimLocoGuardLibrary.begin_guarded_write(tool, [root + "/" for root in roots], bool(dry_run), target)
    state: dict[str, Any] = {"force_rollback": False, "result": {}}
    try:
        yield state
    except Exception:
        state["force_rollback"] = True
        raise
    finally:
        raw = unreal.AnimLocoGuardLibrary.end_guarded_write(bool(state.get("force_rollback", False)))
        try:
            state["result"] = json.loads(raw)
        except Exception:
            state["result"] = {"raw": raw}


def format_chooser_markdown(chooser_dump: dict[str, Any]) -> str:
    """Renders a DumpChooserToJson payload as a compact Markdown truth table."""
    asset = chooser_dump.get("asset", "")
    cols = chooser_dump.get("columns", [])
    rows = chooser_dump.get("rows", [])
    col_headers = [f"{c.get('property', '?')} ({c.get('struct', '').replace('Column', '')})" for c in cols]
    lines = [
        f"### Chooser Table: `{asset}`",
        f"- **Rows**: {chooser_dump.get('row_count', len(rows))} | **Columns**: {len(cols)}",
        "",
        "| # | " + " | ".join(col_headers + ["Result"]) + " |",
        "|---|" + "|".join(["---"] * (len(col_headers) + 1)) + "|",
    ]
    for r in rows:
        idx = r.get("index", 0)
        if r.get("disabled"):
            idx_str = f"~~{idx}~~ (disabled)"
        else:
            idx_str = str(idx)
        cells_out = []
        for cell in r.get("cells", []):
            if isinstance(cell, dict):
                cells_out.append(str(cell.get("display") or f"[{cell.get('Min', '*')}, {cell.get('Max', '*')}]"))
            elif cell is None:
                cells_out.append("*")
            else:
                cells_out.append(str(cell))
        res_struct = r.get("result_struct", "")
        res_obj = r.get("result") or {}
        res_val = res_obj.get("Asset") or res_obj.get("Chooser") or res_struct
        if isinstance(res_val, str) and "/" in res_val:
            res_val = res_val.rsplit(".", 1)[-1]
        lines.append(f"| {idx_str} | " + " | ".join(cells_out + [f"`{res_val}`"]) + " |")
    nested = chooser_dump.get("nested_choosers") or []
    if nested:
        lines.append("\n**Nested Choosers**: " + ", ".join(f"`{n}`" for n in nested))
    return "\n".join(lines)


_DIGEST_KEYS = (
    'GroupName', 'GroupRole', 'Method', 'bLoopAnimation', 'bLoop', 'SlotName', 'AlphaCurveName',
    'AlphaInputType', 'Alpha', 'bMeshSpaceRotationBlend', 'bMeshSpaceAdditive', 'CurveBlendOption',
    'BlendTime', 'TransitionType', 'BlendType', 'SnapshotName', 'Layer', 'CurveName', 'BoneToModify',
    'TranslationMode', 'RotationMode', 'TranslationSpace', 'RotationSpace', 'IKBone',
    'EffectorLocationSpace', 'JointTargetLocationSpace', 'EffectorTarget', 'JointTarget',
    'EffectorSpaceBoneName', 'JointTargetSpaceBoneName', 'bAllowStretching', 'PlayRateBasis',
    'bAdditiveNode', 'bNormalizeAlpha', 'DesiredAlphas', 'CurveNames', 'ApplyMode', 'BlendDepth',
    'NameOfCache', 'CacheName', 'bResetChildOnActivation', 'ExplicitTime', 'bTeleportToExplicitTime',
    'StartPosition', 'PlayRate', 'bRootSpaceAdditive', 'InterpSpeed', 'MaxTransitionsPerFrame',
    'bGenerateTrajectory', 'Interface', 'InstanceClass'
)


def _short_path(v: str) -> str:
    return re.sub(r"/Script/[\w.]+'([^']*)'", lambda m: m.group(1).rsplit('.', 1)[-1], v)


def digest_graph_dump(raw_dump: str, graph_filter: str = "*") -> str:
    """In-memory version of graph_digest.py: condenses DescribeNode text into a compact behavioral digest."""
    blocks = raw_dump.split('\nNODE ')
    if blocks and blocks[0].startswith('NODE '):
        blocks[0] = blocks[0][5:]
    out_lines: list[str] = []
    last_graph = None
    for b in blocks:
        if not b.strip():
            continue
        lines = b.split('\n')
        m = re.search(r'^(\S+) \| class (\S+) \| graph (.*?) \| title (.*)$', lines[0])
        if not m:
            continue
        name, cls, g, title = m.groups()
        if graph_filter != "*":
            if not (g == graph_filter or (graph_filter.endswith('*') and g.startswith(graph_filter[:-1])) or graph_filter.lower() in g.lower()):
                continue
        if g != last_graph:
            out_lines.append(f"\n===== {g}")
            last_graph = g
        props = {l[7:].partition(' = ')[0]: l[7:].partition(' = ')[2] for l in lines[1:] if l.startswith('  PROP ')}
        pins = [l[6:] for l in lines[1:] if l.startswith('  PIN ')]
        if cls == 'EdGraphNode_Comment':
            if props.get('NodeComment'):
                out_lines.append('  # ' + props['NodeComment'][:240])
            continue
        cls_s = cls.replace('AnimGraphNode_', '').replace('K2Node_', 'K2:')
        if cls == 'AnimStateTransitionNode':
            out_lines.append(
                f"TRANS {title} | {props.get('CrossfadeDuration', '?')[:5]} s {props.get('BlendMode', '')} "
                f"{props.get('LogicType', '').replace('TLT_', '')} prio {props.get('PriorityOrder', '?')}"
                + (" [AutoRule]" if props.get('bAutomaticRuleBasedOnSequencePlayerInState') == 'True' else "")
            )
            continue
        if cls in ('AnimStateNode', 'AnimStateConduitNode', 'AnimStateEntryNode'):
            outs = ' '.join(p.split('->', 1)[1].strip() for p in pins if p.startswith('out') and '->' in p)
            out_lines.append(f"STATE {title} [{cls.replace('AnimState', '')}] -> {outs}")
            continue
        node = props.get('Node') or props.get('BlendNode') or ''
        bits = []
        # Preserve K2Node_PropertyAccess binding path in behavioral summaries!
        if 'PropertyAccess' in cls:
            pa_path = props.get('TextPath') or props.get('Path') or ''
            if pa_path:
                bits.append(f"path={pa_path[:160]}")
        for k in _DIGEST_KEYS:
            mm = re.search(r'(?<![A-Za-z])' + k + r'=(\((?:[^()]|\([^()]*\))*\)|"[^"]*"|[^,()]*)', node)
            if mm and mm.group(1) not in ('', '""', 'False', 'None', '0.000000', '-1', 'Float', 'DoNotSync', '()', 'CanBeLeader', 'Linear', 'StandardBlend'):
                bits.append(f"{k}={_short_path(mm.group(1))[:90]}")
        for k in ('NameOfCache', 'CacheName', 'FunctionReference', 'VariableReference'):
            if props.get(k):
                bits.append(f"{k}={_short_path(props[k])[:120]}")
        ls = re.findall(r'BoneName="([^"]+)",BlendDepth=(-?\d+)', node)
        if ls:
            bits.append('branches=' + ','.join(f'{b_}:{d}' for b_, d in ls))
        asset = re.search(r"(Sequence|BlendSpace|Montage)=\"?/Script/[\w.]+'[^']*\.([\w]+)'", node)
        out_lines.append(
            f"{name.replace('AnimGraphNode_', '')} [{cls_s}] \"{title[:70]}\""
            + (f" asset={asset.group(2)}" if asset else "")
            + (' | ' + ' '.join(bits) if bits else '')
        )
        for l in lines[1:]:
            if l.startswith('  BIND '):
                found = re.findall(r'\("([\w ]+)", ?\(.*?PathAsText="([^"]*)"', l)
                for pin_, path_ in found:
                    out_lines.append(f"      {pin_} <= {path_}")
                if not found and 'PropertyBindings' in l:
                    out_lines.append('      BIND ' + l[7:240])
        for p in pins:
            p = p.replace(' = (LinkID=-1,SourceLinkID=-1)', '')
            d, _, rest = p.partition(' ')
            pname = rest.split(' ', 1)[0]
            link = p.split('->', 1)[1].strip().replace('AnimGraphNode_', '') if '->' in p else ''
            default_m = re.search(r' = (.*?)(?: ->|$)', p)
            default = _short_path(default_m.group(1)) if default_m else ''
            if d == 'in' and (link or default not in ('', '0.000000', '1.000000', 'false', 'true', '0', 'None', 'False', 'True')):
                out_lines.append(f"      {pname} <- {link or default[:120]}")
    return "\n".join(out_lines)
