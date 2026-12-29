"""回归启动与依赖选择。测试不安装依赖，也不打开真实浏览器。"""
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread
import unittest
from unittest.mock import patch

import app
import check_runtime


class StartupTests(unittest.TestCase):
    def test_gpu_environment_does_not_get_cpu_wheel(self):
        with patch("importlib.metadata.version", return_value="1.32.0"):
            deps = check_runtime.install_specs()
        self.assertIn("onnxruntime-gpu==1.32.0", deps)
        self.assertNotIn("onnxruntime==1.32.0", deps)
        self.assertIn("soxr==1.2.0", deps)

    def test_new_environment_keeps_cpu_default(self):
        from importlib.metadata import PackageNotFoundError
        with patch("importlib.metadata.version", side_effect=PackageNotFoundError):
            deps = check_runtime.install_specs()
        self.assertIn("onnxruntime==1.32.0", deps)
        self.assertFalse(any(s.startswith("onnxruntime-gpu") for s in deps))

    def test_reopen_only_this_site(self):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(self.server.body)

            def log_message(self, *args):
                pass

        with HTTPServer(("127.0.0.1", 0), Handler) as server:
            host, port = server.server_address
            worker = Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                server.body = b"some other service"
                self.assertFalse(app.is_our_site(host, port))
                server.body = (app.ROOT / "index.html").read_bytes()
                self.assertTrue(app.is_our_site(host, port))
            finally:
                server.shutdown()
                worker.join(2)

    def test_second_launch_opens_existing_site_without_loading_models(self):
        with patch("app.socket.socket") as sock, patch("app.is_our_site", return_value=True), \
                patch("app.webbrowser.open", return_value=True) as browser, \
                patch("app.get_analyzer", side_effect=AssertionError("不能重复加载模型")):
            sock.return_value.__enter__.return_value.connect_ex.return_value = 0
            app.main()
            browser.assert_called_once_with("http://127.0.0.1:7865")
