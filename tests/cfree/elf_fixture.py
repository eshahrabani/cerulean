"""Build a minimal ET_DYN shared object with code, data, and a RELATIVE reloc.

The M4 loader gate uses this instead of a host C toolchain: the image is
assembled byte-for-byte here and loaded by Cerulean's own ELF loader.
"""

from __future__ import annotations

import struct
from pathlib import Path

ADD_OFF = 0x200
GET_OFF = 0x210
INIT_OFF = 0x220
STR_OFF = 0x300
SYM_OFF = 0x400
HASH_OFF = 0x440
DYN_OFF = 0x470
RELA_OFF = 0x510
GOT_OFF = 0x540
DATA_OFF = 0x550
INIT_ARRAY_OFF = 0x558
FILE_SIZE = 0x580


def gnu_hash(name: bytes) -> int:
    value = 5381
    for byte in name:
        value = ((value << 5) + value + byte) & 0xFFFFFFFF
    return value


def build_demo_shared_object(path: Path, gnu: bool = False) -> None:
    image = bytearray(FILE_SIZE)

    # add(i32, i32): mov eax,edi; add eax,esi; ret
    image[ADD_OFF:ADD_OFF + 5] = bytes.fromhex("89f801f0c3")
    # get(): mov rax,[rip+disp]; ret   (GOT slot filled by R_X86_64_RELATIVE)
    disp = GOT_OFF - (GET_OFF + 7)
    image[GET_OFF:GET_OFF + 11] = bytes.fromhex("488b05") + struct.pack("<i", disp) + bytes.fromhex("488b00c3")
    # init(): mov qword ptr [rip+disp], 124; ret
    init_disp = DATA_OFF - (INIT_OFF + 11)
    image[INIT_OFF:INIT_OFF + 12] = bytes.fromhex("48c705") + struct.pack("<i", init_disp) + struct.pack("<I", 124) + b"\xc3"

    image[STR_OFF:STR_OFF + 9] = b"\x00add\x00get\x00"

    # Elf64_Sym: name, info, other, shndx, value, size
    def sym(offset: int, name: int, info: int, shndx: int, value: int, size: int) -> None:
        struct.pack_into("<IBBHQQ", image, offset, name, info, 0, shndx, value, size)

    sym(SYM_OFF, 0, 0, 0, 0, 0)
    sym(SYM_OFF + 24, 1, 0x12, 1, ADD_OFF, 5)
    sym(SYM_OFF + 48, 5, 0x12, 1, GET_OFF, 11)

    if gnu:
        bloom_shift = 5
        chains = [gnu_hash(b"add") & ~1, gnu_hash(b"get") | 1]
        bloom = 0
        for name in (b"add", b"get"):
            value = gnu_hash(name)
            bloom |= 1 << (value % 64)
            bloom |= 1 << ((value >> bloom_shift) % 64)
        struct.pack_into("<IIIIQ", image, HASH_OFF, 1, 1, 1, bloom_shift, bloom)
        struct.pack_into("<I", image, HASH_OFF + 24, 1)  # bucket[0]
        struct.pack_into("<II", image, HASH_OFF + 28, chains[0], chains[1])
        hash_tag = 0x6FFFFEF5
    else:
        # SysV hash: nbucket=1, nchain=3, bucket[0]=1, chains zero.
        struct.pack_into("<IIIIII", image, HASH_OFF, 1, 3, 1, 0, 0, 0)
        hash_tag = 4

    dynamic = [
        (5, STR_OFF),      # DT_STRTAB
        (6, SYM_OFF),      # DT_SYMTAB
        (10, 9),           # DT_STRSZ
        (11, 24),          # DT_SYMENT
        (hash_tag, HASH_OFF),
        (7, RELA_OFF),     # DT_RELA
        (8, 24),           # DT_RELASZ
        (25, INIT_ARRAY_OFF),
        (27, 8),
        (0, 0),
    ]
    dyn_size = len(dynamic) * 16
    for index, (tag, value) in enumerate(dynamic):
        struct.pack_into("<QQ", image, DYN_OFF + index * 16, tag, value)

    # R_X86_64_RELATIVE at GOT_OFF -> DATA_OFF
    struct.pack_into("<QQq", image, RELA_OFF, GOT_OFF, 8, DATA_OFF)
    struct.pack_into("<Q", image, DATA_OFF, 123)
    struct.pack_into("<Q", image, INIT_ARRAY_OFF, INIT_OFF)

    # ELF header
    struct.pack_into(
        "<16sHHIQQQIHHHHHH",
        image,
        0,
        b"\x7fELF\x02\x01\x01" + b"\x00" * 9,
        3,      # ET_DYN
        62,     # EM_X86_64
        1,
        ADD_OFF,
        64,     # e_phoff
        0,
        0,
        64,
        56,
        3,
        0,
        0,
        0,
    )
    # PT_LOAD (RWX, whole image) and PT_DYNAMIC
    struct.pack_into(
        "<IIQQQQQQ", image, 64,
        1, 7, 0, 0, 0, FILE_SIZE, FILE_SIZE, 0x1000,
    )
    struct.pack_into(
        "<IIQQQQQQ", image, 64 + 56,
        2, 6, DYN_OFF, DYN_OFF, DYN_OFF, dyn_size, dyn_size, 8,
    )
    struct.pack_into(
        "<IIQQQQQQ", image, 64 + 112,
        0x6474E551, 6, 0, 0, 0, 0, 0, 16,
    )
    path.write_bytes(image)
