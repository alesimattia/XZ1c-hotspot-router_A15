#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Aggiunge parametri alla riga di comando del kernel nell'header v0 di un boot.img, lasciando
identici kernel e ramdisk. Serve a passare kernelsu.allow_shell=1 al driver KernelSU integrato:
con quel parametro la shell di adb (uid 2000) ottiene su senza nessuna concessione dal manager.

L'id dell'header (SHA-1 di kernel, ramdisk e second con le loro dimensioni, come mkbootimg) non
dipende dalla riga di comando: si ricalcola solo per verificare che l'immagine sia quella attesa.

Uso:  python TOOLS/boot_patch.py <boot.img> <out.img> [parametro ...]
"""
import hashlib
import struct
import sys

from rom_toolchain import ToolchainError

BOOT_MAGIC = b"ANDROID!"
CMDLINE_OFFSET = 64
CMDLINE_SIZE = 512
ID_OFFSET = 576
DEFAULT_ARGS = ["kernelsu.allow_shell=1"]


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


def patch_cmdline(source, destination, extra_args=None):
    """Scrive in destination il boot.img con i parametri aggiunti; ritorna la riga di comando."""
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
