#!/usr/bin/env bash
# install-studio-mcp.sh — install the studio's MCP set for this project in one command.
#
# Same as `bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" install [options]`: reads the engine
# version from the .uproject and sets up, in order,
#   UE 5.8+    epic → vibeue → blueprint-dump → animloco
#   UE 5.4–5.7 ue-mcp → blueprint-dump
# plus anim-dump with --with-anim-dump. Asks before every write; --dry-run shows the plan;
# --yes approves every write (an agent passes it only after the user approved the plan).
# Use --copy or --junction to choose how AnimLoco is deployed. The default is copy (so the
# Unreal Editor never writes binaries/intermediate files into the installed DSH plugin tree).
#
# Examples:
#   bash "$DSH_UE_STUDIO_ROOT/tools/mcp/install-studio-mcp.sh" --dry-run
#   bash "$DSH_UE_STUDIO_ROOT/tools/mcp/install-studio-mcp.sh"
#   bash "$DSH_UE_STUDIO_ROOT/tools/mcp/install-studio-mcp.sh" --with-anim-dump
#   bash "$DSH_UE_STUDIO_ROOT/tools/mcp/install-studio-mcp.sh" --ue 5.8              (source build: no 5.x association)
#   bash "$DSH_UE_STUDIO_ROOT/tools/mcp/install-studio-mcp.sh" --channels epic,blueprint-dump
#   bash "$DSH_UE_STUDIO_ROOT/tools/mcp/install-studio-mcp.sh" --channels animloco --project <path> --animloco-port 8017 --copy
#
# Generate DSH server config (cordis.patch.yml YAML or Settings JSON):
#   bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" dsh-config --format yaml --project <path>
#
# All options: bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" --help.
# Exit: 0 done, 1 not (fully) done, 2 usage.

case "${1:-}" in -h|--help) awk 'NR > 1 && /^#/ { sub(/^# ?/, ""); print; next } NR > 1 { exit }' "$0"; exit 0 ;; esac
exec bash "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/setup-mcp.sh" install "$@"
