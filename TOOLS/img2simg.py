#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Convertitore raw ext4 -> Android sparse image.

Serve perche' img2sdat.py accetta solo immagini sparse (magic 0xED26FF3A),
mentre sdat2img/debugfs producono/modificano un raw ext4.

Ottimizzazione: i run di blocchi interamente a zero diventano chunk FILL(0)
(non finiscono nel .dat), gli altri run diventano chunk RAW.

Uso:  python img2simg.py <raw_in> <sparse_out> [blocksize=4096]
@since 16/07/26 Mattia Alesi
"""
import sys, struct, os

SPARSE_MAGIC = 0xED26FF3A
CH_RAW, CH_FILL, CH_DONTCARE, CH_CRC = 0xCAC1, 0xCAC2, 0xCAC3, 0xCAC4


def main():
    raw = sys.argv[1]
    out = sys.argv[2]
    blk = int(sys.argv[3]) if len(sys.argv) > 3 else 4096

    size = os.path.getsize(raw)
    if size % blk != 0:
        # padding all'ultimo blocco
        pad = blk - (size % blk)
    else:
        pad = 0
    total_blocks = (size + pad) // blk
    zero_blk = b"\x00" * blk

    fin = open(raw, "rb")
    fout = open(out, "wb")
    # header placeholder (riscritto alla fine con total_chunks)
    fout.write(b"\x00" * 28)

    chunks = 0

    def write_raw(buf, nblocks):
        nonlocal chunks
        fout.write(struct.pack("<HHII", CH_RAW, 0, nblocks, 12 + len(buf)))
        fout.write(buf)
        chunks += 1

    def write_fill_zero(nblocks):
        nonlocal chunks
        fout.write(struct.pack("<HHII", CH_FILL, 0, nblocks, 12 + 4))
        fout.write(struct.pack("<I", 0))
        chunks += 1

    # accumulatori di run
    raw_buf = bytearray()
    raw_cnt = 0
    zero_cnt = 0

    def flush_raw():
        nonlocal raw_buf, raw_cnt
        if raw_cnt:
            write_raw(bytes(raw_buf), raw_cnt)
            raw_buf = bytearray()
            raw_cnt = 0

    def flush_zero():
        nonlocal zero_cnt
        if zero_cnt:
            write_fill_zero(zero_cnt)
            zero_cnt = 0

    read = 0
    while read < size:
        b = fin.read(blk)
        if len(b) < blk:
            b = b + b"\x00" * (blk - len(b))
        read += blk
        if b == zero_blk:
            flush_raw()
            zero_cnt += 1
        else:
            flush_zero()
            raw_buf += b
            raw_cnt += 1
    flush_raw()
    flush_zero()

    fin.close()
    # riscrive header
    fout.seek(0)
    fout.write(struct.pack("<I4H4I",
                           SPARSE_MAGIC, 1, 0, 28, 12,
                           blk, total_blocks, chunks, 0))
    fout.close()
    print(f"sparse: {total_blocks} blocchi, {chunks} chunk -> {out}")


if __name__ == "__main__":
    main()
