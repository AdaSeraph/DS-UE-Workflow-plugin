"""Sync or junction authoritative Unreal plugins from tools/unreal-plugins/ into host UE 5.8 projects.

Authoritative source root:
  tools/unreal-plugins/{AnimLoco, BlueprintDumpTool, VibeUE}

By default (--junction), creates NTFS Directory Junctions in <HostProject>/Plugins/<PluginName>
pointing to tools/unreal-plugins/<PluginName> so all host projects share one authoritative source
and UE 5.8 BuildId binary set without duplicating code or polluting git status (Binaries/ and
Intermediate/ are gitignored). Pass --copy to fall back to physical directory copies.
"""
import argparse
import os
import shutil
import subprocess

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
UNREAL_PLUGINS_DIR = os.path.join(REPO_ROOT, "tools", "unreal-plugins")
PLUGIN_SRC = os.path.join(UNREAL_PLUGINS_DIR, "AnimLoco")

DEFAULT_HOSTS = [
    r"D:\AnmationBP\GASPALS",
    r"D:\AnmationBP\ALSV4Host",
    r"D:\AnmationBP\GameAnimationSample",
    r"D:\AnmationBP\GameAnimationSample-2",
    r"D:\AnmationBP\Init",
    r"D:\AnmationBP\ALS_UE58",
    r"D:\AnmationBP\Unreal-3rd-Person-Parkour",
]

ALL_SHARED_PLUGINS = ("AnimLoco", "BlueprintDumpTool", "VibeUE")


def _is_reparse_point(path: str) -> bool:
    if not os.path.lexists(path):
        return False
    try:
        return bool(os.lstat(path).st_file_attributes & 0x0400)  # FILE_ATTRIBUTE_REPARSE_POINT
    except AttributeError:
        return os.path.islink(path)


def _remove_existing(path: str) -> None:
    if not os.path.lexists(path):
        return
    if _is_reparse_point(path):
        # Remove NTFS junction / symlink without touching target contents
        os.rmdir(path)
    elif os.path.isdir(path):
        shutil.rmtree(path)
    else:
        os.remove(path)


def _preserve_binaries_if_needed(src_plugin_dir: str, dst_plugin_dir: str) -> None:
    """Preserve generated host binaries before replacing a physical plugin directory.

    UE writes plugin DLLs and the ``UnrealEditor.modules`` manifest into the
    host plugin directory.  The source tree intentionally keeps those files
    ignored, so a later ``--copy`` must carry them forward or the next editor
    launch reports the module as incompatible until another build completes.
    """
    if not os.path.isdir(dst_plugin_dir) or _is_reparse_point(dst_plugin_dir):
        return
    for sub in ("Binaries", "Intermediate"):
        dst_sub = os.path.join(dst_plugin_dir, sub)
        src_sub = os.path.join(src_plugin_dir, sub)
        if not os.path.isdir(dst_sub):
            continue
        os.makedirs(src_sub, exist_ok=True)
        for root, _dirs, files in os.walk(dst_sub):
            relative = os.path.relpath(root, dst_sub)
            target_root = src_sub if relative == "." else os.path.join(src_sub, relative)
            os.makedirs(target_root, exist_ok=True)
            for filename in files:
                source_file = os.path.join(root, filename)
                target_file = os.path.join(target_root, filename)
                if not os.path.exists(target_file) or os.path.getmtime(source_file) > os.path.getmtime(target_file):
                    print(f"[preserve] Copying {source_file} -> {target_file}")
                    shutil.copy2(source_file, target_file)


def link_or_copy_plugin(host_dir: str, plugin_name: str, use_junction: bool = True) -> None:
    src_dir = os.path.join(UNREAL_PLUGINS_DIR, plugin_name)
    if not os.path.isdir(src_dir):
        raise FileNotFoundError(f"Authoritative plugin directory not found: {src_dir}")

    plugins_dir = os.path.join(host_dir, "Plugins")
    os.makedirs(plugins_dir, exist_ok=True)

    if plugin_name == "AnimLoco":
        legacy_dir = os.path.join(plugins_dir, "AnimBuildEditor")
        if os.path.lexists(legacy_dir):
            print(f"[sync] Removing legacy Plugins/AnimBuildEditor in {host_dir}")
            _remove_existing(legacy_dir)

    dst_dir = os.path.join(plugins_dir, plugin_name)
    if use_junction:
        _preserve_binaries_if_needed(src_dir, dst_dir)
        _remove_existing(dst_dir)
        subprocess.run(
            ["cmd", "/c", "mklink", "/J", dst_dir, src_dir],
            check=True,
            capture_output=True,
            text=True,
        )
        print(f"[junction] {dst_dir} ==> {src_dir}")
    else:
        _preserve_binaries_if_needed(src_dir, dst_dir)
        _remove_existing(dst_dir)
        os.makedirs(dst_dir, exist_ok=True)
        for item in os.listdir(src_dir):
            if item in ("Intermediate",):
                continue
            s = os.path.join(src_dir, item)
            d = os.path.join(dst_dir, item)
            if os.path.isdir(s):
                shutil.copytree(s, d)
            else:
                shutil.copy2(s, d)
        print(f"[copy] Synced {plugin_name} -> {dst_dir}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--hosts", nargs="*", default=[r"D:\AnmationBP\GASPALS"], help="Host project directories")
    ap.add_argument("--all", action="store_true", help="Apply to all 7 UE 5.8 host projects")
    ap.add_argument(
        "--plugins",
        nargs="*",
        default=["AnimLoco"],
        choices=list(ALL_SHARED_PLUGINS),
        help="Which plugins from tools/unreal-plugins/ to sync/junction",
    )
    ap.add_argument("--all-plugins", action="store_true", help="Sync/junction AnimLoco, BlueprintDumpTool, and VibeUE")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--junction", dest="use_junction", action="store_true", default=True, help="Create NTFS Directory Junction (default)")
    mode.add_argument("--copy", dest="use_junction", action="store_false", help="Copy files instead of creating junction")
    args = ap.parse_args()

    targets = DEFAULT_HOSTS if args.all else args.hosts
    plugins = list(ALL_SHARED_PLUGINS) if args.all_plugins else args.plugins
    for h in targets:
        if os.path.isdir(h):
            for p in plugins:
                link_or_copy_plugin(h, p, use_junction=args.use_junction)
        else:
            print(f"[warn] Host directory not found: {h}")


if __name__ == "__main__":
    main()
