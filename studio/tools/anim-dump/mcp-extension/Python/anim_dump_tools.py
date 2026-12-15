"""
Anim dump tools for chongdashu/unreal-mcp (Python FastMCP side).

Studio extension written for Claude Code Game Studios, 2026-11-03. Pairs with
Cpp/UnrealMCPAnimDumpCommands.{h,cpp}; install steps: tools/anim-dump/INSTALL.md.
Every tool here is read-only: it never modifies, saves or compiles an asset.
"""

import logging
from typing import Any, Dict

from mcp.server.fastmcp import FastMCP, Context

logger = logging.getLogger("UnrealMCP")


def _call(command: str, params: Dict[str, Any]) -> Dict[str, Any]:
    """Send one command over the plugin's TCP socket and unwrap the bridge envelope."""
    from unreal_mcp_server import get_unreal_connection

    unreal = get_unreal_connection()
    if not unreal:
        return {"success": False, "error": "Failed to connect to Unreal Engine (is the UnrealMCP plugin running?)"}
    response = unreal.send_command(command, params)
    if not response:
        return {"success": False, "error": "No response from Unreal Engine"}
    if response.get("status") == "error":
        return {"success": False, "error": response.get("error", "unknown error")}
    result = response.get("result", response)
    if isinstance(result, dict) and "data" in result:
        return {"success": True, **result["data"]}
    return result


def register_anim_dump_tools(mcp: FastMCP):
    """Register the read-only AnimBP / Blueprint / Chooser dump tools."""

    @mcp.tool()
    def dump_anim_bp(ctx: Context, asset_path: str, max_chars: int = 200000) -> Dict[str, Any]:
        """Dump an Animation Blueprint as structured text: pose chain from the Output Pose,
        every state machine (entry, states, transitions with reconstructed rule expressions,
        blend type/duration/priority), cached poses, linked anim layers, variables with
        defaults, EventGraph and function exec chains.

        Needs the BlueprintDumpTool plugin enabled. Read-only.

        Args:
            asset_path: Content path, e.g. "/Game/Characters/ABP_Hero" (".ABP_Hero" suffix optional)
            max_chars: Truncate the returned text after this many characters (the file on disk is whole)
        """
        return _call("dump_anim_bp", {"asset_path": asset_path, "max_chars": max_chars})

    @mcp.tool()
    def dump_blueprint(ctx: Context, asset_path: str, max_chars: int = 200000) -> Dict[str, Any]:
        """Dump any Blueprint (components C++ and BP, class-default overrides vs parent,
        variables, interfaces, EventGraph and function exec chains) or any other asset
        (DataAsset, BehaviorTree, Blackboard, curves, DataTable, user struct/enum; anything
        else as a property diff against its class defaults).

        Needs the BlueprintDumpTool plugin enabled. Read-only.

        Args:
            asset_path: Content path of the asset
            max_chars: Truncate the returned text after this many characters
        """
        return _call("dump_blueprint", {"asset_path": asset_path, "max_chars": max_chars})

    @mcp.tool()
    def dump_chooser_table(
        ctx: Context,
        asset_path: str,
        recursive: bool = False,
        max_rows: int = 500,
        max_depth: int = 8,
    ) -> Dict[str, Any]:
        """Dump a Chooser Table as JSON (schema "studio.chooser-dump/1"): context data,
        result type, every column (struct + row-value property), a row-aligned view
        (result struct + result fields + one cell per column + disabled flag), the
        fallback result, and the nested choosers it references.

        Walks the table by reflection; properties the engine version does not declare are
        listed under "missing_properties". Needs the Chooser plugin. Read-only.

        Args:
            asset_path: Content path of the UChooserTable
            recursive: Also dump every nested/referenced chooser table (under "nested_dumps")
            max_rows: Row cap for the row view (row_count always reports the real total)
            max_depth: Struct nesting depth before values fall back to export text
        """
        return _call(
            "dump_chooser_table",
            {"asset_path": asset_path, "recursive": recursive, "max_rows": max_rows, "max_depth": max_depth},
        )

    logger.info("Anim dump tools registered successfully")
