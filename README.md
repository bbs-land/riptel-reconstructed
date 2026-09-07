# RIPtel (Reconstructed)

---

# ! WORK IN PROGRESS - DO NOT USE YET !

# ! WORK IN PROGRESS - DO NOT USE YET !

---

Note: this is a work in active progress... not accepting any PRs or issues currently.

Reverse-engineered, modernized build of **RIPtel 3.1 Visual Telnet** (a 1997 RIPscrip
BBS client) — source-free binary patches to run it on Windows 7+ / high-DPI: registration
and eval time-bomb removed, windowed/resizable, DPI-aware, smooth RIP scaling, correct
CP437 terminal text, and fully portable (unzip and run — nothing written outside the folder).

## Why this exists (and what is out of scope)

The point is a **usable baseline reference implementation of RIPscrip 2/3** — something to compare
a green implementation against when reading the spec, and to settle "what does the canonical
client actually do here?" questions about rendering and interaction. The fixed **1280×960 stage**
exists for exactly that: it makes RIP 2/3 screens directly comparable shot-for-shot.

So the patching bar is **usability for testing and reference**, not correctness of the 1997
application. Registration/time-bomb removal, modern windowing/DPI, smooth scaling, portable
settings and the removal of blocking or annoying startup screens are all in scope because they get
in the way of using it as a reference. Fixing every original defect is **not** a goal — a bug that
does not obstruct testing or documentation work is fine to leave alone and simply record in
`research/`.

Corollary: behaviour that only misbehaves under **Wine** and is fine on native Windows is
**deferred by default**, not patched — see the modal z-order case in
`research/modal-windows.md`.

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
| `_transform/scripts/` | Canonical patchers `patch_riptel.py` / `patch_ripscrip.py` (need `keystone-engine`) plus `make_maf.py`, which regenerates the terminal-font container. Source of truth for every change. |
| `research/`           | Durable RE record: `reverse-engineering.md` (patches, addresses, build+test), `install-findings.md`, `fonts.md` (which font file draws which half of the display — read before touching anything font-related), `cp437-terminal-font.md`, `modal-windows.md`. |
| `PATCH.md`            | End-user changelog (plain language).                                                                                   |
| `TODO.md` / `DONE.md` | Open / completed tasks.                                                                                                |
| `_transform/_inner/`   | Overlay shipped inside `<INSTALLDIR>` only — `readme.txt`, `INSTALL.txt`, the portable `RIPtel.ini` / `RIPSCRIP.INI`, and the paced `ICONS/WIPE*.FN`. Applied last, so it wins. |
| `_transform/_both/`    | Overlay shipped both in the zip and inside `<INSTALLDIR>` (`license.txt`, `license.original.txt`).                     |
| `temp/`               | Build output — `temp/staged/` is the one payload, already portable. **Git-ignored.**                                   |

## Build

The patchers read `_original/files/` and emit patched binaries; run under Wine on Linux.
Full commands, the Wine prefix setup, and the patch/address reference are in
[`research/reverse-engineering.md`](research/reverse-engineering.md).
