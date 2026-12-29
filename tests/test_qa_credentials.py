"""Use dummy input and an in-memory Win32 stand-in. Never access user credentials."""
import ctypes
import sys
import unittest
from unittest.mock import patch

import deepseek_credentials as credentials


class MemoryVault:
    def __init__(self):
        self.raw = None

    def CredWriteW(self, record, flags):
        self.target = record.TargetName
        self.kind = record.Type
        self.persist = record.Persist
        self.raw = ctypes.string_at(record.CredentialBlob, record.CredentialBlobSize)
        return True

    def CredReadW(self, target, kind, flags, result):
        if self.raw is None or (target, kind) != (self.target, self.kind):
            return False
        self.buffer = ctypes.create_string_buffer(self.raw)
        self.record = credentials._Credential(
            CredentialBlob=ctypes.addressof(self.buffer), CredentialBlobSize=len(self.raw)
        )
        result[0] = ctypes.pointer(self.record)
        return True

    def CredFree(self, pointer):
        self.record = self.buffer = None


class CredentialTests(unittest.TestCase):
    def setUp(self):
        self.vault = MemoryVault()
        self.enterContext(patch.object(credentials, "_api", return_value=self.vault))
        self.env = self.enterContext(patch.object(credentials.os, "getenv", return_value=""))

    def test_save_replace_and_reread_without_restart(self):
        self.assertEqual(credentials.read_api_key(), "")
        credentials.save_api_key("  test-only-1  ")
        self.assertEqual(self.vault.target, "YingGeVision/DeepSeek")
        self.assertEqual((self.vault.kind, self.vault.persist), (1, 2))
        self.assertEqual(self.vault.raw, "test-only-1".encode("utf-16-le"))
        self.assertEqual(credentials.read_api_key(), "test-only-1")
        self.assertIsNone(self.vault.buffer)
        credentials.save_api_key("test-only-2")
        self.assertEqual(credentials.read_api_key(), "test-only-2")

    def test_unavailable_windows_store_and_environment_override(self):
        with patch.object(credentials, "_api", side_effect=OSError):
            self.assertEqual(credentials.read_api_key(), "")
            self.env.side_effect = lambda name, default="": (
                "  from-env  " if name == "DEEPSEEK_API_KEY" else default
            )
            self.assertEqual(credentials.read_api_key(), "from-env")

    def test_bad_input_does_not_replace_a_working_entry(self):
        credentials.save_api_key("test-only-1")
        for invalid in (" ", "a\r\nb", "two words", "密钥", "x" * 1281):
            with self.assertRaises(ValueError):
                credentials.save_api_key(invalid)
        self.assertEqual(credentials.read_api_key(), "test-only-1")

    @unittest.skipUnless(sys.platform == "win32", "Windows configuration window")
    def test_hidden_dialog_masks_input_and_clears_it_after_save(self):
        import tkinter as tk
        from tkinter import ttk
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        credentials.build_form(root)
        controls = [c for frame in root.winfo_children() for c in frame.winfo_children()]
        entry = next(c for c in controls if isinstance(c, ttk.Entry))
        save = next(c for c in controls if isinstance(c, ttk.Button) and "保存" in c["text"])
        self.assertTrue(entry["show"])
        entry.insert(0, "test-only-ui")
        save.invoke()
        self.assertEqual(entry.get(), "")
        self.assertEqual(credentials.read_api_key(), "test-only-ui")
        self.assertNotIn("test-only-ui", str([c["text"] for c in controls if isinstance(c, ttk.Label)]))
