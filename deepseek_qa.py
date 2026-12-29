"""文化问答的在线增强。先取本地答案，外部服务失败时仍可阅读。"""
from __future__ import annotations

import threading

import requests

import deepseek_credentials
from culture_engine import answer_question

MODEL = "deepseek-flash"
API = "https://api.deepseek.com"
MISSING = "当前使用本地资料。启用在线问答时，Windows 可运行「配置DeepSeek.cmd」，macOS 可设置 DEEPSEEK_API_KEY。"
OFFLINE = "暂时无法连接 DeepSeek，已使用本地资料。"
ERRORS = {
    401: "DeepSeek 密钥未通过验证，请重新配置。本次使用本地资料。",
    402: "DeepSeek 余额不足，本次使用本地资料。",
    429: "DeepSeek 请求较多，本次使用本地资料，稍后可再试。",
}
_state = ("configured", "")
_lock = threading.Lock()


def status():
    if not deepseek_credentials.read_api_key():
        state, notice = "unconfigured", MISSING
    else:
        with _lock:
            state, notice = _state
    return {"ok": True, "model": MODEL, "state": state, "notice": notice}


def _probe(key):
    global _state
    result = ("unavailable", OFFLINE)
    try:
        reply = requests.get(
            API + "/models", headers={"Authorization": "Bearer " + key},
            timeout=(3, 5), allow_redirects=False,
        )
        if reply.status_code == 200:
            if any(m.get("id") == MODEL for m in reply.json()["data"]):
                result = ("ready", "")
        else:
            result = ("unavailable", ERRORS.get(reply.status_code, OFFLINE))
    except (requests.RequestException, ValueError, TypeError, AttributeError, KeyError):
        pass
    with _lock:
        # 探测结果不能覆盖更晚的真实问答结果。
        if _state[0] == "checking":
            _state = result


def startup_check():
    """启动只查询模型列表，不发送测试对话，也不阻塞网站。"""
    global _state
    key = deepseek_credentials.read_api_key()
    if not key:
        return None
    with _lock:
        _state = ("checking", "")
    worker = threading.Thread(target=_probe, args=(key,), daemon=True, name="qa-models")
    worker.start()
    return worker


def _messages(question, history, local):
    guide = (
        "你是潮汕英歌舞展陈馆的讲解员。用简体中文直接回答，先说结论，再给具体例子，"
        "通常 100 至 250 字，使用纯文本。只回答英歌舞、相关人物及地方民俗问题。"
        "以下是本地检索出的参考资料，优先采用。区分地方与队伍、传说与史实，"
        "不要把一支队伍的做法概括到所有地区。没有依据就说明不确定，不编造出处、"
        "日期或演出信息，不输出链接，资料链接由网站提供。对话记录只作语境。"
    )
    passages = []
    if local["matched"]:
        passages.append(local["matched"] + "：" + local["answer"])
        passages.extend(n["name"] + "：" + n["summary"] for n in local["related"][:3])
        passages.extend(s["publisher"] + "《" + s["title"] + "》" for s in local["sources"])
    messages = [{"role": "system", "content": guide + "\n" + "\n".join(passages or ["无直接匹配的本地材料。"])}]
    for turn in history:
        messages.append({"role": "user", "content": turn["question"]})
        messages.append({"role": "assistant", "content": turn["answer"]})
    messages.append({"role": "user", "content": question})
    return messages


def ask(question, history=(), offline=False):
    global _state
    result = answer_question(question, history)
    if offline:
        return result
    key = deepseek_credentials.read_api_key()
    if not key:
        return {**result, "notice": MISSING}

    # 每次自动提问都重新尝试，联网或更换密钥后无需重启。
    notice = OFFLINE
    try:
        reply = requests.post(
            API + "/chat/completions",
            headers={"Authorization": "Bearer " + key},
            json={"model": MODEL, "messages": _messages(question, history, result),
                  "thinking": {"type": "disabled"}, "stream": False, "max_tokens": 700},
            timeout=(3.1, 18), allow_redirects=False,
        )
        if reply.status_code == 200:
            content = reply.json()["choices"][0]["message"]["content"]
            if isinstance(content, str) and content.strip():
                with _lock:
                    _state = ("ready", "")
                return {**result, "answer": content.strip(), "mode": "deepseek"}
            notice = "DeepSeek 暂未返回文字，本次使用本地资料。"
        else:
            notice = ERRORS.get(reply.status_code, OFFLINE)
    except (requests.RequestException, ValueError, TypeError, KeyError, IndexError):
        pass
    with _lock:
        _state = ("unavailable", notice)
    return {**result, "notice": notice}
