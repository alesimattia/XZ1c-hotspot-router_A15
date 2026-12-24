#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Aggiunge o sostituisce parametri nella riga di comando del kernel nell'header v0 di un boot.img,
lasciando identici kernel e ramdisk:
  - kernelsu.allow_shell=1: la shell di adb (uid 2000) ottiene su senza concessioni dal manager;
  - androidboot.init_fatal_reboot_target: la sorgente vale "recovery", quindi un servizio critico che
    si blocca lascerebbe il telefono fermo in TWRP. Un valore che il kernel non conosce porta invece
    al riavvio normale;
  - msm_poweroff.panic_to_recovery=0 e download_mode=0: lo stesso dopo un panic del kernel, che
    altrimenti finisce in recovery o in attesa di un computer che scarichi la memoria.

L'id dell'header (SHA-1 di kernel, ramdisk e second con le loro dimensioni, come mkbootimg) non
dipende dalla riga di comando: si ricalcola solo per verificare che l'immagine sia quella attesa.

Uso:  python TOOLS/boot_patch.py <boot.img> <out.img> [parametro ...]
"""
import hashlib
import re
import struct
import sys
import zlib

from rom_toolchain import ToolchainError

BOOT_MAGIC = b"ANDROID!"
CMDLINE_OFFSET = 64
CMDLINE_SIZE = 512
ID_OFFSET = 576
DEFAULT_ARGS = ["kernelsu.allow_shell=1", "androidboot.init_fatal_reboot_target=normal",
                "msm_poweroff.panic_to_recovery=0", "msm_poweroff.download_mode=0"]


def _pages(size, page_size):
    return (size + page_size - 1) // page_size * page_size


def header_id(data):
    """id SHA-1 dell'header v0 calcolato come mkbootimg, troncato ai 20 byte significativi."""
    kernel_size, _ka, ramdisk_size, _ra, second_size, _sa, _ta, page_size, header_version = \
        struct.unpack_from("<9I", data, 8)
    if header_version != 0:
        raise ToolchainError(f"header boot v{header_version} non gestito (atteso v0)")
    kernel_offset = page_size
    ramdisk_offset = kernel_offset + _pages(kernel_size, page_size)
    second_offset = ramdisk_offset + _pages(ramdisk_size, page_size)
    sha = hashlib.sha1()
    for offset, size in ((kernel_offset, kernel_size), (ramdisk_offset, ramdisk_size),
                         (second_offset, second_size)):
        if size:
            sha.update(data[offset:offset + size])
        sha.update(struct.pack("<I", size))
    return sha.digest()


def kernel_release(path):
    """Versione del kernel di un boot.img, dalla stringa "Linux version" del kernel gzip."""
    data = open(path, "rb").read()
    kernel_size, page_size = struct.unpack_from("<I", data, 8)[0], struct.unpack_from("<I", data, 36)[0]
    compressed = data[page_size:page_size + kernel_size]
    start = compressed.find(b"\x1f\x8b\x08")
    kernel = zlib.decompressobj(31).decompress(compressed[start:]) if start >= 0 else b""
    match = re.search(rb"Linux version (\S+)", kernel)
    if not match:
        raise ToolchainError(f"{path}: versione del kernel non trovata")
    return match.group(1).decode("ascii")


def check_same_kernel(source, other):
    """I moduli del vendor si caricano solo con la versione del kernel per cui sono compilati: ferma
    la build se other ne ha una diversa dal boot.img della sorgente."""
    expected, actual = kernel_release(source), kernel_release(other)
    if actual != expected:
        raise ToolchainError(f"{other}: kernel {actual} diverso da quello della sorgente ({expected})")
    print(f"  kernel {actual}, lo stesso della sorgente")


def patch_cmdline(source, destination, extra_args=None):
    """Scrive in destination il boot.img con i parametri aggiunti, o sostituiti se già presenti;
    ritorna la riga di comando."""
    extra_args = extra_args or DEFAULT_ARGS
    data = bytearray(open(source, "rb").read())
    if data[:8] != BOOT_MAGIC:
        raise ToolchainError(f"{source} non è un boot.img Android")
    if bytes(data[ID_OFFSET:ID_OFFSET + 20]) != header_id(data):
        raise ToolchainError(f"{source}: id dell'header non coerente con kernel e ramdisk")
    cmdline = bytes(data[CMDLINE_OFFSET:CMDLINE_OFFSET + CMDLINE_SIZE]).split(b"\0", 1)[0].decode("ascii")
    words = cmdline.split()
    for arg in extra_args:
        key = arg.split("=", 1)[0]
        words = [w for w in words if w.split("=", 1)[0] != key] + [arg]
    new_cmdline = " ".join(words).encode("ascii")
    if len(new_cmdline) >= CMDLINE_SIZE:
        raise ToolchainError(f"riga di comando troppo lunga ({len(new_cmdline)} byte, massimo {CMDLINE_SIZE - 1})")
    data[CMDLINE_OFFSET:CMDLINE_OFFSET + CMDLINE_SIZE] = new_cmdline.ljust(CMDLINE_SIZE, b"\0")
    open(destination, "wb").write(bytes(data))
    return new_cmdline.decode("ascii")


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    try:
        print(patch_cmdline(sys.argv[1], sys.argv[2], sys.argv[3:] or None))
    except ToolchainError as error:
        sys.exit(f"ERRORE: {error}")


if __name__ == "__main__":
    main()
