#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Riduce una tabella delle risorse Android (resources.arsc) a poche lingue. Usato da image_patches.py.

Gli indici non cambiano mai, così ID delle risorse, codice e overlay restano validi:
  - i blocchi di valori (ResTable_type) delle altre lingue spariscono;
  - i testi che nessun valore rimasto usa restano come voci del pool, ma puntano tutti alla stessa
    stringa vuota.
Un blocco di tipo sconosciuto ferma la build: la struttura non sarebbe quella verificata.
"""
import array
import struct

from rom_toolchain import ToolchainError

RES_STRING_POOL = 0x0001
RES_TABLE = 0x0002
RES_TABLE_PACKAGE = 0x0200
RES_TABLE_TYPE = 0x0201
RES_TABLE_TYPE_SPEC = 0x0202
# Pool dei nomi, librerie, risorse sovrapponibili e alias: non contengono testi tradotti
COPIED_CHUNKS = {RES_STRING_POOL, 0x0203, 0x0204, 0x0206}

CHUNK = struct.Struct("<HHI")
POOL_HEADER = struct.Struct("<HHI5I")
POOL_SORTED, POOL_UTF8 = 0x1, 0x100
SPAN_END = 0xFFFFFFFF
TYPE_SPARSE, TYPE_OFFSET16 = 0x1, 0x2
ENTRY_COMPLEX, ENTRY_COMPACT = 0x1, 0x8
VALUE_STRING = 0x03
CONFIG_OFFSET = 20      # ResTable_config nell'intestazione di ResTable_type
LANGUAGE_OFFSET = 8     # language in ResTable_config
TYPES_COUNT_OFFSET = 10  # typesCount in ResTable_typeSpec


def chunks(data, start, end):
    """(tipo, dimensione dell'intestazione, inizio, fine) dei blocchi consecutivi fra start ed end."""
    while start < end:
        kind, header, size = CHUNK.unpack_from(data, start)
        if size < CHUNK.size or start + size > end:
            raise ToolchainError(f"resources.arsc: blocco non valido a {start}")
        yield kind, header, start, start + size
        start += size


def type_language(data, start):
    """Lingua di un blocco ResTable_type: due byte, zero per i valori predefiniti."""
    return bytes(data[start + CONFIG_OFFSET + LANGUAGE_OFFSET:start + CONFIG_OFFSET + LANGUAGE_OFFSET + 2])


def type_entries(data, start, header):
    """(numero della voce, posizione) delle voci presenti in un blocco ResTable_type."""
    flags, count, entries = data[start + 9], *struct.unpack_from("<II", data, start + 12)
    base, table = start + entries, start + header
    if flags & TYPE_SPARSE:
        for i in range(count):
            index, offset = struct.unpack_from("<HH", data, table + 4 * i)
            yield index, base + offset * 4
    else:
        code, missing, unit = ("H", 0xFFFF, 4) if flags & TYPE_OFFSET16 else ("I", 0xFFFFFFFF, 1)
        offsets = array.array(code, data[table:table + count * (2 if code == "H" else 4)])
        for index, offset in enumerate(offsets):
            if offset != missing:
                yield index, base + offset * unit


def entry_values(data, position):
    """(chiave o None, tipo, valore) contenuti in una voce: uno solo, o uno per elemento se è un insieme."""
    size, flags = struct.unpack_from("<HH", data, position)
    if flags & ENTRY_COMPACT:
        yield None, flags >> 8, struct.unpack_from("<I", data, position + 4)[0]
    elif flags & ENTRY_COMPLEX:
        count = struct.unpack_from("<I", data, position + 12)[0]
        for item in range(position + size, position + size + 12 * count, 12):
            yield struct.unpack_from("<I", data, item)[0], data[item + 7], struct.unpack_from("<I", data, item + 8)[0]
    else:
        yield None, data[position + size + 3], struct.unpack_from("<I", data, position + size + 4)[0]


def _string_end(data, position, utf8):
    """Fine di una stringa del pool, terminatore compreso."""
    if utf8:
        position += 2 if data[position] & 0x80 else 1
        length, position = data[position], position + 1
        if length & 0x80:
            length, position = (length & 0x7F) << 8 | data[position], position + 1
        return position + length + 1
    length = struct.unpack_from("<H", data, position)[0]
    position += 2
    if length & 0x8000:
        length, position = (length & 0x7FFF) << 16 | struct.unpack_from("<H", data, position)[0], position + 2
    return position + 2 * length + 2


def _shrink_pool(pool, used):
    """Pool delle stringhe con gli stessi indici, dove le stringhe fuori da used sono vuote."""
    kind, header, size, count, style_count, flags, strings_start, styles_start = POOL_HEADER.unpack_from(pool)
    if flags & POOL_SORTED:
        raise ToolchainError("resources.arsc: pool ordinato, non riducibile")
    utf8 = bool(flags & POOL_UTF8)
    offsets = array.array("I", pool[header:header + 4 * count])
    style_offsets = pool[header + 4 * count:header + 4 * (count + style_count)]
    styles = pool[styles_start:size] if style_count else b""
    # I nomi dei tag degli stili (b, i, a...) sono stringhe dello stesso pool
    position = 0
    while position + 4 <= len(styles):
        name = struct.unpack_from("<I", styles, position)[0]
        if name == SPAN_END:
            position += 4
        else:
            used.add(name)
            position += 12
    strings = bytearray(3 if utf8 else 4)
    moved = {}
    for index, offset in enumerate(offsets):
        if index not in used:
            offsets[index] = 0
            continue
        if offset not in moved:
            start = strings_start + offset
            moved[offset] = len(strings)
            strings += pool[start:_string_end(pool, start, utf8)]
        offsets[index] = moved[offset]
    strings += bytes(-len(strings) % 4)
    new_styles_start = strings_start + len(strings) if style_count else 0
    new_size = strings_start + len(strings) + len(styles)
    return (POOL_HEADER.pack(kind, header, new_size, count, style_count, flags, strings_start, new_styles_start)
            + offsets.tobytes() + style_offsets + bytes(strings) + styles)


def _keep_package(data, start, header, end, languages, used):
    """Blocco di un pacchetto senza i valori delle altre lingue; aggiunge a used i testi rimasti."""
    out, spec_position, kept_types = bytearray(data[start:start + header]), None, 0

    def close_spec():
        if spec_position is not None and struct.unpack_from("<H", out, spec_position + TYPES_COUNT_OFFSET)[0]:
            struct.pack_into("<H", out, spec_position + TYPES_COUNT_OFFSET, kept_types)

    for kind, chunk_header, chunk_start, chunk_end in chunks(data, start + header, end):
        if kind == RES_TABLE_TYPE:
            if type_language(data, chunk_start) not in languages:
                continue
            for _index, position in type_entries(data, chunk_start, chunk_header):
                used.update(value for _key, value_type, value in entry_values(data, position)
                            if value_type == VALUE_STRING)
            kept_types += 1
        elif kind == RES_TABLE_TYPE_SPEC:
            close_spec()
            spec_position, kept_types = len(out), 0
        elif kind not in COPIED_CHUNKS:
            raise ToolchainError(f"resources.arsc: blocco di tipo {kind:#x} non previsto")
        out += data[chunk_start:chunk_end]
    close_spec()
    struct.pack_into("<I", out, 4, len(out))
    return bytes(out)


def keep_languages(data, languages):
    """resources.arsc con i soli valori predefiniti e delle lingue indicate (codici di due lettere)."""
    kind, header, size = CHUNK.unpack_from(data)
    if kind != RES_TABLE or size != len(data):
        raise ToolchainError("resources.arsc: intestazione non valida")
    wanted = {b"\0\0"} | {language.encode("ascii") for language in languages}
    pool, packages, used = None, [], set()
    for kind, chunk_header, start, end in chunks(data, header, size):
        if kind == RES_STRING_POOL and pool is None:
            pool = data[start:end]
        elif kind == RES_TABLE_PACKAGE and pool is not None:
            packages.append(_keep_package(data, start, chunk_header, end, wanted, used))
        else:
            raise ToolchainError(f"resources.arsc: blocco di tipo {kind:#x} fuori posto")
    if not packages:
        raise ToolchainError("resources.arsc: nessun pacchetto")
    body = _shrink_pool(pool, used) + b"".join(packages)
    out = bytearray(data[:header]) + body
    struct.pack_into("<I", out, 4, len(out))
    return bytes(out)
