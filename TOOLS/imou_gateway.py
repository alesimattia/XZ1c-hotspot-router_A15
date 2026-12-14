#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Gateway delle telecamere: il telefono fa da hotspot per le telecamere, aggiunge una subnet fissa
che Tailscale annuncia come subnet router e serve il live con go2rtc. Hotspot, dati mobili e adb
li gestisce il servizio appliance (appliance_system.py), Tailscale il servizio tailscaled
(tailscale_system.py): qui resta solo ciò che riguarda le telecamere.

Cosa finisce in system.img:
  - /system/etc/init/imou-gw.rc: servizio root nel dominio su, che esiste solo su userdebug;
  - /system/etc/imou-gw/: boot.sh, gateway.sh, modelli di configurazione, go2rtc e curl statici.
"""
import os

from rom_assets import Asset
from rom_toolchain import ToolchainError

TOOLS = os.path.dirname(os.path.abspath(__file__))
GATEWAY_SOURCE_DIR = os.path.join(TOOLS, "imou-gw")

INIT_RC_DEST = "/system/etc/init/imou-gw.rc"
GATEWAY_DIR = "/system/etc/imou-gw"
BUILD_PROP = "/system/build.prop"

ASSETS = [
    Asset("go2rtc",
          "https://github.com/AlexxIT/go2rtc/releases/download/v1.10.0/go2rtc_linux_arm64",
          "60cf1bd3fa7fe6fbcbcba94fc61fc628a7576b14e4b485609b68160c86900b58",
          "go2rtc_linux_arm64"),
    Asset("curl",
          "https://github.com/stunnel/static-curl/releases/download/8.24.0/curl-linux-aarch64-musl-8.24.0.tar.xz",
          "1ff775b469c890c308c60aa00ce4f1cd418540087ec505ddf3b918515b9c1fe0",
          "curl-linux-aarch64-musl-8.24.0.tar.xz",
          members={"curl": "da4d3e5d72771f45c864a72fb90c4bbd283339acd5a113a08066de74821c7da4"}),
]

# File del gateway: (sorgente in TOOLS/imou-gw, destinazione, modo)
GATEWAY_FILES = [
    ("boot.sh", f"{GATEWAY_DIR}/boot.sh", "0100755"),
    ("gateway.sh", f"{GATEWAY_DIR}/gateway.sh", "0100755"),
    ("gateway.env.example", f"{GATEWAY_DIR}/gateway.env.example", "0100644"),
    ("go2rtc.yaml.example", f"{GATEWAY_DIR}/go2rtc.yaml.example", "0100644"),
]


def _read_text(tc, img, path):
    local = os.path.join(tc.work, os.path.basename(path) + ".check")
    if os.path.exists(local):
        os.remove(local)
    tc.read_file(img, path, local)
    return open(local, "rb").read().decode("utf-8", "replace")


def check_prerequisites(tc, img, log=print):
    """Il servizio imou-gw entra nel dominio su, che init assegna solo sulle build userdebug."""
    if "ro.build.type=userdebug" not in _read_text(tc, img, BUILD_PROP):
        raise ToolchainError("build non userdebug: il servizio imou-gw con seclabel u:r:su:s0 non partirebbe")
    log("  build userdebug: il servizio imou-gw può entrare nel dominio su")


def apply_gateway(tc, img, assets, dry_run=False, log=print):
    """Aggiunge a system.img servizio, script e binari del gateway."""
    if tc.exists(img, GATEWAY_DIR):
        raise ToolchainError(f"{GATEWAY_DIR} esiste già: immagine già processata")
    check_prerequisites(tc, img, log)

    # (sorgente, destinazione, modo, cartella della label, testo da normalizzare a LF)
    planned = [(os.path.join(GATEWAY_SOURCE_DIR, "imou-gw.rc"), INIT_RC_DEST, "0100644",
                "/system/etc/init", True)]
    planned += [(os.path.join(GATEWAY_SOURCE_DIR, s), d, m, "/system/etc", True) for s, d, m in GATEWAY_FILES]
    planned.append((assets["go2rtc"], f"{GATEWAY_DIR}/bin/go2rtc", "0100755", "/system/etc", False))
    planned.append((assets["curl/curl"], f"{GATEWAY_DIR}/bin/curl", "0100755", "/system/etc", False))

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
