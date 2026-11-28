"""Builds Longshot's renderer DLL (longshot_vk.dll) with the OoT Mods tab, in a private copy of the builder's tools.

    python -I build_tab.py --tools <private tools copy> --work <private work folder> [--seed-work <work to copy>]
                           [--ngx-sdk <folder>] [--fsr] [--stock-dll <bin\\longshot_vk.dll>] [--parity]
                           [--reference-tools <folder>] [--out <folder>] [--jobs N] [--vk-pgo auto|off|<file>]
                           [--sources <folder>]
    python -I build_tab.py ... --copy-tools-from <the launcher's toolchains\\<tag>\\LongshotBuilder\\tools>

retab.py runs it; it can also run alone. What it does:
 1. --tools must be a copy of its own (never the launcher's folders: refused). --copy-tools-from makes that copy first
    when --tools does not exist yet (only read from there). Every copy goes to <folder>.partial first and is renamed
    when complete, so a copy that stopped half way is made again, never used. --reference-tools (or
    --copy-tools-from) must hold gpu/vk/vk_api.h, else it stops before building.
 2. Keeps the unpatched gpu/vk/vk_menu.cpp as vk_menu.cpp.ootmods-orig (first run), and stops when the copy's
    nx2/version.py hashes other files than this script knows (fp_ext) or patch_menu.py --dry-run refuses the menu:
    both before anything is built. The layout (rc = rc.7's menu, v3 = v3.1.1's module menu) decides the tab's files.
 3. --work: a work folder of its own (OOT_WORK); made from --seed-work (a copy of the launcher's work folder: its object
    cache saves most of the compile) when it does not exist. The launcher (rc.11 on) keeps the objects of its update in
    <work>/obj-store (LONGSHOT_OBJ_STORE, nx2/object_store.py), not all in objcache: when the copy has that folder, the
    build uses it as its store (LONGSHOT_OBJ_STORE=<work>/obj-store; any store from the environment is dropped). Without
    it the renderer is compiled again in this tools folder, the source-file strings hold this folder's path and --parity
    fails (v3.0.0-rc.7: 314,925 bytes).
 4. --parity (needs --stock-dll): first builds the UNPATCHED source the same way (none of the tab's files in the
    copy: v3 builds every gpu/vk/menu/*.cpp) and compares its sha256 with the stock DLL. Equal (apart from the link
    time stamps: the linker writes the time of the link into three fields) means this build's environment is the
    launcher's (same compiler, flags, SDKs, profile): the tab's DLL then differs from the stock one only by the patch.
    The reference DLL is kept in --out as reference_longshot_vk.dll. A second build in the same work folder is not the
    first one byte for byte (the depfiles' keys): give each run a freshly seeded work folder (retab.py does).
 5. Patches vk_menu.cpp with patch_menu.py (the tab's files beside it: patch_menu.added_files) and runs the builder's
    own DLL-only build, as the launcher's update does but for the renderer alone: RX_VK_ONLY=1 RX_RELEASE=1
    A64_HOT_CHUNK=1 python -I nx2/build.py --standalone --jobs N, with the copy's llvm-mingw (LONGSHOT_MINGW) and CPM
    cache (RX_CPM), NVIDIA's NGX SDK (LONGSHOT_NGX_SDK, DLSS) when given, AMD FSR 4 only with --fsr (LONGSHOT_FSR=1),
    the renderer's play profile (RX_VK_PGO, --vk-pgo: auto unpacks the tools' assets\\profiles\\longshot_vk.profdata.xz
    to <work>\\longshot_vk.shipped.profdata and builds with it, as the launcher's v3.1.1 build does; tools without one,
    rc.7, build without). The other variables nx2/build.py reads are taken out of
    the environment.
 6. Writes longshot_vk.dll and build_stamp.json to --out (temp file + os.replace; never into a file with more than one
    hard link): the tag, MKWVK_API_VERSION, the layout, the stock DLL's and the new DLL's sha256, the parity result,
    the environment and profile, the tab's sources as hashed at the start (changed during the build: it fails), each
    tab file's sha256, and the checks against the stock DLL: the same imports and exports, vk_api.h the reference tools' one,
    the stock DLL's source fingerprint the unpatched copy's (it was built from this source), the tab's strings in the
    new DLL only.
Exit status 0 only when the build and every check passed."""
import argparse
import ast
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import install_tab  # noqa: E402
import patch_menu  # noqa: E402

LOCAL = os.environ.get("LOCALAPPDATA", "?")
FORBIDDEN = [os.path.join(LOCAL, "LongshotLauncher"), os.path.join(LOCAL, "Programs", "LongshotLauncher")]
TAB_STRINGS = [b"OOTMODS1", b"ootmods_base", b"ootmods_sprint_speed", b" + OoT Mods"]
# (every variable nx2/build.py, kit.py, version.py, host_cpu.py, third_party_objects.py, build_jobs.py and make_game.py
# read that changes what is built or where from: only the ones set below stay. LONGSHOT_VERSION would change the version
# text, RX_STEAMDECK the CPU flags. The rc.7 names are kept: taking out one a version no longer reads changes nothing)
BUILD_VARS = ("LONGSHOT_FFMPEG", "LONGSHOT_FSR", "LONGSHOT_MEM_GATE", "LONGSHOT_NGX_SDK", "LONGSHOT_SDL2",
              "LONGSHOT_SPIRV_HEADERS", "LONGSHOT_SYSROOT", "LONGSHOT_TIMES", "LONGSHOT_VK_PREBUILT",
              "LONGSHOT_VMA_HEADERS", "LONGSHOT_VULKAN_HEADERS", "LONGSHOT_VERSION", "LONGSHOT_FFX_SDK", "LONGSHOT_MSVC",
              "LONGSHOT_MINGW", "LONGSHOT_MEM_LIMIT_GB", "LONGSHOT_MEM_RESERVE_GB", "RX_STEAMDECK", "WGPU_NATIVE",
              "RX_HOT_OPT", "RX_MARCH", "RX_MTUNE", "RX_NO_ORDER", "RX_PGO", "RX_SOFT_WRITE_WATCH", "A64_HOT_FUNCS",
              "OOT_DUMP", "OOT_EXEFS", "OOT_ROMFS",
              # (v3.1.1: build.py's renderer profile, Tracy, the giant-file split and chunk options, the light passes;
              # third_party_objects.py's prebuilt set; make_game.py's ExeFS patches and job counts; a64-kit's
              # toolchain.py target and jobs)
              "RX_VK_PGO", "RX_VK_PGO_FILE", "RX_GAME_ONLY", "RX_MARK_BITMAP", "RX_A64_RT_O2", "RX_TARGET", "RX_JOBS",
              "LONGSHOT_TRACY",
              "LONGSHOT_TRACY_FIBERS", "LONGSHOT_TRACY_FUNCS", "LONGSHOT_SPLIT_GIANTS", "LONGSHOT_SPLIT_DIRECT",
              "LONGSHOT_CHUNK_OPT", "LONGSHOT_CHUNK_LEVEL", "LONGSHOT_CHUNK_PART_MB", "LONGSHOT_LIGHT_PASSES",
              "LONGSHOT_LIGHT_PASSES_KB", "LONGSHOT_THIRD_PARTY_OBJECTS", "LONGSHOT_XESS_SDK", "LONGSHOT_JOBS",
              "OOT_EXEFS_PATCHES", "OOT_EXEFS_PATCHES_SHA1")
# (the builder's shared stores of objects and lifted code, and their clean-up limits (object_store.py prune,
# lift_store.py): only the work copy's own object store is used, docstring 3, with the builder's own limits)
STORE_VARS = ("LONGSHOT_OBJ_STORE", "LONGSHOT_LIFT_STORE", "LONGSHOT_OBJ_STORE_GB", "LONGSHOT_OBJ_STORE_DAYS",
              "LONGSHOT_LIFT_STORE_KEEP")
# (what changes clang's driver line (`-###`), which the third-party objects' stamp holds (nx2/third_party_objects.py _driver):
# NO_COLOR, set and not empty, adds -fno-color-diagnostics. The launcher builds without it. With it the third-party objects
# get other keys, are compiled here instead of taken from the launcher's store, and the four that hold their source's path
# (__FILE__) make the DLL differ: parity fails. Found on v3.2.0, 2026-11-27: the Claude app's PowerShell sets NO_COLOR)
DRIVER_VARS = ("NO_COLOR",)
# (nx2/version.py: the source fingerprint in LONGSHOT_VERSION, "v3.0.0-rc.2 (source 1a2b3c4d)". v3.1.1 added .inl and
# .def (gpu/vk/switches.def); rc.7 hashes without them. fp_ext() takes the tools' own and stops on any other set)
FP_SOURCES = ("host", "gpu", "nx2")
FP_EXT = (".c", ".cc", ".cpp", ".h", ".hpp", ".inc", ".inl", ".def", ".py", ".glsl", ".comp", ".vert", ".frag", ".spv")
FP_EXT_RC = (".c", ".cc", ".cpp", ".h", ".hpp", ".inc", ".py", ".glsl", ".comp", ".vert", ".frag", ".spv")
VK_PROFILE_SHIPPED = "longshot_vk.shipped.profdata"   # (make_game.py vk_profile_for: the launcher's RX_VK_PGO, in <work>)
VK_PROFILE_XZ = os.path.join("assets", "profiles", "longshot_vk.profdata.xz")   # (the tools' own, which it unpacks there)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def inside(path, folder):
    p, f = os.path.normcase(os.path.abspath(path)), os.path.normcase(os.path.abspath(folder))
    return p == f or p.startswith(f.rstrip("\\/") + os.sep)


def refuse_launcher(path, what):
    for bad in FORBIDDEN:
        if inside(path, bad):
            sys.exit("build_tab: %s is in the launcher's folders (%s): use a copy of your own" % (what, bad))


def write_new(path, data=None, src=None):
    """path's new content (bytes, or a copy of src), whole or not at all: a temp file beside it, then os.replace.
    Refused for a file with more than one hard link (it would change the other names' file too)."""
    if os.path.exists(path) and os.stat(path).st_nlink > 1:
        sys.exit("build_tab: refusing to write %s: it has %d hard links" % (path, os.stat(path).st_nlink))
    tmp = path + ".ootmods-new"
    if src is not None:
        shutil.copyfile(src, tmp)
    else:
        with open(tmp, "wb") as f:
            f.write(data)
    os.replace(tmp, path)


def copy_tree(src, dst):
    """dst made as a copy of src, whole or not at all: copied to dst.partial (an older one left by a copy that stopped is
    removed first), then renamed to dst. A folder at dst is therefore always a finished copy."""
    part = dst.rstrip("\\/") + ".partial"
    if os.path.isdir(part):
        print("build_tab: removing %s (a copy that did not finish)" % part, flush=True)
        shutil.rmtree(part)
    shutil.copytree(src, part, symlinks=False)
    os.replace(part, dst)


def auto_profile(tools, work):
    """--vk-pgo auto: (the profile or None, what was found), as make_game.py vk_profile_for picks it for these tools: their
    own assets/profiles/longshot_vk.profdata.xz, unpacked to <work>/longshot_vk.shipped.profdata (written only when the copy
    there differs: the launcher's one work folder holds the last build's, which may have been another tag's); tools without
    one (rc.7) built the renderer without a profile. (make_game also skips a profile its compiler cannot read: then the
    launcher built without one, and --vk-pgo off is the match.)"""
    xz = os.path.join(tools, VK_PROFILE_XZ)
    prof = os.path.join(work, VK_PROFILE_SHIPPED)
    if not os.path.isfile(xz):
        return None, "none: the tools ship no %s" % VK_PROFILE_XZ.replace("\\", "/")
    import lzma
    with lzma.open(xz) as f:
        data = f.read()
    had = os.path.isfile(prof)
    if had:
        with open(prof, "rb") as f:
            if f.read() == data:
                return prof, "the tools' profile; the work copy's was the same"
    write_new(prof, data)
    return prof, "the tools' profile, unpacked into the work folder (%s)" % (
        "its copy there was another one: the launcher's last build was another tag's?" if had else "it had none")


def fp_ext(tools):
    """The file kinds the tools' nx2/version.py hashes (SOURCE_EXT, read with ast, not run), when they are one of the two
    this script knows (FP_EXT, FP_EXT_RC) and its SOURCES are FP_SOURCES; else it stops: a fingerprint over other files
    would not be the stock DLL's, and every check after it would be wrong."""
    path = os.path.join(tools, "nx2", "version.py")
    found = {}
    try:
        with open(path, encoding="utf-8") as f:
            tree = ast.parse(f.read(), path)
        for node in tree.body:
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                if node.targets[0].id in ("SOURCES", "SOURCE_EXT"):
                    found[node.targets[0].id] = tuple(ast.literal_eval(node.value))
    except (OSError, SyntaxError, ValueError) as e:
        sys.exit("build_tab: cannot read SOURCE_EXT from %s: %s" % (path, e))
    ext, tops = found.get("SOURCE_EXT"), found.get("SOURCES")
    if tops != FP_SOURCES or ext not in (FP_EXT, FP_EXT_RC):
        sys.exit("build_tab: %s hashes other files than build_tab.py knows (SOURCES %r, SOURCE_EXT %r; known: %r, %r or "
                 "%r): update FP_SOURCES / FP_EXT here first" % (path, tops, ext, FP_SOURCES, FP_EXT, FP_EXT_RC))
    return ext


def fingerprint(tools, replace=None, leave_out=(), ext=None):
    """nx2/version.py's fingerprint of the tools copy, with replace {relpath: bytes} and without leave_out, over the
    file kinds ext (default: the tools' own, fp_ext)."""
    ext = ext or fp_ext(tools)
    h = hashlib.sha1(usedforsecurity=False)
    replace = {k.replace("\\", "/"): v for k, v in (replace or {}).items()}
    leave_out = {k.replace("\\", "/") for k in leave_out}
    for top in FP_SOURCES:
        for d, dirs, files in os.walk(os.path.join(tools, top)):
            dirs[:] = sorted(x for x in dirs if x != "__pycache__")
            for f in sorted(files):
                if not f.endswith(ext):
                    continue
                p = os.path.join(d, f)
                rel = os.path.relpath(p, tools).replace("\\", "/")
                if rel in leave_out:
                    continue
                if rel in replace:
                    data = replace[rel]
                else:
                    with open(p, "rb") as src:
                        data = src.read()
                h.update(rel.encode() + b"\0" + data.replace(b"\r\n", b"\n") + b"\0")
    return h.hexdigest()[:8]


def dll_version(path):
    """The LONGSHOT_VERSION a DLL carries: ("v3.0.0-rc.2", "1a2b3c4d") or (None, None)."""
    with open(path, "rb") as f:
        m = re.search(rb"(v\d+\.\d+\.\d+[A-Za-z0-9._+-]*) \(source ([0-9a-f]{8})\)", f.read())
    return (m.group(1).decode(), m.group(2).decode()) if m else (None, None)


def pe_info(path):
    """(imported DLL names, exported names) of a PE file."""
    with open(path, "rb") as f:
        d = f.read()
    pe = struct.unpack_from("<I", d, 0x3C)[0]
    nsec = struct.unpack_from("<H", d, pe + 6)[0]
    opt_size = struct.unpack_from("<H", d, pe + 20)[0]
    opt = pe + 24
    magic = struct.unpack_from("<H", d, opt)[0]
    dirs = opt + (112 if magic == 0x20B else 96)
    secs = [struct.unpack_from("<8sIIII", d, opt + opt_size + 40 * i) for i in range(nsec)]

    def off(rva):
        for _, vsize, va, rsize, raw in secs:
            if va <= rva < va + max(vsize, rsize):
                return rva - va + raw
        raise ValueError("rva %x" % rva)

    def cstr(rva):
        o = off(rva)
        return d[o:d.index(b"\0", o)].decode("ascii", "replace")

    exp_rva, _ = struct.unpack_from("<II", d, dirs)
    imp_rva, _ = struct.unpack_from("<II", d, dirs + 8)
    exports, imports = set(), set()
    if exp_rva:
        e = off(exp_rva)
        n_names, names_rva = struct.unpack_from("<I", d, e + 24)[0], struct.unpack_from("<I", d, e + 32)[0]
        for i in range(n_names):
            exports.add(cstr(struct.unpack_from("<I", d, off(names_rva) + 4 * i)[0]))
    if imp_rva:
        o = off(imp_rva)
        while True:
            name_rva = struct.unpack_from("<I", d, o + 12)[0]
            if not name_rva:
                break
            imports.add(cstr(name_rva).lower())
            o += 20
    dl_rva, _ = struct.unpack_from("<II", d, dirs + 8 * 13)   # (delay-loaded DLLs: directory 13)
    if dl_rva:
        o = off(dl_rva)
        while True:
            name_rva = struct.unpack_from("<I", d, o + 4)[0]
            if not name_rva:
                break
            imports.add(cstr(name_rva).lower() + " (delay)")
            o += 32
    return sorted(imports), sorted(exports)


def link_times(d):
    """Offsets of a PE file's link time stamps (the COFF header's, the export and debug directories'): the linker
    writes the time of the link there, so two links of the same objects differ in these bytes only."""
    pe = struct.unpack_from("<I", d, 0x3C)[0]
    nsec, opt_size = struct.unpack_from("<H", d, pe + 6)[0], struct.unpack_from("<H", d, pe + 20)[0]
    opt = pe + 24
    dirs = opt + (112 if struct.unpack_from("<H", d, opt)[0] == 0x20B else 96)
    secs = [struct.unpack_from("<8sIIII", d, opt + opt_size + 40 * i) for i in range(nsec)]

    def off(rva):
        for _, vsize, va, rsize, raw in secs:
            if va <= rva < va + max(vsize, rsize):
                return rva - va + raw
        return None

    at = [pe + 8]
    exp_rva = struct.unpack_from("<I", d, dirs)[0]
    if exp_rva and off(exp_rva) is not None:
        at.append(off(exp_rva) + 4)
    dbg_rva, dbg_size = struct.unpack_from("<II", d, dirs + 8 * 6)
    if dbg_rva and off(dbg_rva) is not None:
        at += [off(dbg_rva) + 28 * i + 4 for i in range(dbg_size // 28)]
    return at


def same_but_link_time(a_path, b_path):
    """(byte for byte, the same apart from the link time stamps, bytes that differ)."""
    with open(a_path, "rb") as f:
        a = bytearray(f.read())
    with open(b_path, "rb") as f:
        b = bytearray(f.read())
    if a == b:
        return True, True, 0
    diff = sum(1 for x, y in zip(a, b) if x != y) + abs(len(a) - len(b))
    if len(a) != len(b):
        return False, False, diff
    for buf in (a, b):
        for o in link_times(buf):
            buf[o:o + 4] = b"\0\0\0\0"
    return False, a == b, diff


def api_version(api_h):
    with open(api_h, encoding="utf-8") as f:
        return int(re.search(r"#define\s+MKWVK_API_VERSION\s+(\d+)", f.read()).group(1))


def compare(stock, new, tag, unpatched_fp, api_same):
    """The checks against the stock DLL: (ok, report). Each one a reason the new DLL is the stock one plus the tab."""
    si, se = pe_info(stock)
    ni, ne = pe_info(new)
    with open(stock, "rb") as f:
        sd = f.read()
    with open(new, "rb") as f:
        nd = f.read()
    stock_tag, stock_fp = dll_version(stock)
    new_tag, new_fp = dll_version(new)
    rep = {
        "imports_same": si == ni,   # (DLSS: nvngx; the same system and Vulkan DLLs)
        "imports_only_stock": sorted(set(si) - set(ni)), "imports_only_new": sorted(set(ni) - set(si)),
        "exports_same": se == ne,   # (the exe finds the renderer by these)
        "exports": ne,
        "vk_api_h_same_as_reference": api_same,   # (MKWVK_API_VERSION and the table the exe calls through)
        "stock_version": [stock_tag, stock_fp], "new_version": [new_tag, new_fp],
        "stock_tag_is_tools_tag": stock_tag == tag and new_tag == tag,
        "stock_built_from_this_source": stock_fp == unpatched_fp,   # (the copy's unpatched sources: the stock's fingerprint)
        "tab_strings_stock": [s.decode() for s in TAB_STRINGS if s in sd],
        "tab_strings_new": [s.decode() for s in TAB_STRINGS if s in nd],
        "size": [len(sd), len(nd)],
    }
    ok = all(rep[k] for k in ("imports_same", "exports_same", "vk_api_h_same_as_reference", "stock_tag_is_tools_tag",
                              "stock_built_from_this_source"))
    ok &= not rep["tab_strings_stock"] and len(rep["tab_strings_new"]) == len(TAB_STRINGS)
    return ok, rep


def run_build(tools, env, jobs, log_path, what):
    """nx2/build.py's DLL-only build: (the built DLL, seconds), or exits."""
    py = os.path.join(tools, "python", "python.exe")
    if not os.path.exists(py):
        py = sys.executable
    cmd = [py, "-I", os.path.join("nx2", "build.py"), "--standalone", "--jobs", str(jobs)]
    print("build_tab: %s: in %s: %s" % (what, tools, " ".join(cmd)), flush=True)
    t0 = time.time()
    with open(log_path, "w", encoding="utf-8", errors="replace") as log:
        p = subprocess.Popen(cmd, cwd=tools, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                             encoding="utf-8", errors="replace")
        for line in p.stdout:
            log.write(line)
            if not line.startswith("@@"):
                sys.stdout.write(line)
        rc = p.wait()
    secs = time.time() - t0
    built = os.path.join(env["OOT_WORK"], "sa", "build", "longshot_vk.dll")
    print("build_tab: %s: build.py exit %d after %.0f s" % (what, rc, secs), flush=True)
    if rc != 0 or not os.path.exists(built) or os.path.getmtime(built) < t0 - 1:
        sys.exit("build_tab: the %s build failed (log: %s)" % (what, log_path))
    return built, secs, " ".join(cmd)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--tools", required=True, help="a private copy of LongshotBuilder\\tools")
    ap.add_argument("--copy-tools-from", help="make --tools from this folder first (only read)")
    ap.add_argument("--work", required=True, help="a private work folder (OOT_WORK)")
    ap.add_argument("--seed-work", help="copy this work folder to --work when --work does not exist (only read)")
    ap.add_argument("--ngx-sdk", help="NVIDIA's NGX SDK folder (DLSS), a copy of the launcher's ngx-sdk")
    ap.add_argument("--fsr", action="store_true", help="build with AMD FSR 4 (LONGSHOT_FSR=1)")
    ap.add_argument("--stock-dll", help="the stock longshot_vk.dll to check the new one against (only read)")
    ap.add_argument("--parity", action="store_true", help="first build the unpatched source and compare with --stock-dll")
    ap.add_argument("--reference-tools", help="the tools folder the stock DLL was built from (only read): its "
                    "gpu/vk/vk_api.h must be the copy's")
    ap.add_argument("--out", help="where the new DLL and build_stamp.json go (default <work>\\ootmods-tab-out)")
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 4)
    ap.add_argument("--vk-pgo", default="auto", metavar="{auto,off,PATH}",
                    help="the renderer's play profile (RX_VK_PGO) for both builds: auto = the tools' %s unpacked to "
                    "<work>\\%s, as the launcher does (none when the tools ship none: rc.7), off = none, or a "
                    ".profdata file" % (VK_PROFILE_XZ, VK_PROFILE_SHIPPED))
    ap.add_argument("--sources", default=HERE, help="where the tab's files are read from (default: this folder)")
    a = ap.parse_args(argv)

    tools, work = os.path.abspath(a.tools), os.path.abspath(a.work)
    out = os.path.abspath(a.out or os.path.join(work, "ootmods-tab-out"))
    for path, what in ((tools, "--tools"), (work, "--work"), (out, "--out")):
        refuse_launcher(path, what)
    if a.parity and not a.stock_dll:
        sys.exit("build_tab: --parity needs --stock-dll")
    ref_tools = a.reference_tools or a.copy_tools_from
    if a.stock_dll and ref_tools and not os.path.isfile(os.path.join(ref_tools, "gpu", "vk", "vk_api.h")):
        sys.exit("build_tab: no gpu/vk/vk_api.h in the reference tools %s: nothing to check the renderer's interface "
                 "against (the launcher's toolchain for this version is gone?)" % ref_tools)
    if not os.path.isdir(tools):
        if not a.copy_tools_from:
            sys.exit("build_tab: %s does not exist (--copy-tools-from makes it)" % tools)
        print("build_tab: copying %s to %s" % (a.copy_tools_from, tools), flush=True)
        copy_tree(a.copy_tools_from, tools)
    vk = os.path.join(tools, "gpu", "vk")
    menu, orig = (os.path.join(vk, n) for n in ("vk_menu.cpp", "vk_menu.cpp.ootmods-orig"))
    if not os.path.exists(orig):
        with open(menu, encoding="utf-8", newline="") as f:
            if patch_menu.MARK in f.read():
                sys.exit("build_tab: %s is patched already and its unpatched copy is gone" % menu)
        write_new(orig, src=menu)   # (whole or not at all: a cut copy would be trusted and later put back over the menu)
    with open(orig, "rb") as f:
        orig_bytes = f.read()
    ext = fp_ext(tools)   # (before anything is built: stops when version.py hashes other files)
    # (the patch is tried first, writing nothing: a layout it does not know stops here, not after a parity build)
    sources = os.path.abspath(a.sources)
    # (the tab's sources as this build reads them, hashed before it starts: the stamp names these, and a change during the
    # build (gen_rows.py, an edit) fails the build instead of passing an older DLL off as the new sources' one)
    tab_src = install_tab.tab_source(sources)
    if patch_menu.main(["--src", orig, "--dry-run", "--sources", sources]) != 0:
        sys.exit("build_tab: patch_menu does not fit %s (nothing built)" % orig)
    kind = patch_menu.variant(orig_bytes.decode("utf-8"))
    added = sorted(patch_menu.added_files(kind, sources))   # (relative to gpu/vk, '/': ootmods_tab.h, menu/ootmods.cpp...)
    added_rel = ["gpu/vk/" + r for r in added]
    if not os.path.isdir(work):
        if a.seed_work:
            print("build_tab: copying %s to %s" % (a.seed_work, work), flush=True)
            copy_tree(a.seed_work, work)
        else:
            os.makedirs(work)
    # (the renderer's profile: the launcher's v3.1.1 builds take the shipped one, make_game.py vk_profile_for; a build
    # without it compiles the renderer's own files differently and parity fails. The same one for both builds)
    if a.vk_pgo == "off":
        vk_pgo = None
    elif a.vk_pgo == "auto":
        vk_pgo, pgo_found = auto_profile(tools, work)
    else:
        vk_pgo = os.path.abspath(a.vk_pgo)
        refuse_launcher(vk_pgo, "--vk-pgo")
        if not os.path.isfile(vk_pgo):
            sys.exit("build_tab: --vk-pgo %s is not a file" % vk_pgo)
    if a.vk_pgo != "auto":
        pgo_found = "given" if vk_pgo else "off"
    vk_pgo_info = {"setting": a.vk_pgo, "path": vk_pgo, "sha256": sha256(vk_pgo) if vk_pgo else None, "found": pgo_found}
    print("build_tab: renderer profile (--vk-pgo %s): %s (%s)" % (a.vk_pgo, vk_pgo or "none", pgo_found), flush=True)

    tag = open(os.path.join(tools, "version.txt"), encoding="utf-8").read().strip()
    api_h = os.path.join(vk, "vk_api.h")
    api = api_version(api_h)
    env = dict(os.environ)
    for k in BUILD_VARS + STORE_VARS + DRIVER_VARS:
        env.pop(k, None)
    env.update(OOT_WORK=work, RX_VK_ONLY="1", RX_RELEASE="1", A64_HOT_CHUNK="1",
               LONGSHOT_MINGW=os.path.join(tools, "llvm-mingw"), RX_CPM=os.path.join(tools, "cpm"),
               PYTHONDONTWRITEBYTECODE="1")
    store = os.path.join(work, "obj-store")
    if os.path.isdir(store):   # (the launcher's store, copied with its work folder: the objects of its update, docstring 3)
        env["LONGSHOT_OBJ_STORE"] = store
    if a.ngx_sdk:
        refuse_launcher(a.ngx_sdk, "--ngx-sdk")
        env["LONGSHOT_NGX_SDK"] = os.path.abspath(a.ngx_sdk)
    if a.fsr:
        env["LONGSHOT_FSR"] = "1"
    if vk_pgo:
        env["RX_VK_PGO"] = vk_pgo
    shown = {k: env[k] for k in ("OOT_WORK", "RX_VK_ONLY", "RX_RELEASE", "A64_HOT_CHUNK", "LONGSHOT_MINGW", "RX_CPM",
                                 "LONGSHOT_NGX_SDK", "LONGSHOT_FSR", "LONGSHOT_OBJ_STORE", "RX_VK_PGO") if k in env}
    print("build_tab: env %s" % json.dumps(shown), flush=True)
    os.makedirs(out, exist_ok=True)
    unpatched_fp = fingerprint(tools, {"gpu/vk/vk_menu.cpp": orig_bytes}, added_rel, ext)

    parity = None
    stock_sha = sha256(a.stock_dll) if a.stock_dll else None
    if a.parity:   # (the unpatched source as the launcher built it: vk_menu.cpp unpatched, none of the tab's files)
        write_new(menu, orig_bytes)
        for rel in added:   # (v3: build.py compiles every menu/*.cpp, so menu/ootmods.cpp must go too)
            if os.path.exists(os.path.join(vk, rel)):
                os.remove(os.path.join(vk, rel))
        built, secs, _ = run_build(tools, env, a.jobs, os.path.join(out, "build_reference.log"), "reference (unpatched)")
        ref_sha = sha256(built)
        ref_dll = os.path.join(out, "reference_longshot_vk.dll")   # (kept: the parity build, to compare)
        write_new(ref_dll, src=built)
        exact, same, diff = same_but_link_time(ref_dll, a.stock_dll)
        parity = {"reference_sha256": ref_sha, "stock_sha256": stock_sha, "byte_for_byte": exact,
                  "same": same, "bytes_differing": diff, "seconds": round(secs, 1),
                  "version": list(dll_version(built)),
                  "rule": "same = equal once the link time stamps (COFF header, export and debug directories) are "
                          "zeroed in both"}
        print("build_tab: parity: the unpatched build is %s the stock DLL (%d bytes differ; %s / %s)" % (
            "byte for byte" if exact else "the same apart from the link time stamps as" if same else "NOT", diff,
            ref_sha[:16], stock_sha[:16]), flush=True)

    if patch_menu.main(["--src", orig, "--out", menu, "--sources", sources]) != 0:
        sys.exit("build_tab: patch_menu failed")
    built, secs, cmd = run_build(tools, env, a.jobs, os.path.join(out, "build.log"), "tab")
    dll = os.path.join(out, "longshot_vk.dll")
    write_new(dll, src=built)

    new_sha = sha256(dll)
    stamp = {
        "what": "longshot_vk.dll with the OoT Mods tab (OoT-Remake-Mods/longshot_tab)",
        "tag": tag,
        "mkwvk_api_version": api,
        "stock_sha256": stock_sha,
        "tab_source": tab_src,   # (the tab's files + patch_menu.py at the build's start: install_tab.state)
        "layout": kind,   # (patch_menu.variant: rc = rc.7's menu, v3 = v3.1.1's module menu)
        "dll_sha256": new_sha,
        "dll_size": os.path.getsize(dll),
        "built_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "build_seconds": round(secs, 1),
        "command": cmd,
        "env": shown,
        "vk_pgo": vk_pgo_info,   # (the same for the parity build and this one)
        "parity": parity,
        "sources": dict([("vk_menu.cpp (patched)", sha256(menu)), ("vk_menu.cpp (unpatched)", sha256(orig))] +
                        [(rel, sha256(os.path.join(vk, rel))) for rel in added] +
                        [("vk_api.h", sha256(api_h)), ("fingerprint (unpatched)", unpatched_fp),
                         ("fingerprint (patched)", fingerprint(tools, ext=ext))]),
    }
    ok = True
    if a.stock_dll:
        if ref_tools:
            ref_api = os.path.join(ref_tools, "gpu", "vk", "vk_api.h")
            api_same = sha256(api_h) == sha256(ref_api) and api_version(ref_api) == api
            stamp["sources"]["vk_api.h (reference)"] = sha256(ref_api)
        else:
            api_same = None   # (no reference: not checked)
        ok, rep = compare(a.stock_dll, dll, tag, unpatched_fp, api_same is not False)
        rep["vk_api_h_same_as_reference"] = api_same
        stamp["stock_dll"] = {"path": os.path.abspath(a.stock_dll), "sha256": stock_sha}
        stamp["checks"] = rep
        if parity is not None:
            ok &= parity["same"]
    sources_same = install_tab.tab_source(sources) == tab_src
    stamp["tab_source_unchanged"] = sources_same
    if not sources_same:
        print("build_tab: the tab's sources in %s changed while it built: build again" % sources, flush=True)
        ok = False
    if a.stock_dll or not sources_same:
        stamp["checks_ok"] = ok
    write_new(os.path.join(out, "build_stamp.json"), json.dumps(stamp, indent=2).encode("utf-8"))
    print(json.dumps(stamp, indent=2))
    print("build_tab: %s (%s, sha256 %s)" % ("done" if ok else "built, but a check FAILED (above)", dll,
                                              new_sha))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
