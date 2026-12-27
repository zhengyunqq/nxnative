"""shader_split: Hunex / Dramatic Create little-endian .hph / .hpb (HPAC) archives holding UnityFS bundles. Synthetic bytes only."""
import os
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from dm.tools.tests.test_unity_text_glslc import glslc_output, serialized_file, ss, unity_bundle
import unityfs


def build_hph_hpb(entries, *, ver=0x10100):
    """Build a Hunex HPAC (.hph, .hpb) pair.
    entries: [(name, raw_bytes, payload_size_u32)]."""
    hpb = bytearray(0x40)
    recs = bytearray()
    strtab = bytearray()
    for i, (name, raw, sz2) in enumerate(entries):
        if raw:
            if len(hpb) % 0x40:
                hpb += bytes(0x40 - (len(hpb) % 0x40))
            off = len(hpb)
            hpb += raw
        else:
            off = 0 if i == 0 else len(hpb)
        recs += struct.pack('<QIIIIII', off, i + 1, len(raw), sz2, 0, 0, 0)
        strtab += name.encode('utf-8') + b'\0'
    str_off = 0x20 + len(recs)
    total = str_off + len(strtab)
    hdr = struct.pack('<4sIIII', ss.HUNEX_HPAC, ver, len(entries), total, str_off).ljust(0x20, b'\0')
    return bytes(hdr + recs + strtab), bytes(hpb)


class HpacTest(unittest.TestCase):
    def test_extracts_unity_bundle_and_skips_non_unityfs_and_markers(self):
        bundle = unity_bundle(serialized_file([('vfxsb', glslc_output())]))
        audio = b'OggS' + bytes(0x100)
        hph, hpb = build_hph_hpb([
            ('FONTS_START', b'', 0),
            ('BGM/TRACK01', audio, len(audio) - 0x20),
            ('FONTS/REIMIN', bundle, 0),
            ('FONTS_END', b'', 0),
        ])
        with tempfile.TemporaryDirectory() as td, patch.object(ss, 'COMMON', {}), patch.object(ss, 'TREES', {}):
            hph_path = os.path.join(td, 'data.hph')
            hpb_path = os.path.join(td, 'data.hpb')
            Path(hph_path).write_bytes(hph)
            Path(hpb_path).write_bytes(hpb)
            files = [
                (hph_path, 'Data/StreamingAssets/data.hph'),
                (hpb_path, 'Data/StreamingAssets/data.hpb'),
            ]
            heads = {p: Path(p).read_bytes()[:64] for p, _ in files}
            jobs, consumed = ss.hpac_jobs(files, heads, parts=2)
            self.assertEqual(consumed, {hph_path, hpb_path})
            self.assertTrue(jobs)
            got = {}
            for job in jobs:
                self.assertEqual(job[2][0], ss.HUNEX_HPAC)
                rel, shaders, pairs, extra = ss.scan_file(job)
                self.assertEqual(rel, 'Data/StreamingAssets/data.hpb')
                self.assertIsInstance(extra, dict)
                self.assertEqual(pairs, set())
                got.update(shaders)
            self.assertEqual([row[:2] for row in got.values()], [
                ('/Data/StreamingAssets/data.hpb#FONTS/REIMIN:resources.assets#vfxsb#GLSLC@0x0', 'vs'),
            ])

            # Direct loose .hph scan fallback.
            rel, loose_shaders, loose_pairs, loose_extra = ss.scan_file((hph_path, 'Data/StreamingAssets/data.hph'))
            self.assertEqual(rel, 'Data/StreamingAssets/data.hph')
            self.assertIsInstance(loose_extra, dict)
            self.assertEqual(loose_pairs, set())
            self.assertEqual(set(loose_shaders), set(got))

    def test_defers_unity_bundle_without_type_tree(self):
        bundle = unity_bundle(serialized_file([('vfxsb', glslc_output())]))
        hph, hpb = build_hph_hpb([('FONTS/REIMIN', bundle, 0)])
        with tempfile.TemporaryDirectory() as td, patch.object(ss, 'COMMON', {}), patch.object(ss, 'TREES', {}):
            hph_path = os.path.join(td, 'data.hph')
            hpb_path = os.path.join(td, 'data.hpb')
            Path(hph_path).write_bytes(hph)
            Path(hpb_path).write_bytes(hpb)
            files = [(hph_path, 'data.hph'), (hpb_path, 'data.hpb')]
            heads = {p: Path(p).read_bytes()[:64] for p, _ in files}
            jobs, _ = ss.hpac_jobs(files, heads, parts=1)
            with patch.object(ss, 'unity_shaders', side_effect=unityfs.NoTree()):
                rel, shaders, pairs, extra = ss.scan_file(jobs[0])
            self.assertEqual(rel, 'data.hpb')
            self.assertEqual(shaders, {})
            self.assertEqual(pairs, set())
            self.assertIsInstance(extra, ss.DeferredUnity)
            self.assertEqual(extra.args[2][0], ss.HUNEX_HPAC)
            self.assertEqual([e[0] for e in extra.args[2][1]], ['FONTS/REIMIN'])

    def test_rejects_malformed_hph(self):
        good_hph, good_hpb = build_hph_hpb([('A', b'0123456789abcdef', 0)])
        cases = [
            ('short', ss.HUNEX_HPAC + b'\0' * 8, 'shorter than its header'),
            ('total_mismatch', good_hph[:-1], 'does not match header size'),
            ('bad_stroff', struct.pack('<4sIIII', ss.HUNEX_HPAC, 0x10100, 1, 0x40, 0x20).ljust(0x40, b'\0'),
             'string table offset'),
            ('oob', struct.pack('<4sIIII', ss.HUNEX_HPAC, 0x10100, 1, 0x42, 0x40).ljust(0x20, b'\0')
             + struct.pack('<QIIIIII', 0x40, 1, 0x200, 0, 0, 0, 0) + b'A\0', 'lies outside .hpb'),
        ]
        with tempfile.TemporaryDirectory() as td:
            hpb_path = os.path.join(td, 'bad.hpb')
            Path(hpb_path).write_bytes(good_hpb)
            for label, bad_hph, expected in cases:
                with self.subTest(label=label):
                    hph_path = os.path.join(td, 'bad.hph')
                    Path(hph_path).write_bytes(bad_hph)
                    files = [(hph_path, 'bad.hph'), (hpb_path, 'bad.hpb')]
                    heads = {p: Path(p).read_bytes()[:64] for p, _ in files}
                    jobs, consumed = ss.hpac_jobs(files, heads)
                    self.assertEqual(consumed, {hph_path, hpb_path})
                    self.assertEqual(len(jobs), 1)
                    self.assertIsNone(jobs[0][2][1])
                    self.assertIn(expected, jobs[0][2][2])


if __name__ == '__main__':
    unittest.main()
