#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Assembla il modulo `appliance_tweaks-ksu.zip` da TOOLS/ksu_module/.

Il modulo si installa dal Manager KernelSU-Next, che legge `module.prop` ed
esegue `service.sh` in late_start: nello zip servono solo quei due file.
(Il vecchio `update-binary` per il flash da recovery e' stato eliminato: dipendeva
da un runtime esterno assente su un device KernelSU, quindi l'installazione da
TWRP abortiva comunque.)

⚠️ Il modulo richiede `ksud`, che NON e' presente nel ramdisk del boot.img lilac
(vedi memoria project-root-ksu-lilac): oggi il mount dei moduli non funziona, il
root per-app si'.

Uso:  python3 TOOLS/build_module.py [-o out.zip]
@since 26/07/26 Mattia Alesi
"""
import argparse
import os
import zipfile

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
SRC = os.path.join(TOOLS, "ksu_module")
FILES = ("module.prop", "service.sh")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-o", "--out", default=os.path.join(ROOT, "appliance_tweaks-ksu.zip"))
    a = ap.parse_args()

    for f in FILES:
        if not os.path.isfile(os.path.join(SRC, f)):
            raise SystemExit(f"ERRORE: manca {os.path.join(SRC, f)}")

    if os.path.exists(a.out):
        os.remove(a.out)
    with zipfile.ZipFile(a.out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in FILES:
            z.write(os.path.join(SRC, f), f)
    print(f"modulo -> {a.out} ({os.path.getsize(a.out)} byte)")


if __name__ == "__main__":
    main()
