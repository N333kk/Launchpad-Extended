"""Offline tests for Ableton Live 13 scale inventory and compatibility matrix."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent / 'tools'))
import scale_matrix as sm  # noqa: E402


def _decode_snap(semitone: int, code: int) -> int:
    if code == 0:
        return semitone
    if code == 1:
        return (semitone - 1) % 12
    if code == 2:
        return (semitone + 1) % 12
    if code == 3:
        return (semitone + 2) % 12
    raise AssertionError(f'Unexpected 2-bit snap code {code}')


class ScaleMatrixTests(unittest.TestCase):
    def test_live13_inventory_integrity(self) -> None:
        self.assertEqual(len(sm.LIVE13_SCALES), 35)
        names = [name for name, _ in sm.LIVE13_SCALES]
        self.assertEqual(len(set(names)), 35)
        for name, intervals in sm.LIVE13_SCALES:
            self.assertEqual(sm.validate_intervals(intervals), intervals, name)
            self.assertEqual(intervals[0], 0, name)
            self.assertLessEqual(sm.max_semitone_gap(intervals), 4, name)

    def test_compatibility_counts(self) -> None:
        rows = sm.build_matrix()
        self.assertEqual(len(rows), 35)
        compatible = [r for r in rows if r.native_index is not None]
        physically_verified = [r for r in rows if r.status == 'Compatible (physically verified)']
        pending_physical = [r for r in rows if r.status == 'Compatible (emulated; pending physical validation)']
        tier1 = [r for r in rows if r.status == 'Incompatible (Tier 1: 5-7 notes)']
        tier2 = [r for r in rows if r.status == 'Incompatible (Tier 2: 8-10 notes)']
        self.assertEqual(len(compatible), 13)
        self.assertEqual(len(physically_verified), 3)
        self.assertEqual(len(pending_physical), 10)
        self.assertEqual(len(tier1), 15)
        self.assertEqual(len(tier2), 7)
        self.assertEqual([idx for idx, _, _ in sm.lpp3_only_scales()], [7, 12, 13])

    def test_mask13_and_scaler_word_encoding(self) -> None:
        all_scale_sets = [iv for _, iv in sm.LIVE13_SCALES] + list(sm.NATIVE_SCALES.keys())
        for intervals in all_scale_sets:
            mask13 = sm.intervals_to_mask13(intervals)
            self.assertTrue(mask13 & 1)
            self.assertTrue(mask13 & (1 << 12))
            self.assertEqual(bin(mask13).count('1'), len(intervals) + 1)

            word = sm.intervals_to_scaler_word(intervals)
            step_set = set(intervals)
            for semitone in range(12):
                code = (word >> (2 * semitone)) & 3
                if semitone in step_set:
                    self.assertEqual(code, 0)
                else:
                    self.assertNotEqual(code, 0)
                    self.assertIn(_decode_snap(semitone, code), step_set)

        with self.assertRaises(ValueError):
            sm.intervals_to_scaler_word((0, 5, 7))

    def test_compatibility_doc_covers_all_scales(self) -> None:
        doc = (sm.ROOT / 'docs' / 'SCALE_COMPATIBILITY.md').read_text(encoding='utf8')
        for name, _ in sm.LIVE13_SCALES:
            self.assertIn(name, doc)


if __name__ == '__main__':
    unittest.main()
