#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Gateway delle telecamere: il telefono fa da hotspot per le telecamere, aggiunge una subnet fissa
che Tailscale annuncia come subnet router e serve il live con go2rtc. Hotspot, dati mobili e adb
li gestisce il servizio appliance (appliance_system.py), Tailscale il servizio tailscaled
(tailscale_system.py): qui resta solo ciò che riguarda le telecamere.

Cosa finisce in system.img:
  - /system/etc/init/imou-gw.rc: servizio root nel dominio di KernelSU;
  - /system/etc/imou-gw/: boot.sh, gateway.sh, modelli di configurazione, go2rtc statico e un
    collegamento a curl di sistema, nel percorso che gli script delle telecamere già usano.
"""
import os

from rom_assets import Asset
from rom_toolchain import ToolchainError

TOOLS = os.path.dirname(os.path.abspath(__file__))
GATEWAY_SOURCE_DIR = os.path.join(TOOLS, "imou-gw")

INIT_RC_DEST = "/system/etc/init/imou-gw.rc"
GATEWAY_DIR = "/system/etc/imou-gw"
SYSTEM_CURL = "/system/bin/curl"

ASSETS = [
    Asset("go2rtc",
          "https://github.com/AlexxIT/go2rtc/releases/download/v1.10.0/go2rtc_linux_arm64",
          "60cf1bd3fa7fe6fbcbcba94fc61fc628a7576b14e4b485609b68160c86900b58",
          "go2rtc_linux_arm64"),
]

# File del gateway: (sorgente in TOOLS/imou-gw, destinazione, modo)
GATEWAY_FILES = [
    ("boot.sh", f"{GATEWAY_DIR}/boot.sh", "0100755"),
    ("gateway.sh", f"{GATEWAY_DIR}/gateway.sh", "0100755"),
    ("gateway.env.example", f"{GATEWAY_DIR}/gateway.env.example", "0100644"),
    ("go2rtc.yaml.example", f"{GATEWAY_DIR}/go2rtc.yaml.example", "0100644"),
    ("curl.sh", f"{GATEWAY_DIR}/bin/curl", "0100755"),
]


def apply_gateway(tc, img, assets, dry_run=False, log=print):
    """Aggiunge a system.img servizio, script e binari del gateway."""
    if tc.exists(img, GATEWAY_DIR):
        raise ToolchainError(f"{GATEWAY_DIR} esiste già: immagine già processata")
    if not tc.exists(img, SYSTEM_CURL):
        raise ToolchainError(f"{SYSTEM_CURL} assente nella sorgente: il gateway lo usa")

    # (sorgente, destinazione, modo, cartella della label, testo da normalizzare a LF)
    planned = [(os.path.join(GATEWAY_SOURCE_DIR, "imou-gw.rc"), INIT_RC_DEST, "0100644",
                "/system/etc/init", True)]
    planned += [(os.path.join(GATEWAY_SOURCE_DIR, s), d, m, "/system/etc", True) for s, d, m in GATEWAY_FILES]
    planned.append((assets["go2rtc"], f"{GATEWAY_DIR}/bin/go2rtc", "0100755", "/system/etc", False))

    for source, dest, mode, _ref, _text in planned:
        if not os.path.isfile(source):
            raise ToolchainError(f"file del gateway mancante: {source}")
        log(f"  {dest} ({mode[-4:]}) <- {os.path.basename(source)}")
    if dry_run:
        log("  [DRY-RUN] nessuna modifica per il gateway")
        return len(planned)

    contexts = {}
    for source, dest, mode, ref, is_text in planned:
        if ref not in contexts:
            contexts[ref] = tc.context_of(img, ref)
        if is_text:
            source = tc.lf_copy(source, f"imou-gw_{os.path.basename(dest)}")
        tc.write_file(img, source, dest, mode=mode, ctx=contexts[ref])
    for ref, ctx in contexts.items():
        log(f"  etichetta di {ref}: {ctx.rstrip(bytes(1)).decode()}")
    return len(planned)
