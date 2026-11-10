"""Link-layout and verification regressions for the imported overlays."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from tools.overlays.build import ROOT, linker_script, verify


class OverlayTests(unittest.TestCase):
    def setUp(self):
        self.images = json.loads((ROOT / 'config/overlays.json').read_text())

    def test_manifest_covers_all_code_members_and_sources(self):
        self.assertEqual([int(m['name'].split('_')[0]) for m in self.images],
                         [8, 10, 11, 15, 17, 19, 21, 23, 25, 27, 28, 30, 31])
        listed = [ROOT / 'src/overlays' / m['directory'] / s
                  for m in self.images for s in m['sources']]
        self.assertEqual(len(listed), len(set(listed)))
        self.assertEqual(set(listed), set((ROOT / 'src/overlays').rglob('*.c')))
        self.assertTrue(all(p.is_file() for p in listed))

    def test_farm_header_sections_commons_and_filler_stay_in_order(self):
        farm = next(m for m in self.images if m['name'] == '11_GF_FARM')
        script = linker_script([farm], '')
        header = 'build/overlays/src/overlays/farm/header.o(.data);'
        self.assertLess(script.index(header), script.index('header.o(.rodata);'))
        self.assertIn('. = ALIGN(8);', script)
        for gap in farm['gaps']:
            obj = Path(gap['source']).with_suffix('.o').as_posix()
            expected = obj + '(' + gap['section'] + ');\n'
            expected += '\n'.join(f'BYTE(0x{b:02X});' for b in gap['bytes'])
            self.assertIn(expected, script)
        self.assertTrue(script.index('farm_main.o(.text)') <
                        script.index('farm_load.o(.text)') <
                        script.index('farm_probe.o(.text)'))

    def test_cross_references_are_restricted_within_each_load_region(self):
        script = linker_script(self.images, '')
        lines = [line for line in script.splitlines() if line.startswith('NOCROSSREFS')]
        self.assertEqual(len(lines), 2)
        low = next(line for line in lines if '.11_GF_FARM' in line)
        high = next(line for line in lines if '.15_saveload' in line)
        self.assertNotIn('.15_saveload', low)
        self.assertIn('.30_GF_swind', high)
        self.assertEqual(script.count('. = ALIGN(., 0x800);'), 13)

    def test_verify_rejects_corruption_and_missing_images(self):
        data = b'overlay verification fixture'
        image = dict(file='fixture.bin', sha1=hashlib.sha1(data).hexdigest())
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            with self.assertRaises(FileNotFoundError):
                verify([image], directory)
            path = directory / image['file']
            path.write_bytes(data)
            verify([image], directory)
            path.write_bytes(data[:-1] + bytes([data[-1] ^ 1]))
            with self.assertRaisesRegex(RuntimeError, 'SHA-1 mismatch'):
                verify([image], directory)


if __name__ == '__main__':
    unittest.main()
