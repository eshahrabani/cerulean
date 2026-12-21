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
IFUNC_RES = 0x230
IFUNC_CALL = 0x240
IFUNC_VAL = 0x250
STR_OFF = 0x300
SYM_OFF = 0x400
HASH_OFF = 0x460
DYN_OFF = 0x4A0
RELA_OFF = 0x550
GOT_OFF = 0x1590
DATA_OFF = 0x15A0
INIT_ARRAY_OFF = 0x15A8
IFUNC_GOT_OFF = 0x15B0
FILE_SIZE = 0x15D0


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

    image[STR_OFF:STR_OFF + 20] = b"\x00add\x00get\x00call_ifunc\x00"
    # resolver returns the address of value42; call_ifunc loads the IFUNC GOT.
    resolver_disp = IFUNC_VAL - (IFUNC_RES + 7)
    image[IFUNC_RES:IFUNC_RES + 8] = bytes.fromhex("488d05") + struct.pack("<i", resolver_disp) + b"\xc3"
    call_disp = IFUNC_GOT_OFF - (IFUNC_CALL + 7)
    image[IFUNC_CALL:IFUNC_CALL + 10] = bytes.fromhex("488b05") + struct.pack("<i", call_disp) + bytes.fromhex("ffd0c3")
    image[IFUNC_VAL:IFUNC_VAL + 6] = bytes.fromhex("b82a000000c3")

    # Elf64_Sym: name, info, other, shndx, value, size
    def sym(offset: int, name: int, info: int, shndx: int, value: int, size: int) -> None:
        struct.pack_into("<IBBHQQ", image, offset, name, info, 0, shndx, value, size)

    sym(SYM_OFF, 0, 0, 0, 0, 0)
    sym(SYM_OFF + 24, 1, 0x12, 1, ADD_OFF, 5)
    sym(SYM_OFF + 48, 5, 0x12, 1, GET_OFF, 11)
    sym(SYM_OFF + 72, 9, 0x12, 1, IFUNC_CALL, 10)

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
        struct.pack_into("<IIIIIII", image, HASH_OFF, 1, 4, 1, 0, 0, 0, 0)
        hash_tag = 4

    dynamic = [
        (5, STR_OFF),      # DT_STRTAB
        (6, SYM_OFF),      # DT_SYMTAB
        (10, 20),          # DT_STRSZ
        (11, 24),          # DT_SYMENT
        (hash_tag, HASH_OFF),
        (7, RELA_OFF),     # DT_RELA
        (8, 48),           # DT_RELASZ
        (9, 24),           # DT_RELAENT
        (25, INIT_ARRAY_OFF),
        (27, 8),
        (0, 0),
    ]
    dyn_size = len(dynamic) * 16
    for index, (tag, value) in enumerate(dynamic):
        struct.pack_into("<QQ", image, DYN_OFF + index * 16, tag, value)

    # R_X86_64_RELATIVE at GOT_OFF -> DATA_OFF
    struct.pack_into("<QQq", image, RELA_OFF, GOT_OFF, 8, DATA_OFF)
    struct.pack_into("<QQq", image, RELA_OFF + 24, IFUNC_GOT_OFF, 37, IFUNC_RES)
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
        4,
        0,
        0,
        0,
    )
    # PT_LOAD (RX code/rodata), PT_DYNAMIC, PT_LOAD (RW data), GNU_STACK.
    struct.pack_into(
        "<IIQQQQQQ", image, 64,
        1, 5, 0, 0, 0, 0x1000, 0x1000, 0x1000,
    )
    struct.pack_into(
        "<IIQQQQQQ", image, 64 + 56,
        2, 6, DYN_OFF, DYN_OFF, DYN_OFF, dyn_size, dyn_size, 8,
    )
    struct.pack_into(
        "<IIQQQQQQ", image, 64 + 112,
        1, 6, 0x1000, 0x1000, 0x1000, FILE_SIZE - 0x1000, FILE_SIZE - 0x1000, 0x1000,
    )
    struct.pack_into(
        "<IIQQQQQQ", image, 64 + 168,
        0x6474E551, 6, 0, 0, 0, 0, 0, 16,
    )
    path.write_bytes(image)


def _elf_header(image: bytearray, entry: int, phnum: int, size: int) -> None:
    struct.pack_into(
        "<16sHHIQQQIHHHHHH", image, 0,
        b"\x7fELF\x02\x01\x01" + b"\x00" * 9,
        3, 62, 1, entry, 64, 0, 0, 64, 56, phnum, 0, 0, 0,
    )
    struct.pack_into("<IIQQQQQQ", image, 64, 1, 5, 0, 0, 0, 0x1000, 0x1000, 0x1000)
    struct.pack_into("<IIQQQQQQ", image, 64 + 56, 2, 6, 0, 0, 0, 0, 0, 8)
    struct.pack_into("<IIQQQQQQ", image, 64 + 112, 1, 6, 0x1000, 0x1000, 0x1000, size - 0x1000, size - 0x1000, 0x1000)
    struct.pack_into("<IIQQQQQQ", image, 64 + 168, 0x6474E551, 6, 0, 0, 0, 0, 0, 16)


def build_dependency_objects(dep_path: Path, main_path: Path) -> None:
    # Dependency: constructor writes 88, dep_value() reads it; it also names
    # libceru_main.so as a cyclic dependency so dedup stops the recursion.
    dep = bytearray(0x1530)
    dep_disp = 0x1510 - (0x200 + 7)
    dep_code = bytes.fromhex("488b05") + struct.pack("<i", dep_disp) + b"\xc3"
    dep[0x200:0x200 + len(dep_code)] = dep_code
    init_disp = 0x1510 - (0x210 + 11)
    dep[0x210:0x21C] = bytes.fromhex("48c705") + struct.pack("<i", init_disp) + struct.pack("<I", 88) + b"\xc3"
    dep[0x300:0x31B] = b"\x00dep_value\x00libceru_main.so\x00"
    struct.pack_into("<IBBHQQ", dep, 0x400, 0, 0, 0, 0, 0, 0)
    struct.pack_into("<IBBHQQ", dep, 0x418, 1, 0x12, 0, 1, 0x200, 7)
    # GNU hash only: one bucket, one symbol.
    dep_hash = 5381
    for byte in b"dep_value":
        dep_hash = (dep_hash * 33 + byte) & 0xFFFFFFFF
    bloom = (1 << (dep_hash % 64)) | (1 << ((dep_hash >> 5) % 64))
    struct.pack_into("<IIIIQII", dep, 0x440, 1, 1, 1, 5, bloom, 1, dep_hash | 1)
    for index, (tag, value) in enumerate(((1, 11), (5, 0x300), (6, 0x400), (10, 27), (11, 24), (0x6FFFFEF5, 0x440), (25, 0x1500), (27, 8), (0, 0))):
        struct.pack_into("<QQ", dep, 0x470 + index * 16, tag, value)
    struct.pack_into("<Q", dep, 0x1500, 0x210)
    struct.pack_into("<Q", dep, 0x1510, 77)
    _elf_header(dep, 0x200, 4, 0x1530)
    struct.pack_into("<IIQQQQQQ", dep, 64 + 56, 2, 6, 0x470, 0x470, 0x470, 0x90, 0x90, 8)
    dep_path.write_bytes(dep)

    # Main: call_dep() loads an undefined dep_value GOT entry and calls it.
    main = bytearray(0x1540)
    disp = 0x1520 - (0x200 + 7)
    main_code = bytes.fromhex("488b05") + struct.pack("<i", disp) + bytes.fromhex("ffd0c3")
    main[0x200:0x200 + len(main_code)] = main_code
    main[0x300:0x300 + 35] = b"\x00call_dep\x00dep_value\x00libceru_dep.so\x00"
    struct.pack_into("<IBBHQQ", main, 0x400, 0, 0, 0, 0, 0, 0)
    struct.pack_into("<IBBHQQ", main, 0x418, 1, 0x12, 0, 1, 0x200, 11)
    struct.pack_into("<IBBHQQ", main, 0x430, 10, 0x12, 0, 0, 0, 0)
    struct.pack_into("<IIIIII", main, 0x460, 1, 3, 1, 0, 0, 0)
    struct.pack_into("<QQq", main, 0x500, 0x1520, (2 << 32) | 6, 0)
    dynamic = (
        (5, 0x300), (6, 0x400), (10, 35), (11, 24), (4, 0x460),
        (7, 0x500), (8, 24), (1, 20), (0, 0),
    )
    for index, (tag, value) in enumerate(dynamic):
        struct.pack_into("<QQ", main, 0x470 + index * 16, tag, value)
    _elf_header(main, 0x200, 4, 0x1540)
    struct.pack_into("<IIQQQQQQ", main, 64 + 56, 2, 6, 0x470, 0x470, 0x470, len(dynamic) * 16, len(dynamic) * 16, 8)
    main_path.write_bytes(main)
