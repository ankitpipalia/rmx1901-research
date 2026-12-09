# Boot-chain loader and unlock update — 2026-12-09

**Status: the bootloader is still locked. No unlock is claimed.** This page
records the post-publication boot-chain work and corrects three earlier
readings. It is static analysis plus Unicorn emulation; no new device run was
made for this update. The last boot-chain device runs were the v9/v10 serves on
2026-11-22; the corrected v13/v15 chain has **not** been served.

---

## 1. PBL loader control block — corrected

The earlier record treated the loader verifier as blocked by PBL state at
`0x14810000` that the stage-2 never writes. The binary shows otherwise.

PBL handler `0x30E0AC` is a pure memory initialiser, not storage bring-up:

```
0x30E0AC  memcpy(0x14810000, 0x327D80, 0x130)   ; control-block template
0x30E0D4  memset(0x14810130, 0, 0x1560)
0x30E0EC  memset(0x14811690, 0, 0x4000)         ; trampoline, already executed
0x30E104  memcpy(0x1480B000, 0x327C00, 0x180)
0x30E120  memset(0x1480B180, 0, 0x1310)         ; descriptor region
```

The template at ROM `0x327D80` already contains the pointers the verifier
requires (`+0x08 → 0x14810030`, `+0x18 → 0x14810058`,
`+0x20 → 0x148100F8`, `+0x38 → 0x14810BF0`, plus PBL function pointers at
`+0x60…+0x128`).

The verifier itself is `0x307FD8 → 0x308BD4`. `0x308BD4` returns 1 only when
the control-block structure is fully populated and `[[+8]+4] == 1`; on success
it writes `[+4] = 0`, on failure `0x24`. `0x307FD8` succeeds iff
`[0x14810000+4] == 0`. The earlier statement that `+4` must be nonzero was
**inverted**.

Emulating the real `0x30E0AC` (with the measured boot context re-applied after
its descriptor zeroing) gives:

```
loader verifier: 1 (pass)
stop: loader-verifier PASS; protocol/hardware wait at 0x314F08
```

The previous "control-block blocker" was therefore an emulator stub artifact:
the chain emulator had included `0x30E0AC` in its hardware-stub set. With the
real handler, the verifier passes and the run stops at the PBL
protocol/hardware wait, not at the verifier.

**Confidence:** derived from static analysis and emulation; the full handoff is
not device-proven.

---

## 2. XBL_SEC handoff

The XBL image contains a nested ELF at VA `0x14699000` — **XBL_SEC** — with
entry `0x1469C000`. It is the vendor's EL3 stage and performs the real EL3→EL1
transition (`SCR_EL3`, `HCR_EL2.RW`, `ELR_EL3`, `SPSR_EL3`, `ERET`). SBL1 then
runs at EL1 and reaches the monitor through the SMC trampoline at
`0x146AE000`.

The corrected stage-2 (v13/v14/v15) sets the two handoff slots:

- `state+0xB8 = 1` selects the alternate slot pair;
- `state+0x1D8 = 0x1469C000` is the PBL's EL3 jump target;
- `state+0x40` is the SBL1 dispatcher `0x14844FD8` (XBL_SEC's EL1 target).

A new offline check found that the dispatcher path at `0x30B4A8` overwrites
`state+0x40` from the loader control block's `+0x60`, which no PBL writer
visibly initializes. `0x311290` copies `state+0x40` to `shared+0x20`, which
XBL_SEC uses as its EL1 `ERET` target, so that overwrite could hand off with
a zero target. The v15 phase now re-asserts `state+0x40 = 0x14844FD8` at
`0x149FF21C` before rebuilding the shared block. A logic-level test with the
Sahara/USB transport, UFS storage and XBL_SEC descriptor builder stubbed shows
`shared+0x20 = 0x14844FD8` and XBL_SEC entry for the patched stage-2
(`3913ebc2…`); the post-loader `0x30DE40` checks run for real, and the
unpatched backup (`e7e97c37…`) produces `shared+0x20 = 0`. The descriptor
builder `0x30BC4C` is stubbed because an unstubbed run reaches its
`pbl_auth.c` check at `0x30BFC4` and fails there (status `0xA0110`) without
the device’s XBL_SEC auth/QFPROM state.

XBL_SEC entry is observed, but its `ERET` at `0x1469C13C` is not. The helper
`0x146A0868` reads a 2-byte QFPROM row at `0x791000` into `0x1469BFE0` for
the `0x1469DB64` check; fake data and stock certificate SHA-256/public-key
candidates all reach the `0x1469DB10` panic. The 2-byte row is a
device-specific fuse/OTP value, so the handoff test stops at XBL_SEC entry.

This is also a regression of the earlier V8 forced-entry build: V8 wrote the
served entry into `state+0x40` but handed off to SBL1 at EL3, which crashed.
The v15 patch restores the re-assertion in the XBL_SEC form instead of jumping
straight to SBL1.

This model explains the earlier failed serves: every v9/v10 payload jumped
straight to SBL1 at EL3, where C.01's entry is a literal `b .`. The corrected
v13/v15 chain was built but not served; the device is still locked.

**Confidence:** derived from the binaries and instruction-level tracing;
device execution of v13/v15 is unverified. The handoff test is logic-level,
not hardware.

---

## 3. ABL unlock write and the Keymaster milestone — corrected

The ABL's normal-boot flow calls `LoadImageAndAuth` immediately before
`BootLinux`:

```
0x19A0  bl 0x57D0          ; LoadImageAndAuth
0x19A4  cbz x0, 0x1A24
0x1A24  add x0, sp, #8
0x1A28  bl BootLinux 0x12918
```

`0x57D0` contains `"Sending Milestone Call"` and invokes the milestone at
`0x6610`. Upstream `avb/VerifiedBoot.c` (`LA.UM.9.1.1.c25`) confirms
`VBSendMilestone` is at the **end** of `LoadImageAndAuth`. After the milestone,
the Keymaster TA refuses device-state writes — the same `-0xF` already
measured from userspace.

Therefore an auto-unlock write at `0x1A28` (`bl BootLinux`) is
**post-milestone** and expected to be refused. The corrected headless build
hooks the `bl 0x57D0` call at `0x19A0` instead: it saves `x0`/`x30`, calls the
device-state writer `0x25D50(0, 1)`, restores them, and tail-calls `0x57D0`;
the hooked `bl` sets `x30 = 0x19A4`, so `0x57D0` returns to the stock
continuation.

A second gate was also missing: the direct call skips the `0x374C8` fastboot
handler, but the writer's downstream `0x1C378` still calls the unlock-allowed
helper `0x57C0`. In the locked stock build it returns 2; `0x25D50` can then
reach its rollback path at `0x25F84` and clear `is_unlocked` again. The
corrected build patches `0x57C0` to `mov w0,#3`, exactly as the fastboot
`unlock_force` variant does.

A repeat-boot defect also had to be fixed. `0x25D50`'s already-set branches
(`0x25DDC` normal, `0x25E30` critical) originally fell into `0x25E74`, which
writes `recovery\n--format_data\n`. Calling the writer on every normal boot
would therefore set the wipe BCB every boot. Both branches are now redirected
to a two-instruction stub (`mov x20,xzr; b 0x26014`) that returns success
through the writer epilogue; a first normal/critical unlock still takes the
store/persist/recovery path once.

The first unlock is destructive. The writer also sets the
`recovery\n--format_data\n` BCB, so the next boot is expected to wipe
userdata, exactly as with the stock `fastboot flashing unlock`. The
repeat-boot stub only prevents re-setting that message after the device is
already unlocked.

A Unicorn harness runs the real `0x25D50` across all four normal/critical ×
already/first combinations with the allocator/persistence calls stubbed. The
already paths execute only the allocator and writer epilogue, return 0, and
none of `0x1BAE0`, `0x1C378`, `0x25EE8` or the `0x25F84` rollback runs. The
first paths follow allocator → persist → `0x1C378` → the `0x25EE8` recovery
label, confirming the one-time write is still taken.

Unicorn verification of the corrected build:

```
writer called once with (w0=0,w1=1)
x0 restored; x30 == 0x19a4; SP balanced
stock control image: writer NOT called
```

**Confidence:** derived from static analysis and emulation; the persistent
device write (A8) remains unverified.

---

## 4. Device-test gates

The corrected chain is ready for a device test but has not been served. The
gates, in order, are:

1. cold EDL entry and a 100 % stage of the v15 payload + carrier;
2. a byte-for-byte read-back of the staged destination range before `DONE`;
3. a non-writing marker proving the modified `LinuxLoader.efi` executed;
4. only then an unlock write, followed by a cold boot and a persistence check.

The last device runs (v9/v10) returned to EDL and left the PBL USB wedged;
each further attempt needs a fresh cold EDL entry. No partition, GPT, RPMB or
`devinfo` write was made in this update.

---

## 5. Public research update

Browser research on 2026-12-09 found one active, device-verified RMX1901
project:

- [`SevenStar77777/UniXNU-rmx1901`](https://github.com/SevenStar77777/UniXNU-rmx1901)
  — U-Boot/UEFI bring-up for the realme X. Its `BRINGUP.md` and
  `docs/bringup/abl-dtb.md` record the ABL boot-container behaviour from real
  hardware: `gzip(payload) + vendor DTB table`, `text_offset = 0`, vendor
  `os_version`/15-DTB table, no `fastboot boot`, and the `misc` BCB "ABL
  protection" (`fastboot erase misc` clears it). Device-verified partitions:
  `boot` LBA `0xC506` (64 MiB), `vm-system` LBA `0x2D08` (128 MiB),
  `userdata` LBA `0x163908`.

The repo proves custom boot images run on RMX1901, but it does **not**
document how the bootloader was unlocked; its flashing path assumes a unit
that already accepts custom images. It is a corroborating lead for the ABL
layout/device test, not a bypass. In particular, its `fastboot flash` and
`fastboot erase misc` steps assume an unlocked or patched ABL; on a locked
unit those commands may be rejected. The `misc` BCB protection is still worth
adding to the recovery checklist, but clear it through an authorized path and
verify the lock-state gating before relying on it.

The official Deep Testing route remains closed for RMX1901 (`-1002`), and no
current public unlock method appeared.

---

## ARB/Q15 candidate

For legacy MBNv5 images, the anti-rollback version is the upper 32 bits of
the leaf certificate `SW_ID` (`VERSION(32) || IMAGE_ID(32)`), not an
OEM-metadata field. The C.01 leaves report `VERSION=1` for XBL, `xbl_config`
and ABL (`SW_ID` `0000000100000000`, `0000000100000025`,
`000000010000001c`). The extracted stock OTA `PCGM00_11_OTA_2130`
`xbl_config` also reports `0000000100000025` / VERSION 1, corroborating the
candidate across two stock builds. That makes **ARB = 1** the candidate
value; the QFPROM/RPMB fuse that enforces it still needs device
confirmation. The parser is
[`tools/analysis/c01_arb.py`](../tools/analysis/c01_arb.py).

## What is not claimed

- No bootloader unlock, no `fastboot flashing unlock`, no orange state.
- No persistent root or Magisk.
- No arbitrary code execution at EL3.
- No device validation of the corrected v13/v15 or auto-unlock chain.
- No vendor token, signing key, or engineering ABL.
- No claim that the UniXNU repository provides an unlock.

The previous record's Android, recovery and vendor findings are unchanged;
see [VERIFIED-RESULTS](VERIFIED-RESULTS.md) and
[OPEN-QUESTIONS](OPEN-QUESTIONS.md).
