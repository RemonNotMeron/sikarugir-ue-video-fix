#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Reversible UE5 Electra video fix for Sikarugir wrappers.

Patches `winegstreamer.dll` so `video_decoder_create_with_types` advertises
`MF_SA_D3D_AWARE=0` and `MF_SA_D3D11_AWARE=0` instead of `1`, forcing UE5's
ElectraPlayer onto its software NV12 path (equivalent to NotProton/MacGameFix's
`40-unreal-video.conf` without requiring CrossOver or NotProton).
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path

DEFAULT_WRAPPERS_DIR = Path("~/Applications/Sikarugir").expanduser()

REL_ENGINE_DLL = Path("Contents/SharedSupport/wine/lib/wine/x86_64-windows/winegstreamer.dll")
REL_PREFIX_DLL = Path("Contents/SharedSupport/prefix/drive_c/windows/system32/winegstreamer.dll")
REL_WINE_VERSION = Path("Contents/SharedSupport/wine/version")

GUID_MF_SA_D3D_AWARE = uuid.UUID("eaa35c29-775e-488e-9b61-b3283e49583b").bytes_le
GUID_MF_SA_D3D11_AWARE = uuid.UUID("206b4fc8-fcf9-4c51-afe3-9764369e33a0").bytes_le

CALL_SETUINT32 = b"\xff\x90\xa8\x00\x00\x00"  # callq *0xa8(%rax) -> IMFAttributes::SetUINT32
MOV_R8D_PREFIX = b"\x41\xb8"
MOV_R8D_TAIL = b"\x00\x00\x00"

# CrossOver-specific `Skipping NV12 output format` x86_64 patterns from 40-unreal-video.conf.
NV12_PATTERNS = (
    "31 d2 e8 ?? ?? ?? ?? 48 8b 4c 24 ?? 48 8d 15 ?? ?? ?? ?? ff 15 ?? ?? ?? ?? 85 c0 {branch}",
    "31 d2 e8 ?? ?? ?? ?? 48 8d 15 ?? ?? ?? ?? 48 8b 4c 24 ?? ff 15 ?? ?? ?? ?? 48 8b ?? ?? 85 c0 89 ?? 48 8b ?? ?? {branch}",
    "31 d2 e8 ?? ?? ?? ?? 48 8d 15 ?? ?? ?? ?? 48 8b 4c 24 ?? ff 15 ?? ?? ?? ?? 89 c2 89 ?? 85 d2 48 8b ?? ?? 48 8b ?? ?? {branch}",
)


@dataclass(frozen=True)
class Section:
    name: str
    vaddr: int
    vsize: int
    rptr: int
    rsize: int


@dataclass(frozen=True)
class SetAttrSite:
    ref_off: int
    imm_off: int
    value: int


@dataclass(frozen=True)
class AnalysisResult:
    image_base: int
    checksum_off: int
    header_checksum: int
    computed_checksum: int
    d3d_aware_site: SetAttrSite
    d3d11_aware_site: SetAttrSite
    nv12_state: str  # "not_needed" | "unpatched" | "patched" | "unsupported"
    nv12_branch_off: int | None

    @property
    def d3d_state(self) -> str:
        vals = (self.d3d_aware_site.value, self.d3d11_aware_site.value)
        if vals == (0, 0):
            return "patched"
        if vals == (1, 1):
            return "unpatched"
        return "partial"

    @property
    def overall_state(self) -> str:
        if self.nv12_state in ("not_needed", "patched") and self.d3d_state == "patched":
            return "patched"
        if self.nv12_state in ("not_needed", "unpatched") and self.d3d_state == "unpatched":
            return "unpatched"
        return "partial"


class PatchError(RuntimeError):
    """Raised when a PE binary cannot be safely analyzed, patched, or reverted."""


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def compute_pe_checksum(data: bytes, checksum_off: int) -> int:
    """Compute Win32 CheckSumMappedFile PE checksum."""
    buf = bytearray(data)
    buf[checksum_off : checksum_off + 4] = b"\x00\x00\x00\x00"
    if len(buf) % 2:
        buf.append(0)

    checksum = 0
    for (word,) in struct.iter_unpack("<H", buf):
        checksum += word
        checksum = (checksum & 0xFFFF) + (checksum >> 16)
    checksum = (checksum & 0xFFFF) + (checksum >> 16)
    return (checksum + len(data)) & 0xFFFFFFFF


def parse_pe32_plus(data: bytes) -> tuple[int, int, int, list[Section]]:
    if len(data) < 0x100 or data[:2] != b"MZ":
        raise PatchError("Not a valid MZ executable")
    pe_off = struct.unpack_from("<I", data, 0x3C)[0]
    if pe_off + 24 > len(data) or data[pe_off : pe_off + 4] != b"PE\x00\x00":
        raise PatchError("Missing PE header signature")

    nsec = struct.unpack_from("<H", data, pe_off + 6)[0]
    opt_sz = struct.unpack_from("<H", data, pe_off + 20)[0]
    opt_off = pe_off + 24
    if opt_off + opt_sz > len(data) or opt_sz < 72:
        raise PatchError("Truncated PE optional header")

    magic = struct.unpack_from("<H", data, opt_off)[0]
    if magic != 0x020B:
        raise PatchError(f"Expected PE32+ (64-bit) image, got magic 0x{magic:04x}")

    image_base = struct.unpack_from("<Q", data, opt_off + 24)[0]
    checksum_off = opt_off + 64
    header_checksum = struct.unpack_from("<I", data, checksum_off)[0]

    sec_off = opt_off + opt_sz
    if sec_off + nsec * 40 > len(data):
        raise PatchError("Truncated PE section table")

    sections: list[Section] = []
    for i in range(nsec):
        off = sec_off + i * 40
        name = data[off : off + 8].rstrip(b"\x00").decode("ascii", "replace")
        vsize, vaddr, rsize, rptr = struct.unpack_from("<IIII", data, off + 8)
        sections.append(Section(name=name, vaddr=vaddr, vsize=vsize, rptr=rptr, rsize=rsize))

    return image_base, checksum_off, header_checksum, sections


def va_to_off(va: int, image_base: int, sections: list[Section]) -> int | None:
    rva = va - image_base
    for sec in sections:
        if sec.rsize == 0:
            continue
        span = max(sec.vsize, sec.rsize)
        if sec.vaddr <= rva < sec.vaddr + span:
            off = sec.rptr + (rva - sec.vaddr)
            if off < sec.rptr + sec.rsize:
                return off
    return None


def off_to_va(off: int, image_base: int, sections: list[Section]) -> int | None:
    for sec in sections:
        if sec.rptr <= off < sec.rptr + sec.rsize:
            return image_base + sec.vaddr + (off - sec.rptr)
    return None


def find_guid_vas(data: bytes, image_base: int, sections: list[Section], guid_bytes: bytes) -> set[int]:
    vas: set[int] = set()
    for sec in sections:
        if sec.name == ".text" or sec.rsize == 0:
            continue
        start = sec.rptr
        end = sec.rptr + sec.rsize
        pos = start
        while True:
            idx = data.find(guid_bytes, pos, end)
            if idx == -1:
                break
            va = off_to_va(idx, image_base, sections)
            if va is not None:
                vas.add(va)
            pos = idx + 1
    return vas


def find_setattr_sites(
    data: bytes,
    text_sec: Section,
    image_base: int,
    sections: list[Section],
    guid_vas: set[int],
) -> list[SetAttrSite]:
    sites: list[SetAttrSite] = []
    text_start = text_sec.rptr
    text_end = text_sec.rptr + text_sec.rsize

    for prefix in (b"\x48\x8d\x15", b"\x48\x8b\x15"):
        pos = text_start
        while True:
            ref_off = data.find(prefix, pos, text_end - 7)
            if ref_off == -1:
                break
            pos = ref_off + 1

            instr_va = off_to_va(ref_off, image_base, sections)
            if instr_va is None:
                continue
            disp = struct.unpack_from("<i", data, ref_off + 3)[0]
            target_va = instr_va + 7 + disp

            matched = target_va in guid_vas
            if not matched and prefix == b"\x48\x8b\x15":
                ptr_off = va_to_off(target_va, image_base, sections)
                if ptr_off is not None and ptr_off + 8 <= len(data):
                    ptr_va = struct.unpack_from("<Q", data, ptr_off)[0]
                    matched = ptr_va in guid_vas
            if not matched:
                continue

            call_off = data.find(CALL_SETUINT32, ref_off + 7, min(text_end, ref_off + 30))
            if call_off == -1:
                continue

            win_start = max(text_start, ref_off - 16)
            window = data[win_start:call_off]
            mov_hits: list[tuple[int, int]] = []
            wpos = 0
            while True:
                m = window.find(MOV_R8D_PREFIX, wpos)
                if m == -1 or m + 6 > len(window):
                    break
                val = window[m + 2]
                if val in (0, 1) and window[m + 3 : m + 6] == MOV_R8D_TAIL:
                    mov_hits.append((win_start + m + 2, val))
                wpos = m + 1

            if len(mov_hits) != 1:
                continue
            imm_off, val = mov_hits[0]
            sites.append(SetAttrSite(ref_off=ref_off, imm_off=imm_off, value=val))

    return sites


def compile_hex_pattern(pattern: str) -> re.Pattern[bytes]:
    parts: list[bytes] = []
    for tok in pattern.split():
        if tok == "??":
            parts.append(b".")
        elif tok == "{branch}":
            parts.append(b"(?P<branch>[\x75\xeb])")
        else:
            parts.append(re.escape(bytes([int(tok, 16)])))
    return re.compile(b"".join(parts), re.DOTALL)


def detect_nv12_patch(data: bytes, text_sec: Section) -> tuple[str, int | None]:
    if b"Skipping NV12 output format" not in data:
        return "not_needed", None

    text_slice = data[text_sec.rptr : text_sec.rptr + text_sec.rsize]
    hits: list[tuple[int, int]] = []
    for pat in NV12_PATTERNS:
        rx = compile_hex_pattern(pat)
        for m in rx.finditer(text_slice):
            branch_off = text_sec.rptr + m.start("branch")
            hits.append((branch_off, data[branch_off]))

    if len(hits) != 1:
        return "unsupported", None
    off, byte_val = hits[0]
    return ("patched" if byte_val == 0xEB else "unpatched"), off


def analyze_dll(data: bytes) -> AnalysisResult:
    image_base, checksum_off, header_checksum, sections = parse_pe32_plus(data)
    text_secs = [s for s in sections if s.name == ".text"]
    if len(text_secs) != 1:
        raise PatchError(f"Expected 1 .text section, found {len(text_secs)}")
    text_sec = text_secs[0]

    d3d_vas = find_guid_vas(data, image_base, sections, GUID_MF_SA_D3D_AWARE)
    d3d11_vas = find_guid_vas(data, image_base, sections, GUID_MF_SA_D3D11_AWARE)
    if not d3d_vas or not d3d11_vas:
        raise PatchError("Could not locate MF_SA_D3D_AWARE / MF_SA_D3D11_AWARE GUIDs")

    d3d_sites = find_setattr_sites(data, text_sec, image_base, sections, d3d_vas)
    d3d11_sites = find_setattr_sites(data, text_sec, image_base, sections, d3d11_vas)

    pairs: list[tuple[SetAttrSite, SetAttrSite]] = []
    for a in d3d_sites:
        for b in d3d11_sites:
            delta = b.ref_off - a.ref_off
            if 0 < delta <= 64:
                pairs.append((a, b))

    if len(pairs) != 1:
        raise PatchError(
            f"Expected unique video_decoder_create_with_types D3D_AWARE pair, found {len(pairs)} "
            f"(d3d_sites={len(d3d_sites)}, d3d11_sites={len(d3d11_sites)})"
        )

    nv12_state, nv12_branch_off = detect_nv12_patch(data, text_sec)
    computed = compute_pe_checksum(data, checksum_off)
    return AnalysisResult(
        image_base=image_base,
        checksum_off=checksum_off,
        header_checksum=header_checksum,
        computed_checksum=computed,
        d3d_aware_site=pairs[0][0],
        d3d11_aware_site=pairs[0][1],
        nv12_state=nv12_state,
        nv12_branch_off=nv12_branch_off,
    )


def find_running_wrapper_processes(wrapper: Path) -> list[str]:
    shared_support = str((wrapper / "Contents/SharedSupport").resolve())
    raw_shared_support = str(wrapper / "Contents/SharedSupport")
    out = subprocess.check_output(["ps", "-axo", "pid,command"], text=True)
    hits: list[str] = []
    for line in out.splitlines()[1:]:
        if shared_support in line or raw_shared_support in line:
            hits.append(line.strip())
    return hits


def discover_wrappers(search_dir: Path = DEFAULT_WRAPPERS_DIR) -> list[Path]:
    if not search_dir.is_dir():
        return []
    return sorted(p for p in search_dir.glob("*.app") if (p / REL_ENGINE_DLL).is_file())


def resolve_wrapper(
    wrapper: Path | None,
    command: str,
    search_dir: Path = DEFAULT_WRAPPERS_DIR,
) -> Path:
    if wrapper is not None:
        return wrapper.expanduser()

    found = discover_wrappers(search_dir)
    if len(found) == 1:
        return found[0]
    if len(found) > 1:
        listed = "\n  ".join(str(p) for p in found)
        raise PatchError(
            f"Multiple Sikarugir wrappers found in {search_dir}; pass the wrapper path explicitly:\n"
            f"  {listed}\n"
            f"Example:\n"
            f'  python3 sikarugir_ue_video_fix.py {command} "{found[0]}"'
        )
    raise PatchError(
        f"No Sikarugir wrappers found in {search_dir}. Pass your wrapper .app path explicitly "
        "(tip: drag the .app from Finder into Terminal)."
    )


def resolve_targets(wrapper: Path) -> list[tuple[str, Path]]:
    if not wrapper.exists():
        raise PatchError(f"Wrapper not found: {wrapper}")
    engine_dll = wrapper / REL_ENGINE_DLL
    if not engine_dll.exists():
        raise PatchError(f"Engine winegstreamer.dll not found: {engine_dll}")
    targets = [("engine", engine_dll)]
    prefix_dll = wrapper / REL_PREFIX_DLL
    if prefix_dll.exists():
        targets.append(("prefix", prefix_dll))
    return targets


def atomic_replace_with_mode(src_bytes: bytes, dest: Path) -> None:
    mode = stat.S_IMODE(dest.stat().st_mode)
    fd, tmp_name = tempfile.mkstemp(prefix=".winegstreamer-", suffix=".tmp", dir=dest.parent)
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(src_bytes)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp_path, mode)
        os.replace(tmp_path, dest)
    except BaseException:
        if tmp_path.exists():
            tmp_path.unlink()
        raise


def print_wrapper_header(wrapper: Path) -> None:
    ver_file = wrapper / REL_WINE_VERSION
    version = ver_file.read_text(encoding="utf-8", errors="replace").strip() if ver_file.exists() else "unknown"
    print(f"Wrapper : {wrapper}")
    print(f"Engine  : {version}")


def cmd_status(wrapper: Path) -> int:
    print_wrapper_header(wrapper)
    targets = resolve_targets(wrapper)
    states: set[str] = set()
    for label, path in targets:
        data = path.read_bytes()
        res = analyze_dll(data)
        backup = Path(str(path) + ".orig")
        states.add(res.overall_state)
        print(f"\n[{label}] {path}")
        print(f"  state      : {res.overall_state} (d3d={res.d3d_state}, nv12_macos={res.nv12_state})")
        print(
            f"  D3D_AWARE  : imm@0x{res.d3d_aware_site.imm_off:x} = {res.d3d_aware_site.value}"
            f" (ref 0x{res.d3d_aware_site.ref_off:x})"
        )
        print(
            f"  D3D11_AWARE: imm@0x{res.d3d11_aware_site.imm_off:x} = {res.d3d11_aware_site.value}"
            f" (ref 0x{res.d3d11_aware_site.ref_off:x})"
        )
        if res.nv12_branch_off is not None:
            print(f"  NV12_MACOS : branch@0x{res.nv12_branch_off:x} = 0x{data[res.nv12_branch_off]:02x}")
        print(
            f"  checksum   : header=0x{res.header_checksum:08x}, computed=0x{res.computed_checksum:08x}"
        )
        print(f"  sha256     : {sha256_bytes(data)}")
        if backup.exists():
            print(f"  backup     : {backup.name} (sha256 {sha256_file(backup)})")
        else:
            print("  backup     : none")
    if len(states) > 1:
        print("\nWARNING: engine and prefix DLL states differ (mixed).")
    return 0


def cmd_apply(wrapper: Path, dry_run: bool, force: bool) -> int:
    print_wrapper_header(wrapper)
    if not dry_run and not force:
        procs = find_running_wrapper_processes(wrapper)
        if procs:
            raise PatchError(
                "Refusing to patch while Wine/Steam is running from this wrapper. Quit Steam first:\n  "
                + "\n  ".join(procs)
            )

    targets = resolve_targets(wrapper)
    prefix_path = wrapper / REL_PREFIX_DLL
    if not prefix_path.exists():
        print(f"[prefix] skipped (not present yet: {prefix_path})")

    for label, path in targets:
        data = path.read_bytes()
        res = analyze_dll(data)
        if res.nv12_state == "unsupported":
            raise PatchError(f"[{label}] Skipping NV12 guard detected, but byte pattern did not match uniquely")

        if res.overall_state == "patched":
            print(f"[{label}] already patched: {path}")
            continue

        patched = bytearray(data)
        patched[res.d3d_aware_site.imm_off] = 0x00
        patched[res.d3d11_aware_site.imm_off] = 0x00
        if res.nv12_state == "unpatched" and res.nv12_branch_off is not None:
            patched[res.nv12_branch_off] = 0xEB

        new_sum = compute_pe_checksum(bytes(patched), res.checksum_off)
        struct.pack_into("<I", patched, res.checksum_off, new_sum)
        patched_bytes = bytes(patched)

        verify = analyze_dll(patched_bytes)
        if verify.overall_state != "patched":
            raise PatchError(f"[{label}] Post-patch verification failed: {verify.overall_state}")

        if dry_run:
            print(
                f"[{label}] dry-run would patch {path} "
                f"(0x{res.d3d_aware_site.imm_off:x}, 0x{res.d3d11_aware_site.imm_off:x}, "
                f"checksum 0x{res.header_checksum:08x} -> 0x{new_sum:08x})"
            )
            continue

        backup = Path(str(path) + ".orig")
        if not backup.exists():
            shutil.copy2(path, backup)
            print(f"[{label}] created backup: {backup}")
        else:
            print(f"[{label}] keeping existing backup: {backup}")

        atomic_replace_with_mode(patched_bytes, path)
        disk_verify = analyze_dll(path.read_bytes())
        if disk_verify.overall_state != "patched":
            raise PatchError(f"[{label}] On-disk verification failed after replace")
        print(
            f"[{label}] patched {path} "
            f"(sha256 {sha256_bytes(patched_bytes)[:12]}..., checksum 0x{new_sum:08x})"
        )

    return 0


def cmd_revert(wrapper: Path, force: bool) -> int:
    print_wrapper_header(wrapper)
    if not force:
        procs = find_running_wrapper_processes(wrapper)
        if procs:
            raise PatchError(
                "Refusing to revert while Wine/Steam is running from this wrapper. Quit Steam first:\n  "
                + "\n  ".join(procs)
            )

    targets = resolve_targets(wrapper)
    missing = [Path(str(p) + ".orig") for _, p in targets if not Path(str(p) + ".orig").exists()]
    if missing:
        raise PatchError("Missing backup file(s), cannot revert cleanly:\n  " + "\n  ".join(str(p) for p in missing))

    for label, path in targets:
        backup = Path(str(path) + ".orig")
        orig_bytes = backup.read_bytes()
        expected_hash = sha256_bytes(orig_bytes)
        atomic_replace_with_mode(orig_bytes, path)
        actual_hash = sha256_file(path)
        if actual_hash != expected_hash:
            raise PatchError(f"[{label}] Hash mismatch after revert: {actual_hash} != {expected_hash}")
        backup.unlink()
        print(f"[{label}] reverted {path} (sha256 {actual_hash[:12]}...) and removed {backup.name}")

    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Inspect, apply, or revert the UE5 Electra winegstreamer.dll fix for a Sikarugir wrapper."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    wrapper_help = (
        "Path to Sikarugir .app wrapper "
        "(optional if ~/Applications/Sikarugir contains a single wrapper)."
    )

    p_status = sub.add_parser("status", help="Inspect winegstreamer.dll patch state in a Sikarugir wrapper.")
    p_status.add_argument("wrapper", nargs="?", type=Path, default=None, help=wrapper_help)

    p_apply = sub.add_parser("apply", help="Apply the winegstreamer.dll fix (with .orig backups).")
    p_apply.add_argument("wrapper", nargs="?", type=Path, default=None, help=wrapper_help)
    p_apply.add_argument("--dry-run", action="store_true", help="Report planned edits without modifying files.")
    p_apply.add_argument("--force", action="store_true", help="Skip active Wine/Steam process check.")

    p_revert = sub.add_parser("revert", help="Restore winegstreamer.dll from .orig backups.")
    p_revert.add_argument("wrapper", nargs="?", type=Path, default=None, help=wrapper_help)
    p_revert.add_argument("--force", action="store_true", help="Skip active Wine/Steam process check.")

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        wrapper = resolve_wrapper(args.wrapper, args.command)
        if args.command == "status":
            return cmd_status(wrapper)
        if args.command == "apply":
            return cmd_apply(wrapper, dry_run=args.dry_run, force=args.force)
        if args.command == "revert":
            return cmd_revert(wrapper, force=args.force)
    except PatchError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
