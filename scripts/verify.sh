#!/bin/sh
# verify.sh [peanuts CLI]: check every kit in this repository, and its index.
#
# Each kits/<TID>/ holds exactly one kit, <TID>-<version>-<sha12>.pnk, of that title, and `peanuts kit verify` passes it: schema,
# digests, text only (no binaries, no game data), size caps, its name, its signature tier, its min_core_abi, and its baseline not
# below FLOOR, the default-gate floor of the app line the kits are published for (0 when unset).
# Then the index: index.toml and its signature index.sig, which the publish step writes with the official seed (`peanuts kit index .
# --seed-file <seed>`). `peanuts kit verify-index` checks the signature against the official key the CLI pins (DEV_PUBKEY: a test
# key instead), every row's SHA-256 against its kit, and that it lists every kit as it is, so a kit changed without a new signed
# index fails here. INDEX_DIR names another folder holding the two files.
# PEANUTS or the first argument names the CLI.
# Exits non-zero on the first kit that fails, after naming it.
set -eu
cd "$(dirname "$0")/.."
PEANUTS=${1:-${PEANUTS:-peanuts}}
FLOOR=${FLOOR:-0}
command -v "$PEANUTS" >/dev/null 2>&1 || [ -x "$PEANUTS" ] || { echo "no peanuts CLI ($PEANUTS)" >&2; exit 2; }

n=0
for dir in kits/*/; do
	tid=$(basename "$dir")
	case $tid in
	[0-9A-F][0-9A-F][0-9A-F][0-9A-F][0-9A-F][0-9A-F][0-9A-F][0-9A-F][0-9A-F][0-9A-F][0-9A-F][0-9A-F][0-9A-F][0-9A-F][0-9A-F][0-9A-F]) ;;
	*) echo "$dir: not a title ID folder" >&2; exit 1 ;;
	esac
	set -- "$dir"*.pnk
	[ $# -eq 1 ] && [ -f "$1" ] || { echo "$dir: wants exactly one .pnk, has $#" >&2; exit 1; }
	case $(basename "$1") in "$tid"-*) ;; *) echo "$1: not a kit of $tid" >&2; exit 1 ;; esac
	for f in "$dir"*; do
		case $(basename "$f") in *.pnk | notes.tsv) ;; *) echo "$f: a title folder holds its kit and notes.tsv only" >&2; exit 1 ;; esac
	done
	"$PEANUTS" kit verify --floor "$FLOOR" "$1" >/dev/null || { echo "$1: kit verify failed" >&2; exit 1; }
	n=$((n + 1))
done
[ "$n" -gt 0 ] || { echo "no kits" >&2; exit 1; }

INDEX_DIR=${INDEX_DIR:-.}
"$PEANUTS" kit verify-index . --index-dir "$INDEX_DIR" ${DEV_PUBKEY:+--dev-pubkey-hex "$DEV_PUBKEY"} >/dev/null ||
	{ echo "$INDEX_DIR/index.toml: index check failed (a kit changed without a new signed index?)" >&2; exit 1; }
echo "verified $n kits (floor $FLOOR), index signed and every row its kit's"
