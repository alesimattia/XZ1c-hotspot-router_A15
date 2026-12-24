#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Astrazione della toolchain per la build della ROM appliance lilac: risolve i
binari per piattaforma (macOS / Windows) e incapsula le operazioni debugfs.

Perche' esiste: la pipeline e' identica sui due OS, cambiano solo tre cose, tutte
confinate qui.
  1) Percorsi dei binari: e2fsprogs Homebrew su macOS, bundle Cygwin in
     TOOLS/e2fsprogs su Windows; brotli da Homebrew o da Git\\mingw64.
  2) Forma dei path dei file LOCALI passati DENTRO i comandi debugfs: la build
     Cygwin vuole /cygdrive/c/... (il path dell'immagine come argomento accetta
     invece C:/...). Su macOS nessuna conversione.
  3) `write` di debugfs non accetta un percorso come nome di destinazione: con
     e2fsprogs 1.44.5 (bundle Cygwin) crea nella radice una voce che contiene le
     barre, che poi e2fsck rinomina in `/.system.etc...`. Qui si entra nella
     cartella con `cd` e si scrive il solo nome del file, su entrambe le versioni.

NB: invocando i binari via subprocess non serve MSYS_NO_PATHCONV (nessuna shell
MSYS di mezzo, quindi nessuna conversione automatica degli argomenti).

@since 26/07/26 Mattia Alesi
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

CTX_SYSTEM = b"u:object_r:system_file:s0\x00"
CTX_VENDOR_CONFIG = b"u:object_r:vendor_configs_file:s0\x00"

_MAC_E2FS = "/opt/homebrew/opt/e2fsprogs/sbin"
_WIN_BROTLI = (r"C:\Program Files\Git\mingw64\bin\brotli.exe",
               r"C:\Program Files\Git\ucrt64\bin\brotli.exe")


class ToolchainError(RuntimeError):
    pass


def _first_existing(*cands):
    for c in cands:
        if c and os.path.isfile(c):
            return c
    return None


class Toolchain:
    """Binari + primitive debugfs. Un'istanza per build."""

    def __init__(self, tools_dir, work=None):
        self.tools_dir = os.path.abspath(tools_dir)
        self.windows = sys.platform.startswith("win")
        exe = ".exe" if self.windows else ""

        if self.windows:
            bundle = os.path.join(self.tools_dir, "e2fsprogs")
            self.debugfs = _first_existing(os.path.join(bundle, "debugfs.exe"),
                                           shutil.which("debugfs"))
            self.e2fsck = _first_existing(os.path.join(bundle, "e2fsck.exe"),
                                          shutil.which("e2fsck"))
            self.resize2fs = _first_existing(os.path.join(bundle, "resize2fs.exe"),
                                             shutil.which("resize2fs"))
            self.brotli = _first_existing(shutil.which("brotli"), *_WIN_BROTLI)
        else:
            self.debugfs = _first_existing(f"{_MAC_E2FS}/debugfs", shutil.which("debugfs"))
            self.e2fsck = _first_existing(f"{_MAC_E2FS}/e2fsck", shutil.which("e2fsck"))
            self.resize2fs = _first_existing(f"{_MAC_E2FS}/resize2fs", shutil.which("resize2fs"))
            self.brotli = shutil.which("brotli")

        missing = [n for n, v in (("debugfs", self.debugfs), ("e2fsck", self.e2fsck),
                                  ("resize2fs", self.resize2fs), ("brotli", self.brotli))
                   if not v]
        if missing:
            raise ToolchainError(
                "binari mancanti: " + ", ".join(missing) + "\n" +
                ("  Windows: metti il bundle e2fsprogs in TOOLS/e2fsprogs e installa Git for Windows (brotli in mingw64\\bin)"
                 if self.windows else
                 "  macOS: brew install e2fsprogs brotli"))

        self.work = os.path.abspath(work or os.path.join(tempfile.gettempdir(),
                                                         "rom-build-lilac"))
        os.makedirs(self.work, exist_ok=True)
        self._ctx_cache = {}
        _ = exe  # forma dei nomi gia' risolta sopra

    # ---------------------------------------------------------------- path ---
    def local(self, path):
        """Path di un file LOCALE come lo vuole debugfs dentro un comando."""
        p = os.path.abspath(path)
        if not self.windows:
            return p
        drive, rest = os.path.splitdrive(p)
        return "/cygdrive/" + drive[0].lower() + rest.replace("\\", "/")

    def ctx_file(self, ctx=CTX_SYSTEM):
        """File con la stringa di contesto SELinux NUL-terminata (ea_set -f)."""
        if ctx not in self._ctx_cache:
            name = os.path.join(self.work, f"ctx_{len(self._ctx_cache)}.bin")
            with open(name, "wb") as fh:
                fh.write(ctx)
            self._ctx_cache[ctx] = name
        return self._ctx_cache[ctx]

    # ------------------------------------------------------------- debugfs ---
    def dbg(self, img, cmd, write=False):
        args = [self.debugfs] + (["-w"] if write else []) + ["-R", cmd, img]
        return subprocess.run(args, capture_output=True, text=True, errors="replace")

    def dbg_batch(self, img, lines, tag="cmds"):
        cf = os.path.join(self.work, f"dbg_{tag}.txt")
        with open(cf, "w", newline="\n") as fh:
            fh.write("\n".join(lines) + "\n")
        return subprocess.run([self.debugfs, "-w", "-f", cf, img],
                              capture_output=True, text=True, errors="replace")

    def exists(self, img, path):
        r = self.dbg(img, f"stat {path}")
        return "Inode:" in r.stdout and "File not found" not in (r.stdout + r.stderr)

    def ls_entries(self, img, path):
        """[(mode, name)] di path. Formato `ls -l -p`: /inode/mode/uid/gid/name/size/"""
        out = []
        for line in self.dbg(img, f"ls -l -p {path}").stdout.splitlines():
            line = line.strip()
            if not line.startswith("/"):
                continue
            f = line.split("/")
            if len(f) < 7:
                continue
            mode, name = f[2], f[5]
            if name in (".", "..", ""):
                continue
            out.append((mode, name))
        return out

    def walk(self, img, path):
        """(files, dirs) sotto path; dirs con le figlie prima delle madri."""
        files, dirs = [], []
        for mode, name in self.ls_entries(img, path):
            full = f"{path}/{name}"
            if mode.startswith("04"):
                f, d = self.walk(img, full)
                files += f
                dirs += d
                dirs.append(full)
            else:
                files.append(full)
        return files, dirs

    def rm_tree_cmds(self, img, path):
        """Comandi per cancellare path ricorsivamente (debugfs non ha rm -r)."""
        if not self.exists(img, path):
            return []
        files, dirs = self.walk(img, path)
        return [f"rm {p}" for p in files] + \
               [f"rmdir {p}" for p in dirs] + [f"rmdir {path}"]

    def mkdir_p(self, img, path, ctx=CTX_SYSTEM):
        """debugfs mkdir NON crea i genitori: crearli uno per uno."""
        parts = [p for p in path.strip("/").split("/") if p]
        cur = ""
        cf = self.ctx_file(ctx)
        for p in parts:
            cur = f"{cur}/{p}"
            if self.exists(img, cur):
                continue
            self.dbg(img, f"mkdir {cur}", write=True)
            self.dbg_batch(img, [f"sif {cur} mode 040755", f"sif {cur} uid 0",
                                 f"sif {cur} gid 0",
                                 f"ea_set -f {cf} {cur} security.selinux"],
                           tag="mkdir")

    def write_file(self, img, src, dest, mode="0100644", ctx=CTX_SYSTEM, owner=(0, 0)):
        """Scrive un file locale nell'immagine con modo, label e proprietario indicati. Il file di
        destinazione non deve esistere; si scrive dalla sua cartella (vedi il punto 3 in testa)."""
        folder, name = os.path.split(dest)
        self.mkdir_p(img, folder, ctx)
        r = self.dbg_batch(img, [f"cd {folder}", f"write {self.local(src)} {name}"], tag="write")
        if not self.exists(img, dest):
            raise ToolchainError(f"write fallita per {dest}: {r.stdout.strip()} {r.stderr.strip()}")
        cf = self.ctx_file(ctx)
        self.dbg_batch(img, [f"sif {dest} mode {mode}", f"sif {dest} uid {owner[0]}",
                             f"sif {dest} gid {owner[1]}",
                             f"ea_set -f {cf} {dest} security.selinux"], tag="meta")
        return True

    def replace_file(self, img, src, dest):
        """Sostituisce il contenuto di un file dell'immagine conservando modo, proprietario e label.
        Usata da appliance_system.py, image_patches.py e openssh_system.py."""
        if not self.exists(img, dest):
            raise ToolchainError(f"file da sostituire assente: {dest}")
        mode, ctx, owner = self.mode_of(img, dest), self.context_of(img, dest), self.owner_of(img, dest)
        self.dbg(img, f"rm {dest}", write=True)
        self.write_file(img, src, dest, mode=mode, ctx=ctx, owner=owner)

    def read_bytes(self, img, path):
        """Contenuto di un file dell'immagine, letto passando da una copia di lavoro."""
        local = os.path.join(self.work, "read_bytes.bin")
        if os.path.exists(local):
            os.remove(local)
        with open(self.read_file(img, path, local), "rb") as fh:
            return fh.read()

    def replace_bytes(self, img, path, data):
        """Come replace_file, con il contenuto già in memoria."""
        local = os.path.join(self.work, "replace_bytes.bin")
        with open(local, "wb") as fh:
            fh.write(data)
        self.replace_file(img, local, path)

    def read_file(self, img, path, dest_local):
        """Estrae un file dall'immagine (dump: sicuro anche sui binari)."""
        self.dbg(img, f"dump {path} {self.local(dest_local)}")
        if not os.path.isfile(dest_local):
            raise ToolchainError(f"dump fallito per {path}")
        return dest_local

    def context_of(self, img, path, default=CTX_SYSTEM):
        """Etichetta SELinux NUL-terminata di un file o cartella dell'immagine: i file aggiunti
        prendono quella della cartella che li ospita, o del file che sostituiscono."""
        out = os.path.join(self.work, "ctx_read.bin")
        if os.path.exists(out):
            os.remove(out)
        self.dbg(img, f"ea_get -f {self.local(out)} {path} security.selinux")
        if not os.path.isfile(out) or os.path.getsize(out) == 0:
            return default
        value = open(out, "rb").read()
        return value if value.endswith(b"\x00") else value + b"\x00"

    def lf_copy(self, source, name):
        """Copia di lavoro con fine riga LF: script e configurazioni girano nella shell di
        Android anche quando il sorgente è stato salvato su Windows."""
        data = open(source, "rb").read().replace(b"\r\n", b"\n")
        local = os.path.join(self.work, f"lf_{name}")
        with open(local, "wb") as fh:
            fh.write(data)
        return local

    def mode_of(self, img, path, default="0100644"):
        """Modo di un file esistente nella forma attesa da `sif mode` (per esempio 0100600)."""
        match = re.search(r"Mode:\s+0?(\d{3,4})", self.dbg(img, f"stat {path}").stdout)
        return f"0100{match.group(1)[-3:]}" if match else default

    def owner_of(self, img, path):
        """(uid, gid) di un file esistente: in vendor i binari sono di root:shell."""
        match = re.search(r"User:\s+(\d+)\s+Group:\s+(\d+)", self.dbg(img, f"stat {path}").stdout)
        return (int(match.group(1)), int(match.group(2))) if match else (0, 0)

    # ------------------------------------------------------------ fs tools ---
    def fsck(self, img, rebuild_dirs=False):
        """-D obbligatorio dopo rimozioni batch: purga i dirent con inode 0."""
        flags = "-fyD" if rebuild_dirs else "-fy"
        return subprocess.run([self.e2fsck, flags, img], capture_output=True, text=True)

    def shrink(self, img):
        return subprocess.run([self.resize2fs, "-M", img], capture_output=True, text=True)

    def brotli_compress(self, src, dest, quality=9):
        if os.path.exists(dest):
            os.remove(dest)
        return subprocess.run([self.brotli, "-q", str(quality), "-o", dest, src],
                              capture_output=True, text=True, check=True)

    def brotli_decompress(self, src, dest):
        if os.path.exists(dest):
            os.remove(dest)
        return subprocess.run([self.brotli, "-d", "-o", dest, src],
                              capture_output=True, text=True, check=True)

    def describe(self):
        return (f"OS        : {'Windows' if self.windows else sys.platform}\n"
                f"debugfs   : {self.debugfs}\n"
                f"e2fsck    : {self.e2fsck}\n"
                f"resize2fs : {self.resize2fs}\n"
                f"brotli    : {self.brotli}\n"
                f"work      : {self.work}")


if __name__ == "__main__":
    print(Toolchain(os.path.dirname(os.path.abspath(__file__))).describe())
