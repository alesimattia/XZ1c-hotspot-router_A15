#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Binari di terzi della ROM: si accettano solo con lo sha256 atteso, così una build non incorpora mai
un file diverso da quello verificato. Il manager KernelSU sta nel repository, in TOOLS; gli altri si
scaricano dalla fonte ufficiale nella cache EXTRACTED/assets, perchè alcuni superano i limiti di GitHub.

Usato da appliance_system.py (manager KernelSU), tailscale_system.py (Tailscale) e
imou_gateway.py (go2rtc, curl).
"""
import hashlib
import os
import tarfile
import urllib.request

from rom_toolchain import ToolchainError

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
DEFAULT_ASSET_CACHE = os.path.join(ROOT, "EXTRACTED", "assets")


class Asset:
    """Binario di terzi con URL ufficiale e sha256. Per un archivio tar, members associa a ogni
    file da estrarre il suo sha256; i membri estratti diventano i percorsi restituiti. Con
    bundled_dir il file committato in quella cartella prevale sul download."""

    def __init__(self, name, url, sha256, file_name, members=None, bundled_dir=None):
        self.name = name
        self.url = url
        self.sha256 = sha256
        self.file_name = file_name
        self.members = members or {}
        self.bundled_dir = bundled_dir


def sha256_of(path):
    """sha256 esadecimale di un file letto a blocchi."""
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _download(url, local, log):
    log(f"  download {url}")
    request = urllib.request.Request(url, headers={"User-Agent": "rom-build"})
    with urllib.request.urlopen(request) as response, open(local + ".part", "wb") as out:
        while True:
            chunk = response.read(1 << 20)
            if not chunk:
                break
            out.write(chunk)
    os.replace(local + ".part", local)


def fetch_assets(assets, cache_dir=DEFAULT_ASSET_CACHE, log=print):
    """Scarica (o riusa dalla cache) gli asset e ne verifica l'hash. Ritorna {nome: percorso};
    per gli archivi la chiave è "nome/membro" con il nome del file senza cartelle."""
    os.makedirs(cache_dir, exist_ok=True)
    paths = {}
    for asset in assets:
        bundled = os.path.join(asset.bundled_dir, asset.file_name) if asset.bundled_dir else None
        if bundled and os.path.isfile(bundled):
            # Il file committato non si sostituisce mai con un download: un hash diverso ferma la build.
            local = bundled
        else:
            local = os.path.join(cache_dir, asset.file_name)
            if not (os.path.isfile(local) and sha256_of(local) == asset.sha256):
                _download(asset.url, local, log)
        actual = sha256_of(local)
        if actual != asset.sha256:
            raise ToolchainError(f"hash di {asset.file_name} non valido: {actual}")
        if not asset.members:
            paths[asset.name] = local
            log(f"  {asset.name}: {asset.file_name} verificato")
            continue
        with tarfile.open(local) as archive:
            for member, member_sha256 in asset.members.items():
                data = archive.extractfile(member).read()
                if hashlib.sha256(data).hexdigest() != member_sha256:
                    raise ToolchainError(f"hash di {member} in {asset.file_name} non valido")
                short_name = os.path.basename(member)
                member_path = os.path.join(cache_dir, f"{asset.name}-{short_name}")
                with open(member_path, "wb") as fh:
                    fh.write(data)
                paths[f"{asset.name}/{short_name}"] = member_path
                log(f"  {asset.name}: {short_name} verificato")
    return paths
