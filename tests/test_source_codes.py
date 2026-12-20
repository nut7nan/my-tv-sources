import unittest

from scripts.source_ids import source_code


class SourceCodeTest(unittest.TestCase):
    def test_width_boundaries(self):
        for number, code in [(1, "1"), (999, "999"), (1000, "A00"),
                             (1035, "A0Z"), (1036, "A10"), (34695, "ZZZ"),
                             (34696, "A000"), (125423, "BY07"),
                             (1247752, "A0000")]:
            self.assertEqual(source_code(number), code)
