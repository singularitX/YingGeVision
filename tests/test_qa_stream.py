"""在线接口只模拟上游请求。校验首块、完成、断流和资料选择。"""
import json
import unittest
from unittest.mock import patch

import requests

import app
from culture_engine import culture_bundle
from culture_kb import NODE_BY_ID
from culture_rag import retrieve


class StreamTests(unittest.TestCase):
    def setUp(self):
        self.client = app.app.test_client()
        self.enterContext(patch("deepseek_credentials.read_api_key", return_value="test-only"))
        self.post = self.enterContext(patch("requests.post"))
        self.reply = self.post.return_value
        self.reply.status_code = 200
        self.reply.json.return_value = {"choices": [{"message": {"content": "回答"}}]}

    def send(self, q, **options):
        return self.client.post("/api/culture/ask", json={"question": q, **options})

    def test_no_culture_context_for_general_questions(self):
        history = [{"question": "介绍英歌舞", "answer": "起源有不同说法。"}]
        for text in ("那你是什么模型？", "为什么天空是蓝色的", "yggug", "帮我介绍 Python 的历史", "那三角形的面积怎么算？"):
            with self.subTest(text=text):
                data = self.send(text, history=history).get_json()
                self.assertEqual(data["related"], [])
                self.assertEqual(data["sources"], [])
                system = self.post.call_args.kwargs["json"]["messages"][0]["content"]
                self.assertIn("DeepSeek V4.1 Flash", system)
                self.assertNotIn("英歌", system)

    def test_retrieval_expands_multiple_complete_nodes(self):
        self.send("比较潮阳英歌和普宁英歌的区别")
        body = self.post.call_args.kwargs["json"]["messages"][0]["content"]
        for node_id in ("school_chaoyang", "school_puning"):
            self.assertIn(NODE_BY_ID[node_id]["detail"], body)
        self.assertNotIn(NODE_BY_ID["role_wusong"]["detail"], body)
        self.send("什么是前棚和后棚？时迁手里的蛇有什么用？")
        body = self.post.call_args.kwargs["json"]["messages"][0]["content"]
        self.assertIn("小戏", body)
        self.assertIn("蛇头朝地", body)

    def test_topic_filter_and_followup(self):
        for q in ("Flask 和 Django 是什么框架", "镜面对称是什么意思", "怎样把衣服洗干净", "巴黎有多少人"):
            self.assertEqual(retrieve(q, []), ([], [], []), q)
        for q in ("谁在领舞？", "前棚和后棚", "什么是槌花？", "何时看巡游？"):
            self.assertTrue(retrieve(q, [])[0], q)
        passages, _, _ = retrieve("他的脸谱有什么特点", [{"question": "时迁是谁？"}])
        self.assertIn("蛇形", "".join(passages))
        passages, _, sources = retrieve("拿蛇的人是谁", [])
        self.assertNotIn("七下槌", "".join(passages))
        self.assertEqual(len(sources), 1)

    def test_each_suggested_question_retrieves_its_entire_text(self):
        from culture_engine import answer_question
        for q in culture_bundle()["qa_examples"]:
            with self.subTest(q=q):
                context, _, sources = retrieve(q, [])
                self.assertIn(answer_question(q)["answer"], "\n".join(context))
                self.assertTrue(all(s in sources for s in answer_question(q)["sources"]))

    def test_switching_topics_and_named_people(self):
        history = [{"question": "七下槌是谁编的", "answer": "杨卫。"}]
        for q in ("详细介绍 Python", "继续讲量子力学", "什么时候去北京旅游最好", "详细讲一下苹果手机"):
            self.assertEqual(retrieve(q, history), ([], [], []), q)
        for q in ("杨卫是谁", "详细讲讲", "他当时多大", "他是哪年编的"):
            with self.subTest(q=q):
                context, _, sources = retrieve(q, [] if "杨卫" in q else history)
                self.assertIn("1991", "".join(context))
                self.assertTrue(any(s["url"].endswith("/1244.html") for s in sources))

    def test_identity_and_general_questions_when_forced_offline(self):
        for q in ("你是什么模型", "那你是什么模型呢"):
            r = self.send(q, history=[{"question":"什么是英歌舞", "answer":"群舞"}], offline=True)
            self.assertIn("DeepSeek V4.1 Flash", r.json["answer"])
            self.assertIn("本地", r.json["answer"])
            self.assertEqual(r.json["related"], [])
        self.post.assert_not_called()

    def test_stream_exposes_first_chunk_before_end(self):
        seen = []
        def provider():
            yield b": keepalive"
            yield b'data: {"choices":[{"delta":{"reasoning_content":"hidden"}}]}'
            yield 'data: {"choices":[{"delta":{"content":"第一"}}]}'.encode()
            seen.append("continued")
            yield 'data: {"choices":[{"delta":{"content":"段\\n第二段"}}]}'.encode()
            yield b'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}'
            yield b"data: [DONE]"
        self.reply.iter_lines.return_value = provider()
        with self.send("你好", stream=True) as res:
            self.assertEqual(res.mimetype, "application/x-ndjson")
            self.assertTrue(self.post.call_args.kwargs["stream"])
            self.assertTrue(self.post.call_args.kwargs["json"]["stream"])
            chunks = iter(res.response)
            self.assertEqual(json.loads(next(chunks))["delta"], "第一")
            self.assertEqual(seen, [])
            rest = [json.loads(chunk) for chunk in chunks]
            self.assertEqual(rest[0]["delta"], "段\n第二段")
            self.assertEqual(rest[-1]["mode"], "deepseek")
            self.assertTrue(rest[-1]["done"])
            self.assertEqual(rest[-1]["answer"], "第一段\n第二段")
        self.reply.close.assert_called()

    def test_cut_stream_is_not_silently_completed(self):
        self.reply.iter_lines.return_value = [b'data: {"choices":[{"delta":{"content":"partial"}}]}']
        data = self.send("七下槌", stream=True).data.splitlines()
        last = json.loads(data[-1])
        self.assertTrue(last.get("interrupted"))
        self.assertEqual(last["answer"], "partial")

    def test_offline_and_timeout_use_complete_local_result(self):
        for offline in (True, False):
            self.post.side_effect = requests.Timeout("test-only")
            r = self.send("时迁手里的蛇有什么用", stream=True, offline=offline)
            data = json.loads(r.data)
            self.assertTrue(data.get("done"))
            self.assertEqual(data["mode"], "local")
            self.assertIn("方向", data["answer"])
            self.assertNotIn("test-only", str(data))
        self.assertEqual(self.post.call_count, 1)
        self.assertEqual(self.send("hi", stream="false").status_code, 400)
