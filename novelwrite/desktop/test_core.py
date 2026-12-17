import os
import tempfile
import unittest

import core
from core import Episode, Novel


def novel():
    return Novel(1, "내 소설", goal=3000, eps=[Episode(1, "시작", [], "가나다\n\n나나"), Episode(2, "둘째", [], "라마")])


class CoreTest(unittest.TestCase):
    def test_count(self):
        self.assertEqual(core.count_chars("가 나\n다\t라 마"), 5)

    def test_export_roundtrip(self):
        title, eps = core.parse_text("\ufeff" + core.export_text(novel()), "x.txt")
        self.assertEqual(title, "내 소설")
        self.assertEqual([e.n for e in eps], [1, 2])
        self.assertEqual([e.title for e in eps], ["시작", "둘째"])
        self.assertEqual(eps[0].body, "가나다\n\n나나")

    def test_header_lines(self):
        title, eps = core.parse_text("제목줄\n\n1화 하나\n\n본문1\n\n2화 둘\n\n본문2", "b.txt")
        self.assertEqual(title, "제목줄")
        self.assertEqual(len(eps), 2)
        self.assertEqual(eps[1].body, "본문2")

    def test_no_headers(self):
        title, eps = core.parse_text("그냥 글", "c.txt")
        self.assertEqual((title, len(eps), eps[0].title), ("c", 1, "1화"))

    def test_query(self):
        e = Episode(12, "t", ["탑"], "본문 검은 탑")
        self.assertTrue(core.matches(e, core.parse_query("12화")))
        self.assertTrue(core.matches(e, core.parse_query("10~20")))
        self.assertFalse(core.matches(e, core.parse_query("13")))
        self.assertTrue(core.matches(e, core.parse_query("탑")))

    def test_store_roundtrip(self):
        p = os.path.join(tempfile.mkdtemp(), "a", "n.json")
        s = core.Store(p)
        s.novels.append(novel())
        s.goal = 1234
        s.save()
        s2 = core.Store(p)
        self.assertEqual(s2.goal, 1234)
        self.assertEqual(s2.novels[0].eps[1].body, "라마")


if __name__ == "__main__":
    unittest.main()
