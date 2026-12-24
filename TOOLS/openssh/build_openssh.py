#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Ricompila libssh.so e sshd dell'OpenSSH di LineageOS 24.0, che così com'è non accetta connessioni per
due difetti di compilazione e di versione:
  1) config.h definisce solo HAVE_EVP_SHA256, quindi digest-openssl.c (in libssh.so) azzera SHA-384 e
     SHA-512: sshd non riesce a proteggere le chiavi host ("Unable to shield host key") ed esce;
  2) la sandbox rlimit di sshd porta RLIMIT_NOFILE a 0, e con quel limite Linux rifiuta poll() con
     EINVAL ("ssh_dispatch_run_fatal: ... Invalid argument [preauth]"). Le versioni successive di
     OpenSSH usano 1, che basta a poll() e non permette comunque di aprire altri file.
Si compila lo stesso sorgente con le due correzioni; ssh, scp, sftp, ssh-keygen e la configurazione
restano quelli della ROM, e nessuna chiave viene aggiunta.

Va lanciato solo per rifare i binari committati in TOOLS/openssh, che openssh_system.py installa.
Serve un NDK (r28 o successivo) e la system.img della ROM, da cui si leggono le librerie per il
collegamento e gli originali per il confronto dei simboli.

Uso:  python3 TOOLS/openssh/build_openssh.py --ndk <cartella NDK> --system-img <system.img> --work <cartella>
"""
import argparse
import concurrent.futures
import glob
import io
import os
import re
import subprocess
import sys
import tarfile
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from rom_assets import sha256_of  # noqa: E402
from rom_toolchain import Toolchain, ToolchainError  # noqa: E402

OPENSSH_COMMIT = "60ca88651d39f699932f63d41409facc18c5ad19"
BORINGSSL_COMMIT = "ff82e866658b678df9ae4aac825828ce45b50209"
OPENSSH_URL = f"https://codeload.github.com/LineageOS/android_external_openssh/tar.gz/{OPENSSH_COMMIT}"
BORINGSSL_URL = ("https://android.googlesource.com/platform/external/boringssl/+archive/"
                 f"{BORINGSSL_COMMIT}/src/include.tar.gz")
API_LEVEL = 35
ROM_FILES = {
    "libssh.so": "/system/product/lib64/libssh.so",
    "libcrypto.so": "/system/product/lib64/libcrypto.so",
    "libssl.so": "/system/product/lib64/libssl.so",
    "libcutils.so": "/system/lib64/libcutils.so",
    "sshd": "/system/product/bin/sshd",
}
MISSING_DEFINES = ["-DHAVE_EVP_SHA384=1", "-DHAVE_EVP_SHA512=1"]
# L'NDK non ha le intestazioni di libcutils: bastano le dichiarazioni che servconf.c usa.
CUTILS_HEADER = """#pragma once
#define PROPERTY_VALUE_MAX 92
int property_get(const char *key, char *value, const char *default_value);
int property_set(const char *key, const char *value);
"""
# (file, testo originale, testo corretto) applicati al sorgente scaricato
SOURCE_FIXES = [
    ("sandbox-rlimit.c",
     "\tif (setrlimit(RLIMIT_NOFILE, &rl_zero) == -1)\n",
     "\tstruct rlimit rl_one = { 1, 1 };\n\tif (setrlimit(RLIMIT_NOFILE, &rl_one) == -1)\n"),
]


def fetch_tar(url, dest, strip):
    """Scarica un tar.gz ed estrae in dest i file, togliendo le prime strip cartelle dal percorso."""
    if os.path.isdir(dest):
        return
    request = urllib.request.Request(url, headers={"User-Agent": "rom-build"})
    data = urllib.request.urlopen(request, timeout=60).read()
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        for member in archive.getmembers():
            parts = member.name.split("/")[strip:]
            if not member.isfile() or not parts or ".." in parts:
                continue
            path = os.path.join(dest, *parts)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as out:
                out.write(archive.extractfile(member).read())


def fix_sources(source_dir):
    """Applica SOURCE_FIXES; un sorgente già corretto resta com'è, uno diverso dall'atteso ferma tutto."""
    for name, original, fixed in SOURCE_FIXES:
        path = os.path.join(source_dir, name)
        text = open(path, encoding="utf-8").read()
        if fixed in text:
            continue
        if text.count(original) != 1:
            raise ToolchainError(f"{name}: punto da correggere non trovato")
        open(path, "w", encoding="utf-8", newline="\n").write(text.replace(original, fixed))


def module_sources(source_dir, name):
    """Elenco dei .c di un modulo di Android.bp."""
    text = open(os.path.join(source_dir, "Android.bp"), encoding="utf-8").read()
    module = re.search(rf'name: "{name}",.*?srcs: \[(.*?)\]', text, re.S)
    if not module:
        raise ToolchainError(f"modulo {name} non trovato in Android.bp")
    return re.findall(r'"([^"]+\.c)"', module.group(1))


def run(command):
    """Esegue un comando della toolchain e si ferma mostrando l'errore del compilatore."""
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        raise ToolchainError(f"{os.path.basename(command[0])} fallito:\n{result.stderr[-3000:]}")
    return result.stdout


def dynamic_symbols(nm, library, undefined):
    """Simboli dinamici di una libreria: quelli richiesti ad altre o quelli esportati."""
    flag = "--undefined-only" if undefined else "--defined-only"
    return {line.split()[-1].split("@")[0] for line in run([nm, "-D", flag, library]).splitlines() if line.strip()}


def main():
    parser = argparse.ArgumentParser(description="Ricompila libssh.so con SHA-384 e SHA-512.")
    parser.add_argument("--ndk", required=True)
    parser.add_argument("--system-img", required=True)
    parser.add_argument("--work", required=True)
    args = parser.parse_args()

    candidates = glob.glob(os.path.join(args.ndk, "toolchains", "llvm", "prebuilt", "*", "bin"))
    if not candidates:
        raise ToolchainError(f"NDK non valido: {args.ndk}")
    binaries = candidates[0]
    clang, nm, strip = (os.path.join(binaries, name) for name in ("clang", "llvm-nm", "llvm-strip"))
    work = os.path.abspath(args.work)
    toolchain = Toolchain(os.path.dirname(HERE), work=work)
    source, headers = os.path.join(work, "openssh"), os.path.join(work, "boringssl")
    fetch_tar(OPENSSH_URL, source, 1)
    fetch_tar(BORINGSSL_URL, headers, 0)
    fix_sources(source)
    os.makedirs(os.path.join(headers, "cutils"), exist_ok=True)
    with open(os.path.join(headers, "cutils", "properties.h"), "w", encoding="utf-8", newline="\n") as out:
        out.write(CUTILS_HEADER)

    rom = {}
    for name, path in ROM_FILES.items():
        local = os.path.join(work, f"rom_{name}")
        if os.path.exists(local):
            os.remove(local)
        rom[name] = toolchain.read_file(args.system_img, path, local)

    target = f"--target=aarch64-linux-android{API_LEVEL}"
    flags = [target, "-O2", "-fPIC", "-fstack-protector-strong", "-D_FORTIFY_SOURCE=2", "-DANDROID",
             *MISSING_DEFINES, "-w", "-Wno-incompatible-pointer-types",
             "-Werror=implicit-function-declaration", "-Werror=int-conversion",
             f"-ffile-prefix-map={work}=.",
             f"-I{source}", f"-I{source}/openbsd-compat", f"-I{source}/prebuilt-intermediates", f"-I{headers}"]
    link_flags = [target, "-Wl,--no-undefined", "-Wl,-z,max-page-size=16384", "-Wl,--build-id=none"]
    system_libraries = [rom["libcrypto.so"], rom["libssl.so"], "-lz", "-ldl", "-lm"]

    def compile_module(module, extra_flags):
        """Compila in parallelo i sorgenti di un modulo e restituisce i file oggetto."""
        objects_dir = os.path.join(work, f"obj_{module}")
        os.makedirs(objects_dir, exist_ok=True)

        def compile_one(name):
            """Compila un sorgente e restituisce il file oggetto."""
            destination = os.path.join(objects_dir, name.replace("/", "_")[:-2] + ".o")
            run([clang, *flags, *extra_flags, "-c", os.path.join(source, name), "-o", destination])
            return destination

        with concurrent.futures.ThreadPoolExecutor(os.cpu_count()) as pool:
            return list(pool.map(compile_one, module_sources(source, module)))

    library, daemon = os.path.join(work, "libssh.so"), os.path.join(work, "sshd")
    run([clang, *link_flags, "-shared", "-Wl,-soname,libssh.so", *compile_module("libssh", ["-DENABLE_SK"]),
         *system_libraries, "-o", library])
    missing = dynamic_symbols(nm, rom["libssh.so"], False) - dynamic_symbols(nm, library, False)
    if missing:
        raise ToolchainError(f"simboli esportati dall'originale e assenti: {', '.join(sorted(missing)[:20])}")
    if not {"EVP_sha384", "EVP_sha512"} <= dynamic_symbols(nm, library, True):
        raise ToolchainError("libssh.so non usa EVP_sha384 e EVP_sha512: correzione non applicata")
    run([clang, *link_flags, "-pie", *compile_module("sshd", []), library, rom["libcutils.so"],
         *system_libraries, "-o", daemon])

    for built, mode in ((library, 0o644), (daemon, 0o755)):
        run([strip, "--strip-all", built])
        output = os.path.join(HERE, os.path.basename(built))
        os.replace(built, output)
        os.chmod(output, mode)
        print(f"{output} ({os.path.getsize(output)} byte) sha256 {sha256_of(output)}")


if __name__ == "__main__":
    try:
        main()
    except ToolchainError as error:
        sys.exit(f"ERRORE: {error}")
