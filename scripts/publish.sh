#!/bin/sh
# publish.sh <profile folder or .pnk> [notes.tsv]: puts a game's new kit in this repository and publishes it.
#
# Makes the kit from a profile folder (dm/games/<TID>), or takes a .pnk as it is. Signs it, replaces the game's old kit, writes the signed
# index, checks everything (verify.sh), then commits and pushes. Players get it with Download the latest kit in the app, once GitHub's
# copy is fresh (up to 5 minutes).
#
# PEANUTS: the peanuts CLI. PEANUTS_KITS_SEED: the file with the official seed, which is never in a repository. NO_PUSH=1: stop after the commit.
set -eu
: "${PEANUTS:?set PEANUTS to the peanuts CLI}" "${PEANUTS_KITS_SEED:?set PEANUTS_KITS_SEED to the seed file}"
[ $# -ge 1 ] || { echo "usage: publish.sh <profile folder or .pnk> [notes.tsv]" >&2; exit 2; }
abs() { (cd "$(dirname "$1")" && echo "$(pwd -W 2>/dev/null || pwd)/$(basename "$1")"); }
src=$(abs "$1"); notes=${2:+$(abs "$2")}
cd "$(dirname "$0")/.."
[ -z "$(git status --porcelain)" ] || { echo "this checkout has changes: commit or undo them first" >&2; exit 1; }
git pull -q --ff-only
tmp=$(mktemp -d); tmp=$(cd "$tmp" && { pwd -W 2>/dev/null || pwd; })
trap 'rm -rf "$tmp"' EXIT
mkdir "$tmp/made" "$tmp/notes" "$tmp/signed" "$tmp/index"
if [ -d "$src" ]; then
	tid=$(basename "$src")
	if [ -n "$notes" ]; then cp "$notes" "$tmp/notes/$tid.tsv"; elif [ -f "kits/$tid/notes.tsv" ]; then cp "kits/$tid/notes.tsv" "$tmp/notes/$tid.tsv"; fi
	"$PEANUTS" kit export "$src" --out-dir "$tmp/made" --notes "$tmp/notes"
	src=$(ls "$tmp"/made/*.pnk)
fi
"$PEANUTS" kit sign "$src" --seed-file "$PEANUTS_KITS_SEED" --out-dir "$tmp/signed"
kit=$(ls "$tmp"/signed/*.pnk); name=$(basename "$kit"); tid=${name%%-*}; rest=${name#*-}; ver=${rest%-*}
for old in "kits/$tid"/*.pnk; do
	[ -f "$old" ] || continue
	was=$(basename "$old"); was=${was#*-}; was=${was%-*}
	[ "$was" != "$ver" ] && [ "$(printf '%s\n%s\n' "$was" "$ver" | sort -V | tail -1)" = "$ver" ] ||
		{ echo "$tid: kit $ver is not newer than the published $was" >&2; exit 1; }
	rm "$old"
done
mkdir -p "kits/$tid"
cp "$kit" "kits/$tid/"
[ -z "$notes" ] || cp "$notes" "kits/$tid/notes.tsv"
"$PEANUTS" kit index . --out-dir "$tmp/index" --seed-file "$PEANUTS_KITS_SEED" >/dev/null
cp "$tmp/index/index.toml" "$tmp/index/index.sig" .
sh scripts/verify.sh "$PEANUTS"
git add kits index.toml index.sig
git commit -q -m "$tid: kit $ver"
[ -n "${NO_PUSH:-}" ] || git push -q origin HEAD:main
echo "published $tid $ver"
