#!/bin/bash
# Entry point macOS per la build della ROM appliance-hotspot lilac.
# Verifica le dipendenze Homebrew e passa tutto a rom_build.py (logica condivisa
# con Windows). Equivalente Windows: TOOLS\build-rom.cmd
#
# Uso:
#   bash TOOLS/build-rom.sh <ota-sorgente.zip> [opzioni di rom_build.py]
#   bash TOOLS/build-rom.sh --repack-only
#   bash TOOLS/build-rom.sh <ota.zip> --boot <boot.img> --work <cartella esterna>
#
# @since 26/07/26 Mattia Alesi
set -e
TOOLS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

fail() { echo "ERRORE: $1" >&2; exit 1; }

command -v python3 >/dev/null || fail "python3 non trovato"
command -v brotli  >/dev/null || fail "brotli non trovato -> brew install brotli"
[ -x /opt/homebrew/opt/e2fsprogs/sbin/debugfs ] || \
  command -v debugfs >/dev/null || fail "e2fsprogs non trovato -> brew install e2fsprogs"

# e2fsprogs Homebrew non e' nel PATH di default (keg-only): non serve, i percorsi
# assoluti li risolve rom_toolchain.py.
exec python3 "$TOOLS/rom_build.py" "$@"
