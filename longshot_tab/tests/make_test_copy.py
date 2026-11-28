"""A test copy of a Longshot game folder, for trying the OoT Mods tab without touching the player's game.

    python -I make_test_copy.py --src <game folder> --dst <new folder>

Every file is copied for real except those under romfs\\, which are hard-linked (os.link: read-only game data, so the
copy and the game share them; both must be on one volume). bin\\, user\\, image.bin, .longshot_exefs\\, the ini, txt and
log files and the pipeline and program caches are real copies: the game and the tools write them, and a write
through a hard link would change the player's files. The copy is registered nowhere (no builds.json, no OoT Mods
copy list). --dst must not exist yet."""
import argparse
import os
import shutil
import sys
import time


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--src", required=True)
    ap.add_argument("--dst", required=True)
    a = ap.parse_args()
    src, dst = os.path.abspath(a.src), os.path.abspath(a.dst)
    if os.path.exists(dst):
        sys.exit("make_test_copy: %s exists already" % dst)
    if os.path.splitdrive(src)[0].lower() != os.path.splitdrive(dst)[0].lower():
        sys.exit("make_test_copy: romfs is hard-linked: --dst must be on the same drive as --src")
    t0, links, copies, size = time.time(), 0, 0, 0
    for root, dirs, files in os.walk(src):
        rel = os.path.relpath(root, src)
        out = os.path.join(dst, rel) if rel != "." else dst
        os.makedirs(out, exist_ok=True)
        in_romfs = rel.split(os.sep)[0].lower() == "romfs"
        for f in files:
            s, d = os.path.join(root, f), os.path.join(out, f)
            if in_romfs:
                os.link(s, d)
                links += 1
            else:
                shutil.copy2(s, d)
                copies += 1
                size += os.path.getsize(d)
    print("make_test_copy: %s -> %s: %d files copied (%.1f GB), %d romfs files hard-linked, %.0f s"
          % (src, dst, copies, size / 1e9, links, time.time() - t0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
