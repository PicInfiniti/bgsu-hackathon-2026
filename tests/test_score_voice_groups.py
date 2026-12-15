"""The volunteer-session scorer: groups mapped to the person they mostly hold; texts must line up."""
import importlib.util
import pathlib
import unittest

spec = importlib.util.spec_from_file_location('svg', pathlib.Path(__file__).resolve().parents[1] / 'scripts' / 'score_voice_groups.py')
svg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(svg)


class ScoreTests(unittest.TestCase):
    def test_score(self):
        g = [('Speaker 1', 'a'), ('Speaker 2', 'b'), ('Speaker 1', 'c'), ('Speaker 2', 'd'), ('Unknown', 'e')]
        t = [('Volunteer A', 'a'), ('Volunteer B', 'b'), ('Volunteer A', 'c'), ('Volunteer A', 'd'), ('Volunteer B', 'e')]
        r = svg.score(g, t)
        self.assertEqual((r['groups'], r['people'], r['right'], r['unassigned'], r['lines']), (2, 2, 3, 1, 5))

    def test_mismatched_files_are_refused(self):
        with self.assertRaises(ValueError):
            svg.score([('Speaker 1', 'a')], [('Volunteer A', 'b')])
        with self.assertRaises(ValueError):
            svg.score([('Speaker 1', 'a')], [])


if __name__ == '__main__':
    unittest.main()
