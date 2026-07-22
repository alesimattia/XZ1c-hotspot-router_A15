#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Applica le modifiche a /system/build.prop dentro system.img via debugfs.

Modifiche:
  - ro.storage_manager.enabled=true  -> false   (StorageManager rimosso)
  - append: ro.setupwizard.mode=DISABLED        (SetupWizard rimosso)
  - append: ro.config.ringtone / notification_sound / alarm_alert
            (unico file mantenuto per ogni tipo di suono)

Metodo di scrittura (workaround per debugfs 1.44.5 che con `write` alloca
l'inode ma non crea la voce di directory nelle dir con extent):
  rm  -> write (cattura "Allocated inode: N") -> link <N> dest
       -> sif mode/uid/gid -> ea_set -f security.selinux (con NUL finale)

@since 16/07/26 Mattia Alesi
"""
import subprocess, os, sys, re

CYG_BIN = r"C:\xz\e2fsprogs"
CYG_SBIN = r"C:\xz\e2fsprogs"
DEBUGFS = os.path.join(CYG_SBIN, "debugfs.exe")
WORK = r"C:\xz\work"
os.makedirs(WORK, exist_ok=True)
IMG = sys.argv[1] if len(sys.argv) > 1 else r"C:\xz\rom_extracted\system.img"

ENV = dict(os.environ)
ENV["PATH"] = CYG_BIN + ";" + CYG_SBIN + ";" + ENV.get("PATH", "")

BP = "/system/build.prop"
SELINUX_CTX = b"u:object_r:system_file:s0\x00"   # 26 byte, identico all'originale

APPEND = """\
####################################
# Debloat estremo appliance-hotspot (Mattia Alesi) - 16/07/26
####################################
# SetupWizard rimosso: disabilita il wizard e marca il device come provisioned
ro.setupwizard.mode=DISABLED
# Suoni di default -> puntano all'unico file mantenuto per ogni tipo
ro.config.ringtone=Orion.ogg
ro.config.notification_sound=pixiedust.ogg
ro.config.alarm_alert=Alarm_Beep_01.ogg
"""


def cygpath(win):
    return "/cygdrive/" + win[0].lower() + win[2:].replace("\\", "/")


def dbg(cmd, write=False):
    args = [DEBUGFS] + (["-w"] if write else []) + ["-R", cmd, IMG]
    return subprocess.run(args, capture_output=True, text=True, env=ENV)


def main():
    # 1) dump build.prop originale
    dump = os.path.join(WORK, "bp_orig.prop")
    r = dbg(f"dump {BP} {cygpath(dump)}")
    if not os.path.exists(dump) or os.path.getsize(dump) == 0:
        print("ERRORE: dump build.prop fallito:", r.stdout, r.stderr)
        sys.exit(1)
    text = open(dump, "r", encoding="utf-8", newline="\n").read()

    # 2) modifiche testuali
    if "ro.storage_manager.enabled=true" in text:
        text = text.replace("ro.storage_manager.enabled=true",
                            "ro.storage_manager.enabled=false")
    # inserisce APPEND prima di "# end of file" (o in coda)
    if "# end of file" in text:
        text = text.replace("# end of file", APPEND + "# end of file")
    else:
        text = text.rstrip("\n") + "\n" + APPEND

    newbp = os.path.join(WORK, "bp_new.prop")
    open(newbp, "w", encoding="utf-8", newline="\n").write(text)
    print(f"build.prop nuovo: {len(text)} byte (orig {os.path.getsize(dump)})")

    # 3) file col contesto SELinux (NUL-terminated) per ea_set -f
    ctx = os.path.join(WORK, "ctx.bin")
    open(ctx, "wb").write(SELINUX_CTX)

    # 4) rm vecchio
    dbg(f"rm {BP}", write=True)

    # 5) write nuovo -> cattura inode allocato
    out = dbg(f"write {cygpath(newbp)} {BP}", write=True)
    m = re.search(r"Allocated inode:\s*(\d+)", out.stdout + out.stderr)
    if not m:
        print("ERRORE: write non ha allocato inode:", out.stdout, out.stderr)
        sys.exit(1)
    ino = m.group(1)
    print("inode allocato:", ino)

    # 6) link inode -> path, poi metadati
    dbg(f"link <{ino}> {BP}", write=True)
    dbg(f"sif {BP} mode 0100600", write=True)
    dbg(f"sif {BP} uid 0", write=True)
    dbg(f"sif {BP} gid 0", write=True)
    dbg(f"ea_set -f {cygpath(ctx)} {BP} security.selinux", write=True)

    # 7) verifica
    st = dbg(f"stat {BP}").stdout
    ea = dbg(f"ea_list {BP}").stdout
    print("--- STAT ---")
    for line in st.splitlines():
        if re.search(r"Inode:|Mode:|User:|Group:|Size:|Links:", line):
            print(line)
    print("--- EA ---")
    for line in ea.splitlines():
        if "selinux" in line:
            print(line)
    # controllo contenuto (ultime righe)
    tail = dbg(f"cat {BP}").stdout.splitlines()[-8:]
    print("--- TAIL build.prop ---")
    print("\n".join(tail))


if __name__ == "__main__":
    main()
