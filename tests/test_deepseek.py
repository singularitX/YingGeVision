"""只模拟外部鉴权与网络，覆盖真实 Flask 路由和本地检索。"""
import unittest
from unittest.mock import patch

import requests

import app


class DeepSeekTests(unittest.TestCase):
    def setUp(self):
        self.client = app.app.test_client()
        self.key = self.enterContext(patch("deepseek_credentials.read_api_key", return_value="test-only"))
        self.http = self.enterContext(patch("requests.post"))
        self.get = self.enterContext(patch("requests.get"))
        self.http.return_value.status_code = 200
        self.http.return_value.json.return_value = {
            "choices": [{"message": {"content": "来自在线模型的讲解。", "reasoning_content": "不应显示"}}]
        }

    def ask(self, q="女生能跳英歌吗", **kwargs):
        r = self.client.post("/api/culture/ask", json={"question": q, **kwargs})
        self.assertEqual(r.status_code, 200)
        self.assertNotIn("test-only", r.get_data(as_text=True))
        return r.get_json()

    def test_online_passes_matched_materials_and_recent_turn(self):
        history = [{"question": "谁编的七下槌？", "answer": "杨卫。"}]
        data = self.ask("那是哪一年呢？", history=history)
        self.assertEqual(data["mode"], "deepseek")
        self.assertEqual(data["answer"], "来自在线模型的讲解。")
        self.assertTrue(data["sources"][0]["url"].endswith("/1244.html"))
        args, kw = self.http.call_args
        self.assertEqual(args[0], "https://api.deepseek.com/chat/completions")
        self.assertEqual(kw["headers"]["Authorization"], "Bearer test-only")
        self.assertFalse(kw["allow_redirects"])
        self.assertLessEqual(kw["timeout"][0], 5)
        self.assertLessEqual(kw["timeout"][1], 20)
        body = kw["json"]
        self.assertEqual(body["model"], "deepseek-flash")
        self.assertEqual(body["thinking"]["type"], "disabled")
        self.assertIn("1991", str(body["messages"]))
        self.assertNotIn("西门女子", str(body["messages"]))
        self.assertIn("谁编的七下槌", str(body["messages"]))
        self.assertEqual(body["messages"][-1]["content"], "那是哪一年呢？")

    def test_local_mode_and_no_key_do_not_contact_provider(self):
        item = self.ask(offline=True)
        self.assertEqual(item["mode"], "local")
        self.assertIn("西门", item["answer"])
        self.key.return_value = ""
        item = self.ask()
        self.assertEqual(item["mode"], "local")
        self.assertTrue(item["notice"])
        self.assertEqual(self.client.get("/api/culture/qa/status").json["state"], "unconfigured")
        self.http.assert_not_called()

    def test_failures_are_safe_and_next_request_recovers(self):
        for code in (401, 402, 429, 503, 307):
            self.http.return_value.status_code = code
            data = self.ask()
            self.assertEqual(data["mode"], "local")
            self.assertTrue(data["notice"])
            self.assertIn("西门", data["answer"])
        self.http.return_value.status_code = 200
        for exc in [requests.Timeout("test-only"), requests.ConnectionError("test-only")]:
            self.http.side_effect = exc
            self.assertEqual(self.ask()["mode"], "local")
        self.http.side_effect = None
        self.assertEqual(self.ask()["mode"], "deepseek")

    def test_invalid_model_reply_does_not_replace_local_answer(self):
        for reply in [None, {"choices": []}, {"choices": [{"message": {"content": "   "}}]},
                      {"choices": [{"message": {"content": 111}}]}, {"error": "test-only"}]:
            self.http.return_value.json.return_value = reply
            data = self.ask()
            self.assertEqual(data["mode"], "local")
            self.assertIn("西门", data["answer"])

    def test_startup_only_checks_models_and_does_not_disclose_credentials(self):
        import deepseek_qa
        self.get.return_value.status_code = 200
        self.get.return_value.json.return_value = {"data": [{"id": "deepseek-flash"}]}
        deepseek_qa.startup_check().join(3)
        self.assertEqual(self.get.call_args.args[0], "https://api.deepseek.com/models")
        data = self.client.get("/api/culture/qa/status").json
        self.assertEqual(data["state"], "ready")
        self.assertNotIn("test-only", str(data))
        self.http.assert_not_called()

    def test_invalid_or_cross_site_request_cannot_spend_tokens(self):
        path = "/api/culture/ask"
        for invalid in ["   ", "字" * 501, 12, [], None]:
            self.assertEqual(self.client.post(path, json={"question": invalid}).status_code, 400)
        for invalid in [[], {"question":"问", "history":[{}]}, {"question":"问", "offline":"false"}]:
            self.assertEqual(self.client.post(path, json=invalid).status_code, 400)
        self.assertEqual(self.client.post(path, data='{"question":"hello"}', content_type="text/plain").status_code, 415)
        for h in ({"Origin": "https://example.org"}, {"Host": "example.org"}):
            self.assertEqual(self.client.post(path, json={"question":"英歌舞"}, headers=h).status_code, 403)
        self.http.assert_not_called()
