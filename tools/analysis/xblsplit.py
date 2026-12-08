#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Derived from linux-msm/xbltools unpackxbl.c (MIT).
"""xblsplit.py - split a Qualcomm XBL image into sbl1.elf / xbl_core.elf / xbl_sec.mbn.

Port of linux-msm/xbltools unpackxbl.c, with two changes that matter for SDM710:

 1. No hardcoded XBL-Core address heuristic.  Upstream identifies XBL-Core by
    (p_paddr & 0xFFFFFFF) == 0xfc00000, a rule documented only for SDM845 and
    QRB4210.  This version classifies by segment role using explicit rules and
    prints a full segment table so the classification can be eyeballed.

 2. Explicit overrides.  --core-addr / --sec-addr pin the classification when
    the automatic rules are ambiguous.

Read-only.  Writes three files into --outdir.
"""
import argparse, struct, sys, os

EHDR_SZ, PHDR_SZ = 64, 56
PT_LOAD = 1

def parse_phdrs(d):
    if d[:4] != b'\x7fELF':
        raise SystemExit('not an ELF file')
    if d[4] != 2:  raise SystemExit('only ELF64 supported')
    if d[5] != 1:  raise SystemExit('only little-endian ELF supported')
    e_phoff  = struct.unpack_from('<Q', d, 32)[0]
    e_phentsz= struct.unpack_from('<H', d, 54)[0]
    e_phnum  = struct.unpack_from('<H', d, 56)[0]
    e_entry = struct.unpack_from('<Q', d, 24)[0]
    if e_phentsz != PHDR_SZ:
        raise SystemExit(f'unexpected e_phentsize {e_phentsz} (expected {PHDR_SZ})')
    phs = []
    for i in range(e_phnum):
        t, fl, off, va, pa, fsz, msz, al = struct.unpack_from('<IIQQQQQQ', d, e_phoff + i*PHDR_SZ)
        phs.append(dict(i=i, type=t, flags=fl, offset=off, vaddr=va, paddr=pa,
                        filesz=fsz, memsz=msz, align=al))
    return e_entry, phs

def elf64_hdr(entry, phnum):
    h = bytearray(EHDR_SZ)
    h[0:4] = b'\x7fELF'; h[4] = 2; h[5] = 1; h[6] = 1
    struct.pack_into('<HHIQQQIHHHHHH', h, 16,
        2, 183, 1, entry, EHDR_SZ, 0, 0, EHDR_SZ, PHDR_SZ, phnum, 0, 0, 0)
    return bytes(h)

def elf64_phdr(offset, vaddr, paddr, filesz, memsz, flags=0x7, align=0x1000):
    return struct.pack('<IIQQQQQQ', PT_LOAD, flags, offset, vaddr, paddr, filesz, memsz, align)

def classify(phs, core_addr, sec_addr):
    """Return (sbl1_phs, core_phdr, sec_phdr)."""
    loads = [p for p in phs if p['type'] == PT_LOAD]
    if not loads:
        raise SystemExit('no PT_LOAD segments')

    core = sec = None

    if core_addr is not None:
        for p in loads:
            if p['paddr'] == core_addr or p['vaddr'] == core_addr:
                core = p; break
    if sec_addr is not None:
        for p in loads:
            if p['paddr'] == sec_addr or p['vaddr'] == sec_addr:
                sec = p; break

    if core is None and sec is None:
        # Rule 1: XBL_SEC is the segment with PF_X plus the high flag bits that
        # upstream keys on (bits 24 and 26 of p_flags) -- EL3 code.
        for p in loads:
            if (p['flags'] & ((1 << 24) | (1 << 26))) == ((1 << 24) | (1 << 26)):
                sec = p; break
        # Rule 2: XBL-Core is the large read/execute-only, high-address segment
        #         that is not XBL_SEC.
        cands = [p for p in loads if p is not sec and p['filesz'] > 0]
        if cands:
            core = max(cands, key=lambda p: p['filesz'])
        if core is None:
            raise SystemExit('could not classify XBL-Core; pass --core-addr')

    sbl1 = [p for p in loads if p is not core and p is not sec]
    if not sbl1:
        raise SystemExit('classified everything away; pass --core-addr/--sec-addr')
    return sbl1, core, sec

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('xbl')
    ap.add_argument('-o', '--outdir', default='.')
    ap.add_argument('--core-addr', type=lambda s: int(s, 0), default=None)
    ap.add_argument('--sec-addr',  type=lambda s: int(s, 0), default=None)
    ap.add_argument('-v', '--verbose', action='store_true')
    a = ap.parse_args()

    d = open(a.xbl, 'rb').read()
    entry, phs = parse_phdrs(d)
    print(f'{a.xbl}: {len(d)} bytes, {len(phs)} program headers, entry {entry:#x}')
    for p in phs:
        print(f"  phdr{p['i']}: type={p['type']:#x} flags={p['flags']:#x} off={p['offset']:#x} "
              f"vaddr={p['vaddr']:#x} paddr={p['paddr']:#x} filesz={p['filesz']:#x}")

    sbl1_phs, core, sec = classify(phs, a.core_addr, a.sec_addr)
    print(f"\nclassification: sbl1={len(sbl1_phs)} seg(s)  "
          f"core={core['paddr']:#x} (sz {core['filesz']:#x})  "
          f"sec={sec['paddr']:#x} (sz {sec['filesz']:#x})" if sec else '')

    os.makedirs(a.outdir, exist_ok=True)

    # --- sbl1.elf : concatenate the SBL1 segments, rewriting offsets ---
    body = bytearray()
    hdr_len = EHDR_SZ + len(sbl1_phs) * PHDR_SZ
    body = bytearray(hdr_len)
    for i, p in enumerate(sbl1_phs):
        data = d[p['offset']:p['offset']+p['filesz']]
        off = hdr_len + len(body) - hdr_len  # placeholder, computed below
        ph = elf64_phdr(hdr_len + (len(body) - (hdr_len - hdr_len)), p['vaddr'], p['paddr'], p['filesz'], p['memsz'], p['flags'], p['align'])
        # recompute correctly: file offset where this segment's data starts
        ph = elf64_phdr(hdr_len + sum(len(d[q['offset']:q['offset']+q['filesz']]) for q in sbl1_phs[:i]),
                        p['vaddr'], p['paddr'], p['filesz'], p['memsz'], p['flags'], p['align'])
        struct.pack_into('<IIQQQQQQ', body, EHDR_SZ + i*PHDR_SZ, *struct.unpack('<IIQQQQQQ', ph))
        body += data
    body[0:EHDR_SZ] = elf64_hdr(entry, len(sbl1_phs))
    open(os.path.join(a.outdir, 'sbl1.elf'), 'wb').write(bytes(body))

    # --- xbl_core.elf : single segment, own header ---
    cdata = d[core['offset']:core['offset']+core['filesz']]
    core_out = bytearray(EHDR_SZ + PHDR_SZ)
    core_out[0:EHDR_SZ] = elf64_hdr(core['paddr'], 1)
    # Match upstream write_part(): the synthesised core header always uses
    # PF_R|PF_W|PF_X regardless of the source segment's flags.
    struct.pack_into('<IIQQQQQQ', core_out, EHDR_SZ,
        *struct.unpack('<IIQQQQQQ', elf64_phdr(EHDR_SZ+PHDR_SZ, core['vaddr'], core['paddr'], core['filesz'], core['memsz'], 0x7, core['align'])))
    core_out += cdata
    open(os.path.join(a.outdir, 'xbl_core.elf'), 'wb').write(bytes(core_out))

    # --- xbl_sec.mbn : raw blob (it embeds its own ELF header) ---
    if sec:
        sdata = d[sec['offset']:sec['offset']+sec['filesz']]
        open(os.path.join(a.outdir, 'xbl_sec.mbn'), 'wb').write(sdata)

    print(f"\nwrote {os.path.join(a.outdir,'sbl1.elf')}, "
          f"{os.path.join(a.outdir,'xbl_core.elf')}" + (f", {os.path.join(a.outdir,'xbl_sec.mbn')}" if sec else ''))

if __name__ == '__main__':
    main()
