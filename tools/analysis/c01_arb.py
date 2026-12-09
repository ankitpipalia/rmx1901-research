#!/usr/bin/env python3
"""Read the legacy MBNv5 ARB candidate from a C.01 Qualcomm image.

C.01 `xbl_config.img` is ELF64 with the hash segment in program header 1
(`p_flags=0x02200000`, file offset 0x1000, size 0x1a88). The legacy 0x28-byte
hash header stores the hash-table size at +0x14, the attestation-signature
size at +0x1c, and the certificate-chain size at +0x24. The first DER cert is
the leaf; its subject OU=01 value is `VERSION(32) || IMAGE_ID(32)`, and the
upper 32 bits are the legacy anti-rollback version.

This is the v5 equivalent of the modern OEM-metadata ARB field. It reports a
candidate; the QFPROM/RPMB enforcement value still needs device confirmation.
"""

import argparse
import json
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

HASH_HEADER = 0x28
DEFAULT_SEG = 0x1000


def find_hash_segment(data: bytes) -> int:
    if data[:4] == b"\x7fELF" and data[4] == 2:
        e_phoff = struct.unpack_from("<Q", data, 0x20)[0]
        e_phentsize, e_phnum = struct.unpack_from("<HH", data, 0x36)
        for i in range(e_phnum):
            off = e_phoff + i * e_phentsize
            p_type, p_flags = struct.unpack_from("<II", data, off)
            p_offset, p_vaddr, p_paddr, p_filesz, p_memsz, p_align = \
                struct.unpack_from("<QQQQQQ", data, off + 8)
            if (p_flags & 0x0F000000) == 0x02000000 and p_filesz:
                return p_offset
    # C.01 XBL/xbl_config legacy placement
    if len(data) >= DEFAULT_SEG + HASH_HEADER:
        body, table, _s1, sig, _s2, cert = struct.unpack_from(
            "<IIIIII", data, DEFAULT_SEG + 0x10)
        if body and table and sig and cert and table % 32 == 0:
            return DEFAULT_SEG
    raise ValueError("no hash segment found")


def first_der(data: bytes) -> bytes:
    if len(data) < 4 or data[0] != 0x30:
        raise ValueError("certificate area does not start with DER SEQUENCE")
    if data[1] & 0x80:
        n = data[1] & 0x7F
        length = int.from_bytes(data[2:2 + n], "big")
        start = 2 + n
    else:
        length = data[1]
        start = 2
    end = start + length
    if end > len(data):
        raise ValueError("truncated DER certificate")
    return data[:end]


def read_subject(cert: bytes) -> str:
    with tempfile.NamedTemporaryFile(suffix=".der") as f:
        f.write(cert)
        f.flush()
        out = subprocess.run(
            ["openssl", "x509", "-inform", "DER", "-in", f.name,
             "-noout", "-subject"],
            check=True, capture_output=True, text=True).stdout
    return out.strip()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("image", help="C.01 xbl_config.img (or XBL image)")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    data = Path(args.image).read_bytes()
    seg = find_hash_segment(data)
    body, table, _s1, sig, _s2, cert_size = struct.unpack_from(
        "<IIIIII", data, seg + 0x10)
    cert_off = seg + HASH_HEADER + table + sig
    cert_area = data[cert_off:cert_off + cert_size]
    leaf = first_der(cert_area)
    subject = read_subject(leaf)
    m = re.search(r"OU=01 ([0-9A-Fa-f]{16}) SW_ID", subject)
    if not m:
        print("no OU=01 SW_ID in leaf subject", file=sys.stderr)
        print(subject, file=sys.stderr)
        return 1
    sw_id = int(m.group(1), 16)
    version = sw_id >> 32
    image_id = sw_id & 0xFFFFFFFF
    result = {
        "image": str(args.image),
        "hash_segment": hex(seg),
        "cert_offset": hex(cert_off),
        "sw_id": f"{sw_id:016x}",
        "arb_version_upper32": version,
        "image_id_lower32": image_id,
        "subject": subject,
    }
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"image:        {args.image}")
        print(f"hash segment: {seg:#x}")
        print(f"leaf cert:    {cert_off:#x} ({len(leaf)} bytes)")
        print(f"SW_ID:        {sw_id:016x}  (VERSION={version}, IMAGE_ID={image_id:#x})")
        print(f"ARB candidate (upper 32 bits): {version}")
        print("note: legacy MBNv5 cert field; QFPROM/RPMB enforcement still needs device confirmation")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
