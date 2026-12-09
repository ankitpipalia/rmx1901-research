# Changelog

## 2026-12-09 — boot-chain loader and unlock correction

- Added [doc 23](docs/23-boot-chain-loader-and-unlock-update.md): the PBL
  loader control block is a ROM template copied by `0x30E0AC`, not missing
  state; the verifier succeeds when `[0x14810000+4] == 0`, and the earlier
  nonzero reading was inverted.
- Recorded the corrected XBL_SEC two-slot handoff model (v13/v15) and the
  fact that it has not been device-served.
- Corrected the headless unlock analysis: `0x1A28` is after
  `LoadImageAndAuth`/`VBSendMilestone`; the corrected build hooks `0x19A0`
  and patches the `0x57C0` rollback gate.
- Added the 2026-12-09 public source sweep, including the device-verified
  UniXNU-rmx1901 U-Boot/UEFI port and the ABL container facts.
- Fixed the repeat-boot wipe-BCB rewrite in the ABL writer: both
  already-set branches (`0x25DDC` normal, `0x25E30` critical) now return
  through a stub instead of rewriting `recovery\n--format_data\n`; a Unicorn
  harness covers all four normal/critical × already/first paths, confirming
  the already paths skip persist/recovery while the first paths still reach
  the one-time persist/`0x1C378`/recovery path. The first unlock is still
  destructive.
- Fixed the v15 handoff target: the PBL dispatcher can overwrite
  `state+0x40` from the loader control block, so the phase now re-asserts
  `0x14844FD8` before rebuilding the XBL_SEC shared block. The patched
  stage-2 is `3913ebc2…`; a logic-level handoff test reaches XBL_SEC with
  `shared+0x20 = 0x14844FD8`, while the unpatched backup produces 0.
- Parsed the XBL/xbl_config certificate area: it is an OPPO attestation
  chain. For legacy MBNv5, the ARB version is the upper 32 bits of the leaf
  `SW_ID`; C.01 reports version `1` for XBL/xbl_config/ABL, so Q15 has a
  candidate ARB = 1 (QFPROM/RPMB fuse confirmation pending). Added
  `tools/analysis/c01_arb.py`.
- Established the offline XBL_SEC limit: entry is reached, but the `ERET`
  is not observable; faking the early QFPROM read at `0x146A08E0` leads to a panic
  at `0x1469DB10` after a `0x55AA`/`0xFFF` integrity check. The helper `0x146A0868` reads a 2-byte QFPROM row at `0x791000` for the
  `0x1469DB64` check; stock cert hashes fail, so the row is device-specific.
- Emulated the C.01 PBL `0x13` recursion: `0x60` of stack per reset, 128
  resets exhaust the `0x3000` stack, and 201 loop entries reach
  `SP=0x1480B0B0`. This confirms the CVE-2021-30327 condition, not a working
  exploit.
- Updated the README, index, verified-results, open-questions, experiment
  matrix and timeline. The bootloader remains locked; no unlock is claimed.

## 2026-11-13 — initial public research record

- Published the sanitized 22-workstream research record for the Realme X
  `RMX1901EX` (SDM710).
- Added the CVE-2020-0041 C.01 runtime-root write-up, including the
  device-specific `mm->pgd`, `task_struct::stack`, and `oppo_root_check`
  details.
- Added the CVE-2024-31317 A.05 uid-1000 write-up and its scope limits.
- Added the CVE-2020-0423 negative-result and KASAN-lab record.
- Added the PBL programmer-auth, execution-oracle, and boot-context probe
  write-ups.
- Added the XBL/ABL authentication analysis and the failed Test A / B0
  boot experiments.
- Added the Firehose/VIP authorization audit and the readback/restore
  procedure.
- Added the CVE-2021-1931 audit, the Deep Testing protocol summary, and the
  OPPO K3 cross-flash recovery case study.
- Added offline analysis and validation tools with synthetic-fixture unit
  tests.
- Added sanitized evidence excerpts and SHA-256 hashes of withheld
  artifacts.

## Scope notes for this release

- The bootloader remains locked; no unlock is claimed.
- GhostLock details are withheld pending disclosure.
- Deep Testing endpoints, key arrays, and token bytes are withheld pending
  vendor review.
- K3 NV/IMEI repair values and procedures are withheld.
- Firmware, OTA packages, APKs, signed programmers, boot-chain images, and
  device backups are not published.
