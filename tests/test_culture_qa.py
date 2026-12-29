"""文化问答离线用例，不访问网络。"""
import unittest

from culture_engine import answer_question, culture_bundle
from culture_kb import QA_BANK


class CultureSearchTests(unittest.TestCase):
    def test_all_suggestions_are_answerable(self):
        examples = culture_bundle()["qa_examples"]
        self.assertTrue(set(x["q"] for x in QA_BANK).issubset(examples))
        self.assertEqual(len(set(examples)), len(examples))
        self.assertGreaterEqual(len(examples), 13)
        origins = set()
        for q in examples:
            with self.subTest(q=q):
                item = answer_question(q)
                self.assertEqual(item["matched"], q)
                self.assertTrue(item["related"])
                self.assertTrue(item["answer"].strip())
                for source in item["sources"]:
                    self.assertTrue(source["url"].startswith("https://"))
                    self.assertTrue(source["publisher"] and source["title"])
                    origins.add(source["url"])
        self.assertGreaterEqual(len(origins), 8)

    def test_reworded_questions_and_places(self):
        for q, fact in [
            ("为什么时迁手里要拿条蛇？", "方向"),
            ("潮阳英歌的慢板和快板有什么区别", "长"),
            ("英歌一定要108人才能跳吗", "24"),
            ("七下锤是谁创作的？", "杨卫"),
            ("女生也能跳英歌吗？", "西门"),
            ("英歌舞是哪年入选非遗的？", "2006"),
            ("甲子英歌哪年入选国家非遗", "2011"),
            ("前棚与后棚有何不同", "小戏"),
            ("在哪里能看英歌博物馆", "铜盂"),
            ("头锤是谁", "头槌"),
            ("舞者手里的木棒是做什么用的", "槌"),
            ("英歌舞和水浒传有什么关系", "大名府"),
            ("花和尚是谁", "鲁智深"),
        ]:
            with self.subTest(q=q):
                r = answer_question(q)
                self.assertIn(fact, r["answer"])
                self.assertTrue(r["related"])

    def test_unknown_question_does_not_pick_random_formation(self):
        for q in ["为什么天是蓝色的", "为什么", "什么区别", "明天会下雨吗", "英歌舞的门票要多少钱"]:
            with self.subTest(q=q):
                self.assertIsNone(answer_question(q)["matched"])

    def test_followup_uses_only_supplied_context(self):
        history = [{"question": "谁编的七下槌？", "answer": "杨卫编创了七下槌。"}]
        self.assertIn("1991", answer_question("那是哪一年呢？", history)["answer"])
        self.assertIsNone(answer_question("那是哪一年呢？")["matched"])
        self.assertIn("西门", answer_question("女孩可以跳吗", history)["answer"])
