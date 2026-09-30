#!/usr/bin/env python3
"""Capture a RIPtel window via python-xlib (+ pillow).

ImageMagick is not assumed to be present -- `import -window` is the documented tool in
older notes, but it is not installed on every box, and it cannot capture the OS mouse
cursor anyway (use a cursor sweep via XFixes for that).

Window ids change on every run, so this always looks the window up fresh. Wine reports
WM_CLASS as `steam_proton`, NOT anything RIPtel-ish -- match on the window NAME
("RIPtel (No Connection)").

  wine-shot.py                 list viewable top-levels
  wine-shot.py out.png         capture the largest RIPtel window
  wine-shot.py out.png --name connecting
"""
import sys
from Xlib import display, X


def viewable(win, acc):
    try:
        for c in win.query_tree().children:
            try:
                if c.get_attributes().map_state == X.IsViewable:
                    g = c.get_geometry()
                    if g.width > 40 and g.height > 40:
                        acc.append((c, c.get_wm_name(), c.get_wm_class(), g))
            except Exception:
                pass
            viewable(c, acc)
    except Exception:
        pass
    return acc


def main():
    args = sys.argv[1:]
    name = None
    if "--name" in args:
        i = args.index("--name")
        name = args[i + 1].lower()
        del args[i:i + 2]
    out = next((a for a in args if a.endswith(".png")), None)

    wins = viewable(display.Display().screen().root, [])
    print("--- viewable top-levels ---")
    for w, nm, cls, g in wins:
        print(f"  0x{w.id:x}  {g.width}x{g.height}+{g.x}+{g.y}  name={nm!r} class={cls}")
    if not out:
        return 0

    key = name or "riptel"
    cands = [t for t in wins if key in ((t[1] or "") + str(t[2])).lower()]
    if not cands:
        print(f"no window matching {key!r}", file=sys.stderr)
        return 2

    w, nm, _, g = max(cands, key=lambda t: t[3].width * t[3].height)
    raw = w.get_image(0, 0, g.width, g.height, X.ZPixmap, 0xffffffff)
    try:
        from PIL import Image
    except ImportError:
        print("pillow missing: sudo apt install python3-pil", file=sys.stderr)
        return 1
    # X returns BGRX on a normal 24/32-bit TrueColor visual.
    Image.frombytes("RGB", (g.width, g.height), raw.data, "raw", "BGRX").save(out)
    print(f"wrote {out}  {g.width}x{g.height}  from 0x{w.id:x} {nm!r}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
