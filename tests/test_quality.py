import unittest
from backend.quality import grade,validate

class Quality(unittest.TestCase):
    def test_gate(self):
        for faith in range(5):
            score=grade(dict(faith=faith,natural=4,brief=4,why='问题'),dict(total=10,inside=10),7)
            self.assertEqual(score['total'] is None,faith<=2)
            self.assertEqual(score['failed'],faith<=2)

    def test_no_dilution(self):
        def score(n):
            return grade(dict(faith=4,natural=4,brief=4,why=''),dict(total=n,inside=n-3),6)
        self.assertEqual(score(4),score(40))
        self.assertEqual(score(4)['total'],87.5)

    def test_bad_response(self):
        for n in (None,True,3.2,-1,5,2):
            with self.assertRaises(ValueError):validate('faith',dict(faith=n,why=''))
