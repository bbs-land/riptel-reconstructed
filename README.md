# riptel-reconstructed

---

# ! WORK IN PROGRESS - DO NOT USE YET !

# ! WORK IN PROGRESS - DO NOT USE YET !

---

Note: this is a work in active progress... not accepting any PRs or issues currently.

Reverse-engineered, modernized build of **RIPtel 3.1 Visual Telnet** (a 1997 RIPscrip
BBS client) — source-free binary patches to run it on Windows 7+ / high-DPI: registration
and eval time-bomb removed, windowed/resizable, DPI-aware, smooth RIP scaling.

## Clone (Git LFS required)

Binary assets (`.exe`, `.dll`, `.bmp`, `.ttf`, help files, …) are stored in **Git LFS**.
Install the LFS extension **once per machine**, then clone:

```sh
git lfs install
git clone git@github.com:bbs-land/riptel-reconstructed.git
```

Already cloned before installing LFS? The binaries will be tiny pointer files — fix with:

```sh
git lfs install
git lfs pull
```

## Layout

| Path                  | What                                                                                                                   |
| --------------------- | ---------------------------------------------------------------------------------------------------------------------- |
| `_original/`          | **DO NOT TOUCH** — pristine inputs: `files/` (payload the patchers read) + `installer/` (original Wise installer).     |
| `_transform/scripts/` | Canonical patchers `patch_riptel.py` / `patch_ripscrip.py` (need `keystone-engine`). Source of truth for every change. |
| `research/`           | Durable RE record: `reverse-engineering.md` (patches, addresses, build+test) and `install-findings.md`.                |
| `PATCH.md`            | End-user changelog (plain language).                                                                                   |
| `TODO.md` / `DONE.md` | Open / completed tasks.                                                                                                |
| `_transform/inner/`   | Overlay shipped inside `<INSTALLDIR>` only — `readme.txt` and the paced `ICONS/WIPE*.FN`. Applied last, so it wins.     |
| `_transform/both/`    | Overlay shipped both in the zip and inside `<INSTALLDIR>` (`license.txt`, `license.old.txt`).                          |
| `temp/`               | Build output (e.g. `temp/staged/`). **Git-ignored.**                                                                   |

## Build

The patchers read `_original/files/` and emit patched binaries; run under Wine on Linux.
Full commands, the Wine prefix setup, and the patch/address reference are in
[`research/reverse-engineering.md`](research/reverse-engineering.md).
