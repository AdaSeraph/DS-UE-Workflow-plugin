#!/usr/bin/env bash
# render-template.sh — render the CCGS minimal Lyra template into an Unreal project.
#
# Emits observations, never verdicts ("$DSH_UE_STUDIO_ROOT/STUDIO.md" § Context Management): one line per file
# with what happened to it. /lyra-bootstrap decides what the observations mean.
#
#   written          the file did not exist and was rendered
#   present          the file exists and is identical to the rendered template
#   present-differs  the file exists and differs — NOT overwritten; the lead reconciles it
#   would-write      --dry-run: the file does not exist and would be rendered
#   unlisted         a template file with no manifest entry — not rendered
#   missing-template a manifest entry with no template file behind it
#
# Usage:
#   render-template.sh --project <dir> --module <Module> --prefix <Prefix> [--stage <n>] [--dry-run]
#
# Plugins render to <project>/Plugins/<Plugin>/ (framework names kept); module files render to
# <project>/Source/<Module>/ with {{PREFIX}}, {{MODULE}} and {{MODULE_API}} substituted.
# Config fragments are never rendered here — /lyra-bootstrap shows them as diffs.

set -u

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TPL="$HERE/templates"
MANIFEST="$TPL/manifest.yaml"

PROJECT="" MODULE="" PREFIX="" STAGE="" DRY=0

usage() {
	sed -n '2,22p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
	exit 2
}

while [ $# -gt 0 ]; do
	case "$1" in
		--project) PROJECT="${2:-}"; shift 2 ;;
		--module)  MODULE="${2:-}"; shift 2 ;;
		--prefix)  PREFIX="${2:-}"; shift 2 ;;
		--stage)   STAGE="${2:-}"; shift 2 ;;
		--dry-run) DRY=1; shift ;;
		-h|--help) usage ;;
		*) echo "unknown argument: $1" >&2; usage ;;
	esac
done

[ -n "$PROJECT" ] && [ -n "$MODULE" ] && [ -n "$PREFIX" ] || usage
[ -f "$MANIFEST" ] || { echo "error: manifest not found: $MANIFEST" >&2; exit 2; }
[ -d "$PROJECT" ] || { echo "error: project directory not found: $PROJECT" >&2; exit 2; }

if ! printf '%s' "$PREFIX" | grep -Eq '^[A-Z][A-Za-z0-9]{0,7}$'; then
	echo "error: prefix must be 1-8 alphanumerics starting with a capital letter: '$PREFIX'" >&2; exit 2
fi
if [ "$PREFIX" = "Lyra" ]; then
	echo "error: the prefix replaces Lyra; it may not be 'Lyra'" >&2; exit 2
fi
if ! printf '%s' "$MODULE" | grep -Eq '^[A-Za-z_][A-Za-z0-9_]*$'; then
	echo "error: module name is not a valid identifier: '$MODULE'" >&2; exit 2
fi
if [ -n "$STAGE" ] && ! printf '%s' "$STAGE" | grep -Eq '^[0-9]$'; then
	echo "error: --stage takes a single stage number" >&2; exit 2
fi

API="$(printf '%s' "$MODULE" | tr '[:lower:]' '[:upper:]')_API"

# Print "<key>\t<stage>" for each entry of a manifest section.
manifest_section() {
	awk -v sec="$1:" '
		/^[^ #]/ { insec = ($0 == sec); next }
		insec && /^  [^ #]/ {
			line = $0; sub(/^  /, "", line)
			split(line, parts, "# lyra:"); kv = parts[1]; sub(/[ \t]+$/, "", kv)
			n = index(kv, ": ")
			if (n > 0) print substr(kv, 1, n - 1) "\t" substr(kv, n + 2)
		}
	' "$MANIFEST"
}

render_to() { # <src> <dest>
	local src="$1" dest="$2" tmp
	tmp="$(mktemp)"
	sed -e "s/{{PREFIX}}/$PREFIX/g" -e "s/{{MODULE_API}}/$API/g" -e "s/{{MODULE}}/$MODULE/g" "$src" > "$tmp"
	if [ -e "$dest" ]; then
		if cmp -s "$tmp" "$dest"; then echo "present	$dest"; else echo "present-differs	$dest"; fi
		rm -f "$tmp"
		return
	fi
	if [ "$DRY" -eq 1 ]; then
		echo "would-write	$dest"; rm -f "$tmp"; return
	fi
	mkdir -p "$(dirname "$dest")"
	mv "$tmp" "$dest"
	echo "written	$dest"
}

stage_selected() { [ -z "$STAGE" ] || [ "$1" = "$STAGE" ]; }

# --- plugins ---------------------------------------------------------------------------------
while IFS="$(printf '\t')" read -r plugin stage; do
	[ -n "$plugin" ] || continue
	stage_selected "$stage" || continue
	if [ ! -d "$TPL/plugins/$plugin" ]; then
		echo "missing-template	plugins/$plugin"; continue
	fi
	(cd "$TPL/plugins/$plugin" && find . -type f | sed 's|^\./||' | sort) | while read -r rel; do
		render_to "$TPL/plugins/$plugin/$rel" "$PROJECT/Plugins/$plugin/$(printf '%s' "$rel" | sed "s/{{PREFIX}}/$PREFIX/g")"
	done
done <<EOF
$(manifest_section plugins)
EOF

for dir in "$TPL/plugins"/*/; do
	name="$(basename "$dir")"
	manifest_section plugins | cut -f1 | grep -qx "$name" || echo "unlisted	plugins/$name"
done

# --- module ----------------------------------------------------------------------------------
MODULE_KEYS="$(manifest_section module)"
while IFS="$(printf '\t')" read -r key stage; do
	[ -n "$key" ] || continue
	stage_selected "$stage" || continue
	ls "$TPL/module/$key".* >/dev/null 2>&1 || echo "missing-template	module/$key"
done <<EOF
$MODULE_KEYS
EOF

(cd "$TPL/module" 2>/dev/null && find . -type f | sed 's|^\./||' | sort) | while read -r rel; do
	key="${rel%.*}"
	stage="$(printf '%s\n' "$MODULE_KEYS" | awk -F'\t' -v k="$key" '$1 == k { print $2 }')"
	if [ -z "$stage" ]; then echo "unlisted	module/$rel"; continue; fi
	stage_selected "$stage" || continue
	render_to "$TPL/module/$rel" "$PROJECT/Source/$MODULE/$(printf '%s' "$rel" | sed "s/{{PREFIX}}/$PREFIX/g")"
done
