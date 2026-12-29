"""Windows 当前用户的 DeepSeek 凭据。网页和命令行参数均不接收密钥。"""
import ctypes as ct
from ctypes import wintypes as wt
import os


TARGET = "YingGeVision/DeepSeek"
ENV_NAME = "DEEPSEEK_API_KEY"
CRED_TYPE_GENERIC = 1
CRED_PERSIST_LOCAL_MACHINE = 2
CRED_MAX_CREDENTIAL_BLOB_SIZE = 2560


class _Credential(ct.Structure):
    _fields_ = [
        ("Flags", wt.DWORD), ("Type", wt.DWORD),
        ("TargetName", wt.LPWSTR), ("Comment", wt.LPWSTR),
        ("LastWritten", wt.FILETIME), ("CredentialBlobSize", wt.DWORD),
        ("CredentialBlob", ct.c_void_p), ("Persist", wt.DWORD),
        ("AttributeCount", wt.DWORD), ("Attributes", ct.c_void_p),
        ("TargetAlias", wt.LPWSTR), ("UserName", wt.LPWSTR),
    ]


def _api():
    if os.name != "nt":
        raise OSError("此系统没有 Windows 凭据管理器")
    api = ct.WinDLL("advapi32.dll", use_last_error=True, winmode=0x800)
    pointer = ct.POINTER(_Credential)
    api.CredReadW.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, ct.POINTER(pointer)]
    api.CredReadW.restype = wt.BOOL
    api.CredFree.argtypes = [ct.c_void_p]
    api.CredFree.restype = None
    api.CredWriteW.argtypes = [pointer, wt.DWORD]
    api.CredWriteW.restype = wt.BOOL
    return api


def _valid(value):
    return (0 < len(value) <= CRED_MAX_CREDENTIAL_BLOB_SIZE // 2
            and value.isascii() and value.isprintable() and " " not in value)


def read_api_key() -> str:
    """按请求读取，允许在网站运行时通过配置窗口更新密钥。"""
    value = os.getenv(ENV_NAME, "").strip()
    if _valid(value):
        return value
    try:
        api = _api()
        result = ct.POINTER(_Credential)()
        if not api.CredReadW(TARGET, CRED_TYPE_GENERIC, 0, ct.pointer(result)):
            return ""
        try:
            size = result.contents.CredentialBlobSize
            blob = result.contents.CredentialBlob
            if not blob or not 0 < size <= CRED_MAX_CREDENTIAL_BLOB_SIZE:
                return ""
            value = ct.string_at(blob, size).decode("utf-16-le").strip()
            return value if _valid(value) else ""
        finally:
            api.CredFree(result)
    except (OSError, UnicodeError):
        return ""


def save_api_key(value: str) -> None:
    value = value.strip()
    if not _valid(value):
        raise ValueError("请输入完整的 API Key，检查是否含有空格或换行。")
    api = _api()
    blob = ct.create_string_buffer(value.encode("utf-16-le"))
    record = _Credential(
        Type=CRED_TYPE_GENERIC, TargetName=TARGET, UserName="DeepSeek",
        Persist=CRED_PERSIST_LOCAL_MACHINE, CredentialBlob=ct.addressof(blob),
        CredentialBlobSize=ct.sizeof(blob) - 1,  # 去除 create_string_buffer 追加的末尾零字节。
    )
    try:
        if not api.CredWriteW(record, 0):
            raise ct.WinError(ct.get_last_error())
    finally:
        ct.memset(ct.addressof(blob), 0, ct.sizeof(blob))


def build_form(root):
    from tkinter import ttk

    root.title("文化问答 · DeepSeek 配置")
    root.resizable(False, False)
    frame = ttk.Frame(root, padding=24)
    frame.pack()
    ttk.Label(frame, text="DeepSeek API Key", font=("Microsoft YaHei UI", 13, "bold")).grid(
        row=0, column=0, columnspan=2, sticky="w")
    ttk.Label(frame, text="仅保存在当前用户的 Windows 凭据管理器中。\n重新保存会替换此前配置的密钥。").grid(
        row=1, column=0, columnspan=2, sticky="w", pady=(8, 12))
    entry = ttk.Entry(frame, width=48, show="●", exportselection=False)
    entry.grid(row=2, column=0, columnspan=2, sticky="ew", ipady=5)
    feedback = ttk.Label(frame, wraplength=360)
    feedback.grid(row=3, column=0, columnspan=2, sticky="w", pady=12)
    entry.focus_set()

    def save(event=None):
        try:
            save_api_key(entry.get())
        except ValueError as exc:
            feedback.configure(text=str(exc), foreground="#982518")
            return
        except OSError:
            feedback.configure(text="保存失败，请检查 Windows 凭据管理器是否可用。", foreground="#982518")
            return
        entry.delete(0, "end")
        text = "已保存。回到文化问答发送问题即可。"
        if _valid(os.getenv(ENV_NAME, "").strip()):
            text = "已保存。当前环境中的 DEEPSEEK_API_KEY 优先使用。"
        feedback.configure(text=text, foreground="#216343")

    ttk.Button(frame, text="关闭", command=root.destroy).grid(row=4, column=0, sticky="e")
    ttk.Button(frame, text="保存到 Windows", command=save).grid(row=4, column=1, padx=(10, 0))
    frame.columnconfigure(0, weight=1)
    entry.bind("<Return>", save)
    root.bind("<Escape>", lambda event: root.destroy())


if __name__ == "__main__":
    import tkinter as tk

    window = tk.Tk()
    build_form(window)
    window.mainloop()
