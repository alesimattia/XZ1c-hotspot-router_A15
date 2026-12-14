#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Compila TetherCtl.java in tetherctl.dex, il file che la build della ROM copia in
/system/etc/appliance. Il dex è committato: serve rilanciare questo script solo dopo una modifica
del sorgente. Richiede un JDK 11 o successivo (d8 non gira su Java 8) e d8.jar dei build-tools di
un Android SDK; il codice usa solo classi Java e reflection, quindi non serve android.jar.

Uso:  python TOOLS/tetherctl/build_tetherctl.py [--jdk CARTELLA] [--d8-jar PATH]
"""
import argparse
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCE = os.path.join(HERE, "TetherCtl.java")
OUTPUT = os.path.join(HERE, "tetherctl.dex")
EXE = ".exe" if sys.platform.startswith("win") else ""
MIN_JAVA = 11


def java_major(java):
    """Versione principale di un eseguibile java (8 per 1.8.x), 0 se non leggibile."""
    try:
        text = subprocess.run([java, "-version"], capture_output=True, text=True).stderr
    except OSError:
        return 0
    match = re.search(r'version "(\d+)(?:\.(\d+))?', text)
    if not match:
        return 0
    major = int(match.group(1))
    return int(match.group(2) or 0) if major == 1 else major


def find_jdk(explicit):
    """Cartella di un JDK con javac e java >= MIN_JAVA: esplicita, JAVA_HOME, installazioni note, PATH."""
    homes = [explicit, os.environ.get("JAVA_HOME")]
    homes += sorted(glob.glob(r"C:\Program Files\Java\jdk-*"), reverse=True)
    homes += sorted(glob.glob("/Library/Java/JavaVirtualMachines/*/Contents/Home"), reverse=True)
    javac_on_path = shutil.which("javac")
    if javac_on_path:
        homes.append(os.path.dirname(os.path.dirname(os.path.realpath(javac_on_path))))
    for home in filter(None, homes):
        java = os.path.join(home, "bin", "java" + EXE)
        javac = os.path.join(home, "bin", "javac" + EXE)
        if os.path.isfile(java) and os.path.isfile(javac) and java_major(java) >= MIN_JAVA:
            return home
    return None


def find_d8_jar(explicit):
    """d8.jar esplicito o dei build-tools più recenti dell'SDK (ANDROID_HOME, ANDROID_SDK_ROOT, default)."""
    if explicit and os.path.isfile(explicit):
        return explicit
    roots = [os.environ.get("ANDROID_HOME"), os.environ.get("ANDROID_SDK_ROOT"),
             os.path.join(os.environ.get("LOCALAPPDATA", ""), "Android", "Sdk"),
             os.path.expanduser("~/Library/Android/sdk")]
    for root in filter(None, roots):
        jars = sorted(glob.glob(os.path.join(root, "build-tools", "*", "lib", "d8.jar")), reverse=True)
        if jars:
            return jars[0]
    return None


def run(cmd):
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        sys.exit(f"comando fallito: {' '.join(cmd)}\n{result.stdout}\n{result.stderr}")
    return result


def main():
    parser = argparse.ArgumentParser(description="Compila TetherCtl in dex.")
    parser.add_argument("--jdk", help=f"cartella di un JDK >= {MIN_JAVA}")
    parser.add_argument("--d8-jar", help="percorso di d8.jar")
    args = parser.parse_args()
    jdk, d8_jar = find_jdk(args.jdk), find_d8_jar(args.d8_jar)
    if not jdk or not d8_jar:
        sys.exit(f"strumenti mancanti: JDK>={MIN_JAVA}={jdk} d8.jar={d8_jar}")
    javac = os.path.join(jdk, "bin", "javac" + EXE)
    java = os.path.join(jdk, "bin", "java" + EXE)
    with tempfile.TemporaryDirectory() as work:
        classes = os.path.join(work, "classes")
        out_dir = os.path.join(work, "dex")
        os.makedirs(classes)
        os.makedirs(out_dir)
        run([javac, "--release", "8", "-encoding", "UTF-8", "-d", classes, SOURCE])
        class_files = sorted(glob.glob(os.path.join(classes, "*.class")))
        run([java, "-cp", d8_jar, "com.android.tools.r8.D8", "--release", "--min-api", "30",
             "--output", out_dir] + class_files)
        shutil.copyfile(os.path.join(out_dir, "classes.dex"), OUTPUT)
    print(f"{OUTPUT} ({os.path.getsize(OUTPUT)} byte) da {jdk} e {d8_jar}")


if __name__ == "__main__":
    main()
