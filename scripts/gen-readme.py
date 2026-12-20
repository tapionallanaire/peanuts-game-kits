#!/usr/bin/env python3
"""Generate README.md from index.toml, signed .pnk archives, and kits/<TID>/notes.tsv.

Modeled on https://github.com/davdxpx/peanuts-kits so the catalog table, badges,
and Engine Factory summary stay in sync with every published .pnk kit.

Usage:
    python3 scripts/gen-readme.py           # write README.md
    python3 scripts/gen-readme.py --check   # exit 1 if README.md is out of date
"""
from collections import Counter
from pathlib import Path
import re
import sys
import tomllib
import zipfile

ROOT = Path(__file__).resolve().parents[1]
REPO = "https://github.com/tapionallanaire/peanuts-game-kits"
RUST_REPO = "https://github.com/tapionallanaire/peanuts-native-rust"
UPSTREAM_REPO = "https://github.com/igawa6/peanuts-native"


def ascii_clean(text: str) -> str:
    rep = {
        "\u2014": "-",
        "\u2013": "-",
        "\u2212": "-",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u00ae": "",
        "\u2122": "",
        "\u00e9": "e",
        "\u00c9": "E",
        "\u00e8": "e",
        "\u00ea": "e",
        "\u00e0": "a",
        "\u00e1": "a",
        "\u00ed": "i",
        "\u00f3": "o",
        "\u00fa": "u",
        "\u00fc": "u",
        "\u00f6": "o",
        "\u00e4": "a",
        "\u00f1": "n",
        "\u00d7": "x",
        "\u2026": "...",
    }
    for k, v in rep.items():
        text = text.replace(k, v)
    return text.encode("ascii", "ignore").decode("ascii").strip()


def badge(login: str) -> str:
    safe = login.replace("-", "--")
    return (
        f'<a href="https://github.com/{login}"><img '
        f'src="https://img.shields.io/badge/{safe}-181717?style=flat-square'
        f'&logo=github&logoColor=white" style="vertical-align: middle;" '
        f'alt="{login}"></a>'
    )


def has_word(text: str, word: str) -> bool:
    return re.search(rf"(?<![a-z0-9_]){re.escape(word)}(?![a-z0-9_])", text) is not None


def infer_gfx_api(rt: dict, names: set[str]) -> str:
    explicit = rt.get("gfx_api")
    if explicit and explicit != "nvn":
        return explicit
    if "gl_capture.tsv" in names or any(n.endswith("/gl_capture.tsv") for n in names):
        return "desktop_gl"
    tsv = rt.get("legacy_game_tsv", "") or ""
    comments = []
    for line in tsv.splitlines():
        s = line.strip()
        if not s:
            continue
        if s.startswith("#"):
            comments.append(s.lower())
            continue
        key = s.split("\t", 1)[0].strip()
        if key in ("guest_vulkan", "guest_vulkan_version", "guest_spirv"):
            return "guest_vulkan"
        if key == "shader_note":
            low = s.lower()
            if "gl layer" in low or ("no nvn shaders" in low and "glsl" in low):
                return "desktop_gl"
            if "imports vulkan" in low or ("spir-v" in low and "hagi" in low):
                return "guest_vulkan"
    c = "\n".join(comments)
    if "android gl path" in c or "through the gl layer" in c or "calls egl and compiles glsl" in c:
        return "desktop_gl"
    if "imports vulkan, not nvn" in c:
        return "guest_vulkan"
    return "nvn"


def infer_engine_family(rt: dict) -> str:
    explicit = rt.get("engine_family") or "generic"
    if explicit != "generic":
        return explicit
    tsv = rt.get("legacy_game_tsv", "") or ""
    data_lines, comment_lines = [], []
    for line in tsv.splitlines():
        s = line.strip()
        if not s:
            continue
        if s.startswith("#"):
            comment_lines.append(s.lower())
        else:
            data_lines.append(s.lower())
    d = "\n".join(data_lines)
    c = "\n".join(comment_lines)
    if any(t in d for t in ("uepak", "ue_fps_cvar", "ue_malloc", ".ucas", ".utoc")):
        return "ue5" if ("unreal engine 5" in c or has_word(c, "ue5")) else "ue4"
    if any(t in d for t in ("il2cpp", "unityplayer", "globalgamemanagers")):
        return "unity"
    if ".sdfdata" in d or ".sdftoc" in d:
        return "snowdrop"
    if any(t in d for t in (".ktsl2", ".g1t", ".g1l")):
        return "ktgl"
    if any(t in d for t in ("bfres", "sarc", "gsys", "sead")):
        return "sead"
    if "xenoblade" in d or "monolith" in d:
        return "monolith"
    if "idtech" in d or has_word(d, "doom"):
        return "idtech"
    if "unreal engine 5" in c or has_word(c, "ue5"):
        return "ue5"
    if has_word(c, "unreal") or has_word(c, "ue4"):
        return "ue4"
    if has_word(c, "snowdrop"):
        return "snowdrop"
    if has_word(c, "ktgl") or "koei tecmo" in c:
        return "ktgl"
    if "rgg studio" in c or has_word(c, "yakuza"):
        return "rgg"
    if has_word(c, "sead") or has_word(c, "nintendoware"):
        return "sead"
    if has_word(c, "unity") or has_word(c, "il2cpp"):
        return "unity"
    if has_word(c, "monolith") or has_word(c, "xenoblade"):
        return "monolith"
    if has_word(c, "idtech") or has_word(c, "doom"):
        return "idtech"
    return "generic"


def parse_contributors(notes_path: Path) -> list[str]:
    if not notes_path.is_file():
        return []
    seen = []
    login_re = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")
    for line in notes_path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line or line.startswith("#") or line.startswith("version\t"):
            continue
        cols = line.split("\t")
        if len(cols) >= 3:
            cand = cols[2].strip()
            if cand and login_re.match(cand) and cand not in seen:
                seen.append(cand)
    return seen


def load_kits() -> list[dict]:
    index = tomllib.loads((ROOT / "index.toml").read_text(encoding="utf-8"))
    out = []
    for row in index.get("kits", []):
        tid = row["title_id"]
        ver = row["kit_version"]
        kit_dir = ROOT / "kits" / tid
        pnks = sorted(kit_dir.glob(f"{tid}-{ver}-*.pnk"))
        if not pnks:
            pnks = sorted(kit_dir.glob("*.pnk"))
        assert pnks, f"missing .pnk for {tid}"
        with zipfile.ZipFile(pnks[-1]) as z:
            names = set(z.namelist())
            kt = tomllib.loads(z.read("kit.toml").decode("utf-8"))
            rt = tomllib.loads(z.read("profile/runtime.toml").decode("utf-8"))
        name = ascii_clean(kt.get("name", tid)) or tid
        versions = []
        for b in kt.get("builds", []):
            dv = ascii_clean(str(b.get("display_version", "")))
            if dv and dv not in versions:
                versions.append(dv)
        game_update = ", ".join(versions) if versions else "?"
        companion = bool(kt.get("capabilities", {}).get("has_companion_anchors", False))
        family = infer_engine_family(rt)
        gfx_api = infer_gfx_api(rt, names)
        contributors = parse_contributors(kit_dir / "notes.tsv")
        out.append({
            "title_id": tid,
            "name": name,
            "game_update": game_update,
            "kit_version": ver,
            "companion": companion,
            "family": family,
            "gfx_api": gfx_api,
            "contributors": contributors,
        })
    out.sort(key=lambda r: (r["name"].casefold(), r["title_id"]))
    return out


def render_readme(kits: list[dict]) -> str:
    count = len(kits)
    by_gfx = Counter(k["gfx_api"] for k in kits)
    by_family = Counter(k["family"] for k in kits)

    gfx_order = ["nvn", "guest_vulkan", "desktop_gl"]
    gfx_summary = ", ".join(f"`{g}` ({by_gfx[g]})" for g in gfx_order if by_gfx[g])
    fam_summary = ", ".join(
        f"`{fam}` ({n})" for fam, n in sorted(by_family.items(), key=lambda kv: (-kv[1], kv[0]))
    )

    rows = []
    for k in kits:
        link = f"[{k['kit_version']}]({REPO}/tree/main/kits/{k['title_id']})"
        comp = "Yes" if k["companion"] else "No"
        engine_col = f"`{k['family']}` / `{k['gfx_api']}`"
        who = " ".join(badge(u) for u in k["contributors"])
        name_esc = k["name"].replace("|", "\\|")
        rows.append(
            f"| {name_esc} | `{k['title_id']}` | {k['game_update']} | {link} | {engine_col} | {comp} | {who} |"
        )

    games_table = (
        f"{count} games have a signed kit. Game update is the version of the game the kit is made for, "
        "Kit is the kit's own version, Engine / API is the resolved Engine Factory family and graphics "
        "frontend, Companion is whether the kit ships companion anchors, and Brought by credits the "
        "contributors who brought the profile to Peanuts Native.\n\n"
        "| Game | Title ID | Game update | Kit | Engine / API | Companion | Brought by |\n"
        "|---|---|---|---|---|---|---|\n"
        + "\n".join(rows)
        + "\n"
    )

    return (
        '<p align="center">\n'
        '  <img src="assets/pnk.svg" alt="Peanuts Native Game Kits" width="128">\n'
        "</p>\n\n"
        '<h1 align="center">Peanuts Native Game Kits</h1>\n\n'
        '<p align="center">\n'
        "  Every game Peanuts Native plays, and what makes it run well on your phone.\n"
        "</p>\n\n"
        "<!-- badges:start -->\n"
        '<p align="center">\n'
        f'  <img alt="games" src="https://img.shields.io/badge/games-{count}-1E5B3A">\n'
        '  <img alt="engine factory" src="https://img.shields.io/badge/engine_factory-aligned-2E7D32">\n'
        '  <img alt="license" src="https://img.shields.io/badge/license-GPL--3.0--only-blue">\n'
        "</p>\n"
        "<!-- badges:end -->\n\n"
        '<div align="center">\n'
        f'  <a href="{RUST_REPO}"><img src="https://img.shields.io/badge/Peanuts_Native_Rust-1E5B3A?style=for-the-badge&logo=rust&logoColor=white" alt="Peanuts Native Rust"></a>&nbsp;'
        f'<a href="{UPSTREAM_REPO}"><img src="https://img.shields.io/badge/Peanuts_Native-2E5A36?style=for-the-badge&logo=android&logoColor=white" alt="Peanuts Native"></a>\n'
        "</div>\n\n"
        "> [!NOTE]\n"
        "> You do not need to download anything here. Peanuts Native downloads the signed kit of every\n"
        "> game you add automatically and keeps it up to date.\n\n"
        "## Contents\n\n"
        "[What a kit is](#what-a-kit-is) | "
        "[Engine Factory alignment](#engine-factory-alignment) | "
        "[Get a kit](#get-a-kit) | "
        "[Supported games](#supported-games) | "
        "[What is here](#what-is-here) | "
        "[Something wrong with a game?](#something-wrong-with-a-game) | "
        "[Make a kit](#make-a-kit) | "
        "[Credits and license](#credits-and-license)\n\n"
        "## What a kit is\n\n"
        "Every game Peanuts Native plays has a kit (`.pnk`): a small signed package holding everything\n"
        "the app needs to build and tune that game on your phone - settings, shader tables, patches,\n"
        "and Engine Factory policy hints. A kit never holds the game itself: you always play your own\n"
        "dump of a game you own.\n\n"
        "Kits improve independently of app releases. When a game profile is updated, every device with\n"
        "that game can pull the newer signed kit without waiting for a new APK. The app keeps the\n"
        "previous kit so you can roll back at any time.\n\n"
        "## Engine Factory alignment\n\n"
        "Every kit in this repository is audited against the composable Engine Factory in\n"
        f"[peanuts-native-rust]({RUST_REPO}) (`peanuts engine audit-kits` reports 0 errors, 0 planned\n"
        "slots referenced, and 0 unmapped `game.tsv` keys across the catalog):\n\n"
        f"- **Architectures:** `aarch64` ({count})\n"
        f"- **Graphics APIs:** {gfx_summary}\n"
        f"- **Engine families:** {fam_summary}\n\n"
        "## Get a kit\n\n"
        "- **In the app:** open the game's page, then Build -> More ways -> **Download the latest kit**.\n"
        "  Settings -> App -> Updates -> **Game kits** checks for newer kits for all installed games at once.\n"
        "- **By hand:** download the `.pnk` file from the game's folder under [kits](kits), then pick it\n"
        "  in the app with **Use a kit file**.\n\n"
        "The app accepts a kit only when its Ed25519 signature matches `signing-key.pub` and its version\n"
        "is newer than the currently installed kit.\n\n"
        "## Supported games\n\n"
        "<!-- games:start -->\n"
        + games_table
        + "<!-- games:end -->\n\n"
        "## What is here\n\n"
        "| Path | Purpose |\n"
        "|---|---|\n"
        "| `kits/<title ID>/<title ID>-<version>-<sha12>.pnk` | Signed game build kit, one per folder |\n"
        "| `kits/<title ID>/notes.tsv` | Version changelog and contributor attribution |\n"
        "| `index.toml`, `index.sig` | Signed catalog index read by the app |\n"
        "| `signing-key.pub` | Official Ed25519 public key used to verify every kit and index |\n"
        "| `scripts/publish.sh` | Exports, signs, indexes, and verifies a kit from a profile folder |\n"
        "| `scripts/verify.sh` | Verifies every signed `.pnk` kit and `index.sig` |\n"
        "| `scripts/gen-readme.py` | Regenerates `README.md` from `index.toml` and signed kits |\n\n"
        "## Something wrong with a game?\n\n"
        f"Open an issue on [peanuts-game-kits]({REPO}/issues) for per-game build or profile problems,\n"
        f"or on [peanuts-native-rust]({RUST_REPO}/issues) / [peanuts-native]({UPSTREAM_REPO}/issues)\n"
        "for app, driver, or runtime bugs. Include your kit version and logs; never attach game files,\n"
        "keys, or firmware.\n\n"
        "## Make a kit\n\n"
        "To package, sign, and verify a kit from an upstream profile folder (`dm/games/<title ID>`):\n\n"
        "```sh\n"
        "PEANUTS=/path/to/peanuts PEANUTS_KITS_SEED=/path/to/seed.hex NO_PUSH=1 \\\n"
        "  sh scripts/publish.sh /path/to/dm/games/<title ID> /path/to/notes.tsv\n"
        "peanuts engine audit-kits .\n"
        "python3 scripts/gen-readme.py\n"
        "sh scripts/verify.sh /path/to/peanuts\n"
        "```\n\n"
        "## Credits and license\n\n"
        "Game profiles and kits are built by the [Peanuts Native](https://github.com/igawa6/peanuts-native)\n"
        "community. Each kit's `notes.tsv` and the Brought by column above credit its contributors.\n"
        "README layout adapted from [davdxpx/peanuts-kits](https://github.com/davdxpx/peanuts-kits).\n\n"
        "Licensed under GPL-3.0-only ([LICENSE](LICENSE)). Peanuts Native Game Kits is not affiliated\n"
        "with Nintendo.\n"
    )


def main() -> int:
    kits = load_kits()
    content = render_readme(kits)
    target = ROOT / "README.md"
    if "--check" in sys.argv:
        cur = target.read_text(encoding="utf-8") if target.is_file() else ""
        if cur != content:
            print("README.md is out of date; run python3 scripts/gen-readme.py", file=sys.stderr)
            return 1
        print(f"OK: README.md matches all {len(kits)} kits")
        return 0
    target.write_bytes(content.encode("utf-8"))
    print(f"Wrote {target} ({len(kits)} kits, {len(content):,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
