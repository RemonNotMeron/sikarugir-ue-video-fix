#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Unit tests for sikarugir_ue_video_fix using synthetic PE32+ binaries."""

from __future__ import annotations

import hashlib
import shutil
import struct
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import sikarugir_ue_video_fix as fix  # noqa: E402

IMAGE_BASE = 0x180000000
TEXT_VADDR = 0x1000
TEXT_RPTR = 0x400
TEXT_SIZE = 0x400
RDATA_VADDR = 0x2000
RDATA_RPTR = 0x800
RDATA_SIZE = 0x400
TOTAL_SIZE = 0xC00


def _leaq_rdx(instr_off: int, target_off: int) -> bytes:
    instr_va = IMAGE_BASE + TEXT_VADDR + (instr_off - TEXT_RPTR)
    target_va = IMAGE_BASE + RDATA_VADDR + (target_off - RDATA_RPTR)
    disp = target_va - (instr_va + 7)
    return b"\x48\x8d\x15" + struct.pack("<i", disp)


def _emit_setattr(buf: bytearray, off: int, guid_off: int, leaq_first: bool) -> tuple[int, int]:
    """Emit SetUINT32 sequence and return (next_off, imm_off)."""
    mov = b"\x41\xb8\x01\x00\x00\x00"
    call = fix.CALL_SETUINT32
    if leaq_first:
        buf[off : off + 7] = _leaq_rdx(off, guid_off)
        imm_off = off + 7 + 2
        buf[off + 7 : off + 13] = mov
        buf[off + 13 : off + 19] = call
    else:
        imm_off = off + 2
        buf[off : off + 6] = mov
        buf[off + 6 : off + 13] = _leaq_rdx(off + 6, guid_off)
        buf[off + 13 : off + 19] = call
    return off + 19, imm_off


def build_synthetic_pe(
    *,
    leaq_first: bool = False,
    include_video_processor: bool = True,
    include_decoder_pair: bool = True,
    include_nv12_guard: bool = False,
) -> tuple[bytes, dict[str, int]]:
    """Construct a minimal valid PE32+ binary with .text and .rdata sections."""
    buf = bytearray(TOTAL_SIZE)
    buf[0:2] = b"MZ"
    pe_off = 0x80
    struct.pack_into("<I", buf, 0x3C, pe_off)
    buf[pe_off : pe_off + 4] = b"PE\x00\x00"
    struct.pack_into("<H", buf, pe_off + 4, 0x8664)  # AMD64
    struct.pack_into("<H", buf, pe_off + 6, 2)  # NumberOfSections
    opt_sz = 240
    struct.pack_into("<H", buf, pe_off + 20, opt_sz)

    opt_off = pe_off + 24
    struct.pack_into("<H", buf, opt_off, 0x020B)  # PE32+
    struct.pack_into("<Q", buf, opt_off + 24, IMAGE_BASE)
    csum_off = opt_off + 64

    sec_off = opt_off + opt_sz
    # .text
    buf[sec_off : sec_off + 8] = b".text\x00\x00\x00"
    struct.pack_into("<IIII", buf, sec_off + 8, TEXT_SIZE, TEXT_VADDR, TEXT_SIZE, TEXT_RPTR)
    # .rdata
    sec2 = sec_off + 40
    buf[sec2 : sec2 + 8] = b".rdata\x00\x00"
    struct.pack_into("<IIII", buf, sec2 + 8, RDATA_SIZE, RDATA_VADDR, RDATA_SIZE, RDATA_RPTR)

    d3d_guid_off = RDATA_RPTR + 0x20
    d3d11_guid_off = RDATA_RPTR + 0x40
    buf[d3d_guid_off : d3d_guid_off + 16] = fix.GUID_MF_SA_D3D_AWARE
    buf[d3d11_guid_off : d3d11_guid_off + 16] = fix.GUID_MF_SA_D3D11_AWARE

    offsets: dict[str, int] = {"checksum": csum_off}
    cur = TEXT_RPTR + 0x10

    if include_decoder_pair:
        # video_decoder_create_with_types: D3D_AWARE followed by D3D11_AWARE
        cur, offsets["dec_d3d_imm"] = _emit_setattr(buf, cur, d3d_guid_off, leaq_first)
        cur += 16  # room for HRESULT check & reload before next SetUINT32
        cur, offsets["dec_d3d11_imm"] = _emit_setattr(buf, cur, d3d11_guid_off, leaq_first)
        cur += 0x50

    if include_video_processor:
        # video_processor_create: D3D11_AWARE followed by D3D_AWARE (reverse order)
        cur, offsets["proc_d3d11_imm"] = _emit_setattr(buf, cur, d3d11_guid_off, leaq_first)
        cur += 16
        cur, offsets["proc_d3d_imm"] = _emit_setattr(buf, cur, d3d_guid_off, leaq_first)
        cur += 0x40

    if include_nv12_guard:
        marker = b"Skipping NV12 output format\x00"
        buf[RDATA_RPTR + 0x80 : RDATA_RPTR + 0x80 + len(marker)] = marker
        stub = bytes.fromhex(
            "31 d2 e8 11 22 33 44 48 8b 4c 24 20 48 8d 15 11 22 33 44 ff 15 11 22 33 44 85 c0 75"
        )
        buf[cur : cur + len(stub)] = stub
        offsets["nv12_branch"] = cur + len(stub) - 1

    checksum = fix.compute_pe_checksum(bytes(buf), csum_off)
    struct.pack_into("<I", buf, csum_off, checksum)
    return bytes(buf), offsets


def make_wrapper(root: Path, dll_bytes: bytes, version: str = "wine sikarugir 10.0") -> tuple[Path, Path, Path]:
    eng = root / fix.REL_ENGINE_DLL
    pfx = root / fix.REL_PREFIX_DLL
    ver = root / fix.REL_WINE_VERSION
    eng.parent.mkdir(parents=True, exist_ok=True)
    pfx.parent.mkdir(parents=True, exist_ok=True)
    eng.write_bytes(dll_bytes)
    pfx.write_bytes(dll_bytes)
    ver.write_text(version, encoding="utf-8")
    return root, eng, pfx


class TestSikarugirUeVideoFix(unittest.TestCase):
    def test_wine10_apply_idempotent_and_revert(self) -> None:
        raw, offs = build_synthetic_pe(leaq_first=False, include_video_processor=True)
        orig_sha = hashlib.sha256(raw).hexdigest()

        with tempfile.TemporaryDirectory() as tmp:
            wrapper, eng, pfx = make_wrapper(Path(tmp) / "Steam.app", raw)
            res = fix.analyze_dll(eng.read_bytes())
            self.assertEqual(res.overall_state, "unpatched")
            self.assertEqual(res.nv12_state, "not_needed")
            self.assertEqual(res.d3d_aware_site.imm_off, offs["dec_d3d_imm"])
            self.assertEqual(res.d3d11_aware_site.imm_off, offs["dec_d3d11_imm"])

            self.assertEqual(fix.cmd_apply(wrapper, dry_run=True, force=True), 0)
            self.assertEqual(eng.read_bytes(), raw)

            self.assertEqual(fix.cmd_apply(wrapper, dry_run=False, force=True), 0)
            patched = eng.read_bytes()
            self.assertEqual(pfx.read_bytes(), patched)

            required = {offs["dec_d3d_imm"], offs["dec_d3d11_imm"]}
            allowed = required | set(range(offs["checksum"], offs["checksum"] + 4))
            diffs = {i for i in range(len(raw)) if raw[i] != patched[i]}
            self.assertTrue(required.issubset(diffs))
            self.assertTrue(diffs.issubset(allowed))
            self.assertEqual(patched[offs["proc_d3d_imm"]], 1)
            self.assertEqual(patched[offs["proc_d3d11_imm"]], 1)

            # Idempotent re-apply and preserved .orig
            self.assertEqual(fix.cmd_apply(wrapper, dry_run=False, force=True), 0)
            self.assertEqual(eng.read_bytes(), patched)
            self.assertEqual(Path(str(eng) + ".orig").read_bytes(), raw)

            # Revert restores exact bytes and removes .orig
            self.assertEqual(fix.cmd_revert(wrapper, force=True), 0)
            self.assertEqual(hashlib.sha256(eng.read_bytes()).hexdigest(), orig_sha)
            self.assertEqual(hashlib.sha256(pfx.read_bytes()).hexdigest(), orig_sha)
            self.assertFalse(Path(str(eng) + ".orig").exists())
            self.assertFalse(Path(str(pfx) + ".orig").exists())

    def test_wine11_leaq_before_mov_and_video_processor_untouched(self) -> None:
        raw, offs = build_synthetic_pe(leaq_first=True, include_video_processor=True)
        with tempfile.TemporaryDirectory() as tmp:
            wrapper, eng, _ = make_wrapper(Path(tmp) / "Steam11.app", raw, "wine sikarugir 11.0")
            self.assertEqual(fix.cmd_apply(wrapper, dry_run=False, force=True), 0)
            patched = eng.read_bytes()
            self.assertEqual(patched[offs["dec_d3d_imm"]], 0)
            self.assertEqual(patched[offs["dec_d3d11_imm"]], 0)
            self.assertEqual(patched[offs["proc_d3d_imm"]], 1)
            self.assertEqual(patched[offs["proc_d3d11_imm"]], 1)
            self.assertEqual(fix.analyze_dll(patched).overall_state, "patched")
            self.assertEqual(fix.cmd_revert(wrapper, force=True), 0)
            self.assertEqual(eng.read_bytes(), raw)

    def test_crossover_nv12_guard_detected_and_patched(self) -> None:
        raw, offs = build_synthetic_pe(leaq_first=False, include_nv12_guard=True)
        res = fix.analyze_dll(raw)
        self.assertEqual(res.nv12_state, "unpatched")
        self.assertEqual(res.nv12_branch_off, offs["nv12_branch"])

        with tempfile.TemporaryDirectory() as tmp:
            wrapper, eng, _ = make_wrapper(Path(tmp) / "CX.app", raw)
            self.assertEqual(fix.cmd_apply(wrapper, dry_run=False, force=True), 0)
            patched = eng.read_bytes()
            self.assertEqual(patched[offs["nv12_branch"]], 0xEB)
            self.assertEqual(fix.analyze_dll(patched).overall_state, "patched")

    def test_existing_orig_backup_is_not_overwritten(self) -> None:
        raw, _ = build_synthetic_pe()
        sentinel = b"KEEP-EXISTING-BACKUP"
        with tempfile.TemporaryDirectory() as tmp:
            wrapper, eng, pfx = make_wrapper(Path(tmp) / "Steam.app", raw)
            Path(str(eng) + ".orig").write_bytes(sentinel)
            self.assertEqual(fix.cmd_apply(wrapper, dry_run=False, force=True), 0)
            self.assertEqual(Path(str(eng) + ".orig").read_bytes(), sentinel)
            self.assertEqual(Path(str(pfx) + ".orig").read_bytes(), raw)

    def test_missing_decoder_pair_raises_patch_error(self) -> None:
        raw, _ = build_synthetic_pe(include_decoder_pair=False, include_video_processor=True)
        with self.assertRaises(fix.PatchError):
            fix.analyze_dll(raw)

    def test_resolve_wrapper_zero_wrappers(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            search_dir = Path(tmp) / "Sikarugir"
            search_dir.mkdir()
            with self.assertRaises(fix.PatchError) as ctx:
                fix.resolve_wrapper(None, "status", search_dir=search_dir)
            self.assertIn("Pass your wrapper .app path", str(ctx.exception))

    def test_resolve_wrapper_single_ignores_non_sikarugir_app(self) -> None:
        raw, _ = build_synthetic_pe()
        with tempfile.TemporaryDirectory() as tmp:
            search_dir = Path(tmp) / "Sikarugir"
            custom, _, _ = make_wrapper(search_dir / "MyCustomWrapper.app", raw)
            (search_dir / "NotSikarugir.app" / "Contents").mkdir(parents=True)
            self.assertEqual(fix.discover_wrappers(search_dir), [custom])
            self.assertEqual(fix.resolve_wrapper(None, "apply", search_dir=search_dir), custom)

    def test_resolve_wrapper_multiple_lists_choices(self) -> None:
        raw, _ = build_synthetic_pe()
        with tempfile.TemporaryDirectory() as tmp:
            search_dir = Path(tmp) / "Sikarugir"
            a, _, _ = make_wrapper(search_dir / "Alpha.app", raw)
            b, _, _ = make_wrapper(search_dir / "Beta.app", raw)
            with self.assertRaises(fix.PatchError) as ctx:
                fix.resolve_wrapper(None, "apply", search_dir=search_dir)
            msg = str(ctx.exception)
            self.assertIn(str(a), msg)
            self.assertIn(str(b), msg)

    def test_resolve_wrapper_explicit_path_bypass_discovery(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            explicit = Path(tmp) / "Elsewhere" / "Game.app"
            empty_dir = Path(tmp) / "Empty"
            self.assertEqual(
                fix.resolve_wrapper(explicit, "status", search_dir=empty_dir),
                explicit,
            )


if __name__ == "__main__":
    unittest.main()
