#!/usr/bin/env bash
# lyra-source.sh — find the Lyra reference source on this machine, and map template files to it.
#
# Emits observations, never verdicts ("$DSH_UE_STUDIO_ROOT/STUDIO.md" § Context Management). /lyra-bootstrap and
# unreal-specialist decide what they mean; "$DSH_UE_STUDIO_ROOT/docs/lyra-source-resolution.md" is the contract.
#
# Usage:
#   lyra-source.sh [resolve] [--lyra <dir>] [--pin <Major.Minor>]
#       Walks the Lyra source ladder and prints one line per candidate, then a summary:
#         candidate <n> <origin> <path> <state> <version>
#         lyra_source: <path> | none
#         lyra_version: <M.m.p> | unknown
#         pin: <M.m> | unknown
#         lyra_matches_pin: yes | no | unknown
#         template_version: <M.m>
#         template_matches_pin: yes | no | unknown
#
#   lyra-source.sh counterparts --lyra <dir> [--prefix <Prefix>]
#       For every template file, prints: found|missing|studio-only <template> <lyra counterpart>
#
# Ladder (first valid wins): --lyra / LYRA_SOURCE_PATH → lyra-path.local → the engine source
# (UE_SOURCE_PATH / engine-path.local) → project.yaml engine.path. A candidate is valid when
# <dir>/Source/LyraGame/LyraGame.Build.cs exists. Launcher installs carry no Samples/Games/Lyra.

set -u

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/../../.." && pwd)"
MANIFEST="$HERE/templates/manifest.yaml"
REF="$DSH_UE_STUDIO_ROOT/engine-reference/unreal"

MODE="resolve"
LYRA_ARG="" PIN_ARG="" PREFIX_ARG=""

if [ $# -gt 0 ] && [ "${1#--}" = "$1" ]; then
	MODE="$1"; shift
fi
while [ $# -gt 0 ]; do
	case "$1" in
		--lyra)   LYRA_ARG="${2:-}"; shift 2 ;;
		--pin)    PIN_ARG="${2:-}"; shift 2 ;;
		--prefix) PREFIX_ARG="${2:-}"; shift 2 ;;
		-h|--help) sed -n '2,24p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
		*) echo "unknown argument: $1" >&2; exit 2 ;;
	esac
done

trim() { sed 's/^[[:space:]]*//; s/[[:space:]]*$//; s/^"//; s/"$//; s/\r$//'; }

first_line() { [ -f "$1" ] && grep -v '^[[:space:]]*#' "$1" | grep -v '^[[:space:]]*$' | head -1 | trim; }

# engine.<key> from project.yaml (two-space indented under the top-level engine: block).
project_engine_value() {
	[ -f "$REPO/project.yaml" ] || return 0
	awk -v key="$1" '
		/^[^ #]/ { inblk = ($0 ~ /^engine:/); next }
		inblk && $0 ~ "^  " key ":" { sub("^  " key ":[ \t]*", ""); sub(/[ \t]+#.*/, ""); print; exit }
	' "$REPO/project.yaml" | trim
}

build_version() { # <engine root> → M.m.p
	local f="$1/Engine/Build/Build.version"
	[ -f "$f" ] || return 0
	local maj min pat
	maj=$(grep -o '"MajorVersion"[^,]*' "$f" | grep -o '[0-9]\+')
	min=$(grep -o '"MinorVersion"[^,]*' "$f" | grep -o '[0-9]\+')
	pat=$(grep -o '"PatchVersion"[^,]*' "$f" | grep -o '[0-9]\+')
	[ -n "$maj" ] && echo "$maj.$min.$pat"
}

lyra_version() { # <lyra dir> → version of the engine tree it sits in, else the .uproject association
	local dir="$1" v
	v=$(build_version "$dir/../../..")
	if [ -n "$v" ]; then echo "$v"; return; fi
	local up
	up=$(ls "$dir"/*.uproject 2>/dev/null | head -1)
	[ -n "$up" ] && grep -o '"EngineAssociation"[^,]*' "$up" | grep -o '[0-9]\+\.[0-9]\+' | head -1
}

major_minor() { echo "$1" | grep -o '^[0-9]\+\.[0-9]\+'; }

# ------------------------------------------------------------------------------------------------
if [ "$MODE" = "resolve" ]; then
	PIN="$PIN_ARG"
	[ -n "$PIN" ] || PIN=$(major_minor "$(project_engine_value version)")
	[ -n "$PIN" ] || PIN=$(grep -m1 '^| \*\*Engine Version\*\*' "$REF/VERSION.md" 2>/dev/null | grep -o '[0-9]\+\.[0-9]\+' | head -1)
	[ -n "$PIN" ] || PIN="unknown"

	TEMPLATE_VERSION=$(grep '^template_version:' "$MANIFEST" | cut -d: -f2 | trim)

	n=0
	CHOSEN="" CHOSEN_VERSION=""
	consider() { # <origin> <dir>
		n=$((n + 1))
		local origin="$1" dir="$2" state version
		if [ -z "$dir" ]; then
			echo "candidate $n $origin - not-set -"
			return
		fi
		dir="${dir%/}"
		if [ -f "$dir/Source/LyraGame/LyraGame.Build.cs" ]; then
			state="valid"
			version=$(lyra_version "$dir")
			[ -n "$version" ] || version="unknown"
		elif [ -d "$dir" ]; then
			state="no-lyra-source"; version="-"
		else
			state="not-found"; version="-"
		fi
		echo "candidate $n $origin $dir $state $version"
		if [ "$state" = "valid" ] && [ -z "$CHOSEN" ]; then
			CHOSEN="$dir"; CHOSEN_VERSION="$version"
		fi
	}

	consider "arg-or-LYRA_SOURCE_PATH" "${LYRA_ARG:-${LYRA_SOURCE_PATH:-}}"
	consider "lyra-path.local" "$(first_line "$REF/lyra-path.local")"
	ENGINE_SOURCE="${UE_SOURCE_PATH:-$(first_line "$REF/engine-path.local")}"
	consider "engine-source" "${ENGINE_SOURCE:+$ENGINE_SOURCE/Samples/Games/Lyra}"
	ENGINE_PATH="$(project_engine_value path)"
	consider "project.yaml-engine.path" "${ENGINE_PATH:+$ENGINE_PATH/Samples/Games/Lyra}"

	echo "lyra_source: ${CHOSEN:-none}"
	echo "lyra_version: ${CHOSEN_VERSION:-unknown}"
	echo "pin: $PIN"

	if [ -z "$CHOSEN" ] || [ "$PIN" = "unknown" ] || [ "${CHOSEN_VERSION:-unknown}" = "unknown" ]; then
		echo "lyra_matches_pin: unknown"
	elif [ "$(major_minor "$CHOSEN_VERSION")" = "$PIN" ]; then
		echo "lyra_matches_pin: yes"
	else
		echo "lyra_matches_pin: no"
	fi

	echo "template_version: $TEMPLATE_VERSION"
	if [ "$PIN" = "unknown" ]; then
		echo "template_matches_pin: unknown"
	elif [ "$TEMPLATE_VERSION" = "$PIN" ]; then
		echo "template_matches_pin: yes"
	else
		echo "template_matches_pin: no"
	fi
	exit 0
fi

# ------------------------------------------------------------------------------------------------
if [ "$MODE" = "counterparts" ]; then
	[ -n "$LYRA_ARG" ] || { echo "error: counterparts needs --lyra <dir>" >&2; exit 2; }
	LYRA="${LYRA_ARG%/}"
	[ -f "$LYRA/Source/LyraGame/LyraGame.Build.cs" ] || { echo "error: no Lyra source at $LYRA" >&2; exit 2; }
	TPL="$HERE/templates"

	find_by_name() { find "$1" -type f -name "$2" 2>/dev/null | head -1; }

	# Plugins: same file name somewhere under the Lyra plugin (layouts differ: Source/Public vs Source/<Module>/Public).
	(cd "$TPL/plugins" && find . -type f | sed 's|^\./||' | sort) | while read -r rel; do
		plugin="${rel%%/*}"
		hit=$(find_by_name "$LYRA/Plugins/$plugin" "$(basename "$rel")")
		if [ -n "$hit" ]; then echo "found	plugins/$rel	${hit#$LYRA/}"; else echo "missing	plugins/$rel	Plugins/$plugin/.../$(basename "$rel")"; fi
	done

	# Module: {{PREFIX}} → Lyra under Source/LyraGame, unless the manifest overrides it.
	awk '
		/^[^ #]/ { insec = ($0 == "module:"); next }
		insec && /^  [^ #]/ {
			line = $0; sub(/^  /, "", line)
			override = ""
			if (index(line, "# lyra:") > 0) { override = substr(line, index(line, "# lyra:") + 7); gsub(/^[ \t]+|[ \t]+$/, "", override) }
			split(line, parts, ":"); print parts[1] "\t" override
		}
	' "$MANIFEST" | while IFS="$(printf '\t')" read -r key override; do
		for ext in h cpp; do
			[ -f "$TPL/module/$key.$ext" ] || continue
			if [ "$override" = "none" ]; then
				echo "studio-only	module/$key.$ext	-"
				continue
			fi
			if [ -n "$override" ]; then
				target="Source/LyraGame/$override.$ext"
			else
				target="Source/LyraGame/$(printf '%s' "$key" | sed 's/{{PREFIX}}/Lyra/g').$ext"
			fi
			if [ -f "$LYRA/$target" ]; then
				echo "found	module/$key.$ext	$target"
			else
				hit=$(find_by_name "$LYRA/Source/LyraGame" "$(basename "$target")")
				if [ -n "$hit" ]; then echo "found	module/$key.$ext	${hit#$LYRA/}"; else echo "missing	module/$key.$ext	$target"; fi
			fi
		done
	done
	exit 0
fi

echo "unknown mode: $MODE (resolve | counterparts)" >&2
exit 2
