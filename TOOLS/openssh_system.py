#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
OpenSSH della ROM funzionante: la LineageOS 24.0 lo contiene, ma sshd non carica le chiavi host e
rifiuta ogni connessione per due difetti descritti in openssh/build_openssh.py. Qui si sostituiscono
solo libssh.so e sshd con quelli ricompilati dallo stesso sorgente.

La ROM non lo configura e non lo avvia: chiavi, sshd_config e avvio (start-ssh) restano all'utente,
che può usarlo quando telefono e computer sono sulla stessa rete Wi-Fi.
"""
import os

from rom_assets import sha256_of
from rom_toolchain import ToolchainError

TOOLS = os.path.dirname(os.path.abspath(__file__))
SOURCE_DIR = os.path.join(TOOLS, "openssh")
# (file in TOOLS/openssh, sha256, file della ROM che sostituisce)
OPENSSH_FILES = [
    ("libssh.so", "46f369df4f1f1f5bfcfd43b42ba3a3c6cb90ee7dfb5cde80fc4ad3ce45b164d4", "/system/product/lib64/libssh.so"),
    ("sshd", "ca45daebe66aa21cc52285e490972e076093342d522cbc9b2fd12d69011ca61b", "/system/product/bin/sshd"),
]


def apply_openssh(tc, img, dry_run=False, log=print):
    """Sostituisce libssh.so e sshd in system.img con i binari committati, se l'hash è quello atteso."""
    for name, sha256, dest in OPENSSH_FILES:
        source = os.path.join(SOURCE_DIR, name)
        if not os.path.isfile(source) or sha256_of(source) != sha256:
            raise ToolchainError(f"{source} assente o con sha256 diverso da quello atteso")
        if not tc.exists(img, dest):
            raise ToolchainError(f"{dest} assente nella sorgente: OpenSSH non è quello previsto")
        if not dry_run:
            tc.replace_file(img, source, dest)
        log(f"  {dest} {'da sostituire' if dry_run else 'sostituito'}")
