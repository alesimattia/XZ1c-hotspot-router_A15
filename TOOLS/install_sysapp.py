#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Pre-installa un APK come app di sistema in system.img (via debugfs).
Crea /system/app/<NOME>/<NOME>.apk con mode/uid/gid e label SELinux corretti
(u:object_r:system_file:s0), usando il workaround write+link (debugfs 1.44.5
non linka i file scritti nelle directory con extent).

Uso: python install_sysapp.py <IMG> <APK_LOCALE_WIN> <NOME_APP>
es.:  python install_sysapp.py C:/xz/rom_extracted/system.img C:/xz/KernelSU-Next-v3.3.0.apk KernelSUNext
@since 16/07/26 Mattia Alesi
"""
import subprocess, os, sys, re

E2 = r"C:\xz\e2fsprogs"
DEBUGFS = os.path.join(E2, "debugfs.exe")
WORK = r"C:\xz\work"; os.makedirs(WORK, exist_ok=True)
ENV = dict(os.environ); ENV["PATH"] = E2 + ";" + ENV.get("PATH", "")
CTX = b"u:object_r:system_file:s0\x00"

IMG = sys.argv[1]
APK = sys.argv[2]            # path Windows dell'apk locale
NAME = sys.argv[3]           # nome cartella/app
DIR = f"/system/app/{NAME}"
DEST = f"{DIR}/{NAME}.apk"


def cyg(p): return "/cygdrive/" + p[0].lower() + p[2:].replace("\\", "/")
def dbg(cmd, w=False):
    return subprocess.run([DEBUGFS] + (["-w"] if w else []) + ["-R", cmd, IMG],
                          capture_output=True, text=True, env=ENV)


def main():
    ctxf = os.path.join(WORK, "ctx_sysapp.bin"); open(ctxf, "wb").write(CTX)
    # 1) directory
    dbg(f"mkdir {DIR}", w=True)
    dbg(f"sif {DIR} mode 040755", w=True)
    dbg(f"sif {DIR} uid 0", w=True); dbg(f"sif {DIR} gid 0", w=True)
    dbg(f"ea_set -f {cyg(ctxf)} {DIR} security.selinux", w=True)
    # 2) apk: write (cattura inode) + link
    out = dbg(f"write {cyg(APK)} {DEST}", w=True)
    m = re.search(r"Allocated inode:\s*(\d+)", out.stdout + out.stderr)
    if not m:
        print("ERRORE write:", out.stdout, out.stderr); sys.exit(1)
    ino = m.group(1)
    dbg(f"link <{ino}> {DEST}", w=True)
    dbg(f"sif {DEST} mode 0100644", w=True)
    dbg(f"sif {DEST} uid 0", w=True); dbg(f"sif {DEST} gid 0", w=True)
    dbg(f"ea_set -f {cyg(ctxf)} {DEST} security.selinux", w=True)
    # 3) verifica
    print("inode apk:", ino)
    for p in (DIR, DEST):
        st = dbg(f"stat {p}").stdout
        ea = dbg(f"ea_list {p}").stdout
        mode = re.search(r"Mode:\s*(\d+)", st)
        size = re.search(r"Size:\s*(\d+)", st)
        sel = "selinux" in ea and "system_file" in ea
        print(f"  {p}: mode={mode.group(1) if mode else '?'} size={size.group(1) if size else '?'} selinux_ok={sel}")


if __name__ == "__main__":
    main()
