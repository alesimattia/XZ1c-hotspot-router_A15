#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tailscale nativo nella partizione di sistema: i binari Linux ufficiali tailscaled e tailscale
girano come servizio init root, senza app nè VPN di Android, e il telefono fa da subnet router.
In modalità TUN anche app e servizi del telefono raggiungono i nodi del tailnet per indirizzo.

Cosa finisce in system.img:
  - /system/etc/tailscale/bin/{tailscaled,tailscale}: binari statici arm64 verificati con sha256;
  - /system/etc/tailscale/tailscaled.sh e tailscale.env.example: avvio, sorveglianza e modello di
    configurazione (lo stato del nodo sta in /data/adb/tailscale, l'unica parte scrivibile);
  - /system/etc/init/tailscaled.rc: servizio root nel dominio di KernelSU, riavviato da init;
  - /system/bin/tailscale: la CLI con il socket del demone;
  - /system/etc/resolv.conf: resolver per i binari statici Go e musl, che non usano quello di
    Android;
  - /system/etc/passwd e group con l'utente root: il server SSH di tailscaled (--ssh) cerca
    l'utente lì, e Android li ha vuoti perchè bionic non li usa.
"""
import os

from rom_assets import Asset
from rom_toolchain import ToolchainError

TOOLS = os.path.dirname(os.path.abspath(__file__))
SOURCE_DIR = os.path.join(TOOLS, "tailscale")

TAILSCALE_VERSION = "1.106.6"
TAILSCALE = Asset(
    "tailscale",
    f"https://pkgs.tailscale.com/stable/tailscale_{TAILSCALE_VERSION}_arm64.tgz",
    "76acc25127c51ea02241030e996e986144d8b9e1097140bba84bd37853ed0c28",
    f"tailscale_{TAILSCALE_VERSION}_arm64.tgz",
    members={
        f"tailscale_{TAILSCALE_VERSION}_arm64/tailscaled":
            "f0e9465e0ecf2fdc7a2761de795f2038f71c713042f070fc2051dde86f562174",
        f"tailscale_{TAILSCALE_VERSION}_arm64/tailscale":
            "d260234fea46a964294aa893207d5b1ad8c38e04f5a025a70487ffc3ad53967b",
    })
ASSETS = [TAILSCALE]

TAILSCALE_DIR = "/system/etc/tailscale"
# tailscaled.sh legge lo stato del nodo dal socket del demone con il curl della sorgente
SYSTEM_CURL = "/system/bin/curl"
# (sorgente in TOOLS/tailscale, destinazione, modo, cartella da cui prendere la label)
SCRIPT_FILES = [
    ("tailscaled.sh", f"{TAILSCALE_DIR}/tailscaled.sh", "0100755", "/system/etc"),
    ("tailscale.env.example", f"{TAILSCALE_DIR}/tailscale.env.example", "0100644", "/system/etc"),
    ("tailscaled.rc", "/system/etc/init/tailscaled.rc", "0100644", "/system/etc/init"),
    ("tailscale-wrapper.sh", "/system/bin/tailscale", "0100755", "/system/bin"),
    ("resolv.conf", "/system/etc/resolv.conf", "0100644", "/system/etc"),
]
# (sorgente in TOOLS/tailscale, file della sorgente che sostituisce, vuoto, con modo e label propri)
ACCOUNT_FILES = [
    ("passwd", "/system/etc/passwd"),
    ("group", "/system/etc/group"),
]


def apply_tailscale(tc, img, assets, dry_run=False, log=print):
    """Aggiunge binari, servizio e CLI di Tailscale a system.img."""
    if tc.exists(img, TAILSCALE_DIR):
        raise ToolchainError(f"{TAILSCALE_DIR} esiste già: immagine già processata")
    if not tc.exists(img, SYSTEM_CURL):
        raise ToolchainError(f"{SYSTEM_CURL} assente nella sorgente: tailscaled.sh lo usa")
    for existing in ("/system/bin/tailscale", "/system/etc/resolv.conf"):
        if tc.exists(img, existing):
            raise ToolchainError(f"{existing} esiste già nella sorgente: da verificare prima di sostituirlo")
    # (sorgente, destinazione, modo, cartella della label, testo da normalizzare a LF)
    planned = [(assets[f"{TAILSCALE.name}/{name}"], f"{TAILSCALE_DIR}/bin/{name}", "0100755",
                "/system/etc", False) for name in ("tailscaled", "tailscale")]
    planned += [(os.path.join(SOURCE_DIR, s), d, m, ref, True) for s, d, m, ref in SCRIPT_FILES]
    accounts = [(os.path.join(SOURCE_DIR, s), d) for s, d in ACCOUNT_FILES]
    for source, dest, mode, _ref, _text in planned:
        if not os.path.isfile(source):
            raise ToolchainError(f"file di Tailscale mancante: {source}")
        log(f"  {dest} ({mode[-4:]}) <- {os.path.basename(source)}")
    for source, dest in accounts:
        if not os.path.isfile(source):
            raise ToolchainError(f"file di Tailscale mancante: {source}")
        _check_empty_account_file(tc, img, dest)
        log(f"  {dest} (sostituito, modo e label invariati) <- {os.path.basename(source)}")
    if dry_run:
        log("  [DRY-RUN] nessuna modifica per Tailscale")
        return len(planned) + len(accounts)
    contexts = {}
    for source, dest, mode, ref, is_text in planned:
        if ref not in contexts:
            contexts[ref] = tc.context_of(img, ref)
        if is_text:
            source = tc.lf_copy(source, os.path.basename(source))
        tc.write_file(img, source, dest, mode=mode, ctx=contexts[ref])
    for ref, ctx in contexts.items():
        log(f"  etichetta di {ref}: {ctx.rstrip(bytes(1)).decode()}")
    for source, dest in accounts:
        # passwd e group hanno label proprie (system_passwd_file, system_group_file): si conservano.
        mode = tc.mode_of(img, dest)
        ctx = tc.context_of(img, dest)
        tc.dbg(img, f"rm {dest}", write=True)
        tc.write_file(img, tc.lf_copy(source, os.path.basename(source)), dest, mode=mode, ctx=ctx)
        log(f"  {dest}: etichetta {ctx.rstrip(bytes(1)).decode()}")
    return len(planned) + len(accounts)


# Usata da apply_tailscale: sostituisce passwd e group solo se nella sorgente esistono vuoti, come
# in LineageOS; un contenuto diverso va valutato prima di perderlo.
def _check_empty_account_file(tc, img, path):
    if not tc.exists(img, path):
        raise ToolchainError(f"{path} assente nella sorgente: da verificare prima di aggiungerlo")
    local = tc.read_file(img, path, os.path.join(tc.work, os.path.basename(path) + ".orig"))
    if os.path.getsize(local) != 0:
        raise ToolchainError(f"{path} non è vuoto nella sorgente: da verificare prima di sostituirlo")
