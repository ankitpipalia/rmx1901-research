# Open questions

These are the questions that were not resolved in this effort. Each entry
states why it matters, the next probe, and the current blocker.

---

## Q1. Which gate rejected the Test A and B0 XBL images?

**Why it matters:** It decides whether the PBL enforces the signed XBL hash
segment, whether SBL1 rejects the image later, or whether the image never
reached the verifier.

**Next probe:** A read-only storage-path probe that records the last
successful stage and the first missing magic, with the stock image as the
control.

**Blocker:** The storage path hangs in UFS from EDL; host-loaded XBL
acceptance is unproven.

---

## Q2. Does the PBL verify the XBL signature on the storage path?

**Why it matters:** If it does, re-hashing the XBL table is insufficient and
the hash-only patching route is closed. If it does not, the rejection is
elsewhere.

**Next probe:** Localize `ctx+0x108`/`ctx+0x120` writers, or instrument the
SMC/auth path after SBL1 starts. Compare a self-consistent re-hash against a
signed stock image.

**Blocker:** The setters are outside the PBL image; no runtime trace of the
storage path was captured.

---

## Q3. Is host-loaded XBL acceptance possible?

**Why it matters:** Path A1 depends on loading a patched XBL from the host,
not from storage.

**Next probe:** Serve a 16-phdr, `0x380000`-byte C.01 XBL with a matching
host sequence and observe whether the PBL reaches the loader dispatch.

**Blocker:** The current host sequence is built around a fixed 22-phdr fake
ELF; the PBL's requests are driven by the served ELF, so a new sequence is
needed. The corrected v13/v15 stage-2 is offline-built but not device-tested;
see [doc 23](23-boot-chain-loader-and-unlock-update.md).

---

## Q4. Which storage API/entry can a PBL payload use?

**Why it matters:** A custom PBL loader that reads XBL from storage, patches
it in DRAM, and jumps to SBL1 would bypass the storage verification path.

**Next probe:** Decode the descriptor/partition fields of the storage read
`0x30F384` and test a read-only load of the XBL partition from the payload.

**Blocker:** The UFS load hangs in EDL; the partition/LUN fields are not
decoded.

---

## Q5. Why does the UFS load hang at `0x32104C`?

**Why it matters:** If the storage stack can be initialized from EDL, the
storage path becomes testable; if not, it is a dead end for this state.

**Next probe:** Read-only register/clock state at the hang, and compare
against a normal boot's storage init.

**Blocker:** No debugger at PBL stage; the payload can only send USB magics.

---

## Q6. Can the CVE-2021-30327 `0x13` finish payload be ported?

**Why it matters:** It is the most direct EL3 code-execution route that is
statically present on the device.

**Next probe:** Build a PBL-accepted payload (the oracle stub already works),
then port the SDM845 finish stages with the RMX1901 fake-stack pointer and
pivot.

**Blocker:** The first ELF attempt was rejected at `END_IMAGE_TX status=0x28`;
the finish-payload layout is not validated.

---

## Q7. Can a PTE store be made visible to the MMU walk?

**Why it matters:** The shadow-remap primitive depends on changing a PTE and
having the walker see it.

**Next probe:** The staged PTE diagnostic (read → store → text store) with a
magic at each step, plus cache maintenance if needed.

**Blocker:** The earlier AP[2] test was ambiguous; no `PBLPTESTART` means the
payload did not run, not that the PTE page is blocked.

---

## Q8. Does the shadow remap actually flip the flag getter and loader hook?

**Why it matters:** It is the core of the stock `segment1` bypass and the
basis for a storage-boot patch.

**Next probe:** Run the `segment1_shadow_test.bin` payload, check the
`PBLSHADOW*` magics, then add the `0x30E0AC`/`0x30FBF8` calls and the flag
effect. Note: `0x30E0AC` is now known to be the loader control-block template
copy, not a storage handler (see [doc 23](23-boot-chain-loader-and-unlock-update.md)).

**Blocker:** Not run; `0x1481F000` is overwritten without save/restore.

---

## Q9. Is CVE-2021-1931 reachable after the token gate?

**Why it matters:** It is a real SD710-listed Fastboot bug; if the parser can
be reached, it is a code-execution primitive in ABL.

**Next probe:** A modified ABL that skips the gate, or a valid token.

**Blocker:** XBL authenticates ABL; a locally patched ABL does not boot.

---

## Q10. Does CVE-2024-31317 apply to C.01?

**Why it matters:** It would give a uid-1000 shell on the main research
build.

**Next probe:** Reproduce the A.05 payload on C.01 in a controlled way, with
a recovery plan for the zygote socket.

**Blocker:** Not tested; C.01 was reserved for the 0041 root and boot-chain
work.

---

## Q11. Can the CVE-2020-0423 race be won with a controlled receiver?

**Why it matters:** It is a fallback root route and a clean binder primitive.

**Next probe:** A receiver that frees the node at a known instant, or a
statistically better harness with `signalfd` pinning and `w->type` detection.

**Blocker:** `addService` is denied to shell, and the context manager is
`EBUSY`/`EACCES`.

---

## Q12. Is there a usable KGSL/Adreno primitive?

**Why it matters:** `/dev/kgsl-3d0` is reachable and the published fix
markers are absent.

**Next probe:** A public or independently derived Adreno-616 primitive, plus
a KASLR/address-recovery strategy.

**Blocker:** No verified 4.9/Adreno-616 chain; firmware behavior unknown.

---

## Q13. Will the vendor respond on Deep Testing / PBL?

**Why it matters:** Coordinated disclosure is the right path for the token
flow and the PBL hash-table behavior.

**Next probe:** Vendor notification with the sanitized findings and a 90-day
window.

**Blocker:** No vendor response yet; details withheld.

---

## Q14. Can the auto-root app survive service teardown and reboot?

**Why it matters:** It is the difference between a research convenience and
a persistent root.

**Next probe:** A user-visible persistent service, or a system-level host.

**Blocker:** Android background restrictions; no bootloader unlock.

---

## Q15. What is the rollback/ARB value?

**Why it matters:** It determines whether A.05/A.20 can be flashed safely and
whether a downgrade is possible.

**Next probe:** Read the ARB value with `sectools`/`secimage` or an equivalent
parser.

**Blocker:** Neither tool was available on the hosts; do not flash older
firmware without it.

**2026-12-09 update — candidate ARB = 1.** The public `arbextract` and
`arbread` readers were checked against the `xbl-dtb` fixtures and agree there
(`ace_xbl_config_a.img` → OEM 3.0 / ARB 0; `k90pm_xbl_config_a.img` → OEM
3.0 / ARB 1). They do **not** match C.01: its `xbl_config` hash segment is
program header 1, flags `0x02200000`, offset `0x1000`, size `0x1a88`, with a
0x28-byte legacy header (hash table at `+0x28`, signature size `0x100`, cert
chain `0x1800`). The `0x02000000`/`+0x40` reader finds no segment, and
`arbextract`'s header scan accepts a false positive and prints garbage.

For legacy MBNv5, the ARB version is not an OEM-metadata field; Qualcomm
documents it as the **upper 32 bits of the leaf certificate `SW_ID`**
(`VERSION(32) || IMAGE_ID(32)`). The C.01 leaves report:

| image | leaf `SW_ID` | VERSION (upper 32) | IMAGE_ID (lower 32) |
|---|---|---|---|
| XBL | `0000000100000000` | `1` | `0x0` |
| `xbl_config` | `0000000100000025` | `1` | `0x25` |
| ABL | `000000010000001c` | `1` | `0x1c` |

**Q15 candidate: ARB = 1.** This is the image version encoded in the legacy
certificate, not a direct QFPROM/RPMB fuse read. The extracted stock OTA
`PCGM00_11_OTA_2130` `xbl_config` also reports `SW_ID 0000000100000025`
(VERSION 1), corroborating the candidate across two stock builds. The actual
fuse value still needs device confirmation, and the modern-layout readers do
not apply. A C.01-specific parser is in
[`tools/analysis/c01_arb.py`](../tools/analysis/c01_arb.py).

---

## Q16. Do the F.01 ABL claims hold?

**Why it matters:** The F.01 report was cited as evidence for an alternative
Fastboot path.

**Next probe:** Obtain the F.01 ABL and compare PE layout, token call graph,
RSA key tables, and `0x50` propagation against C.01.

**Blocker:** The F.01 artifact was not available; its RVAs are not
transferable to C.01.

---

## Q17. Can the VIP predicate be forced off from the payload?

**Why it matters:** It would skip the allow-list, range check, and digest
check together.

**Next probe:** A read-only probe of the SCM return path, then a controlled
test of the predicate.

**Blocker:** VIP is already off on this unit, so the motivation is low; a
different unit may differ.

---

## Q18. Does the corrected v13/v15 stage-2 reach XBL_SEC on the device?

**Why it matters:** The PBL loader-verifier “blocker” was an emulator stub
artifact; the corrected stage-2 sets the two handoff slots and the corrected
carrier patches the SBL1 auth paths. If it reaches XBL_SEC, the boot chain is
in a position to run the modified ABL.

**Offline update (2026-12-09):** the PBL dispatcher overwrites `state+0x40`
from the loader control block; the patched v15 re-asserts `0x14844FD8`, and a
logic-level handoff test with the Sahara/USB transport, UFS storage and
`0x30BC4C` stubbed now reaches XBL_SEC with `shared+0x20 = 0x14844FD8`; the
post-loader `0x30DE40` checks run for real. An unstubbed `0x30BC4C` reaches
its `pbl_auth.c` check at `0x30BFC4` and fails there (status `0xA0110`)
without the device’s XBL_SEC auth/QFPROM state. XBL_SEC entry is observed,
but its `ERET` at `0x1469C13C` is not: the helper `0x146A0868` reads a
2-byte QFPROM row at `0x791000` for the `0x1469DB64` check, and fake data
(including stock certificate SHA-256/public-key candidates) reaches the
`0x1469DB10` panic. The 2-byte row is a device-specific fuse/OTP value. The
unpatched build produces `shared+0x20 = 0`. This resolves the handoff-target
logic, not the hardware question; the device probe below is still required.

**Next probe:** Cold EDL serve of `segment1_v15_boot.bin` plus the
`unlock_force` carrier; capture the post-`DONE` state; read the staged
destination range back byte-for-byte (D1), then run a non-writing marker gate
before any unlock write.

**Blocker:** Device testing is not authorized in this offline phase. The last
serves (v9/v10) used the old EL model and returned to EDL; each further attempt
needs a fresh cold EDL entry after the PBL USB wedge.

---

## Q19. Is the C.01 PBL vulnerable to CVE-2021-30327 (“katana”)?

**Why it matters:** The public Sahara `0x13` reset bug gives PBL EL3
execution and would bypass the `pbl_auth.c` failure at `0x30BFC4`. The CVE
product list includes SDM710/SDM712; the public PoC is SDM845-only.

**Offline update (2026-12-09):** the C.01 PBL recursion is present and was
emulated: `0x13 → 0x308E28 → 0x307FD8` (frame `0x20`) → `0x308DF8` (frame
`0x40`), i.e. `0x60` per reset. The stack top is `0x1480FBB0`; 128 resets
exhaust the `0x3000` stack, and 201 loop entries reach `SP=0x1480B0B0`.
The `0x1480B420` image pointer sits at SP after about 191 resets; the
public katana count of 175 is SDM845-specific. This confirms the
vulnerability condition, not a working exploit. The existing 710 finish
block (`segment2` + `segment3`, 0x798 bytes) validates against the C.01
PBL targets; the remaining work is the reset landing alignment and host
sequence.

**Next probe:** Port the public katana finish payload to the C.01 PBL’s
stack/global layout, comparing the `0x1480B420` image pointer and the
`0x1480B498` fake-stack region with the SDM845 payload.

**Blocker:** No public SDM710 port; device testing is not authorized.

---

## How to use this list

Pick a question only if you have:

1. the matching build and a recovery path;
2. a read-only probe that distinguishes “payload did not run” from “primitive
   blocked”;
3. a control run with the stock image;
4. a stop condition.

The [METHODOLOGY](METHODOLOGY.md) page describes the discipline.
