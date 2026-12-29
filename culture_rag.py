"""小型中文资料库的本地检索。以完整问答或图谱条目为单位，不需要向量服务。"""
from collections import Counter
from math import log1p
import re

from culture_kb import NODES, NODE_BY_ID, QA_BANK
from culture_materials import ARTICLES


def normalize(text):
    return re.sub(r"[^\w]", "", text.lower()).replace("锤", "槌").replace("女孩", "女生")


def _grams(text):
    s = normalize(text)
    return [s[i:i + 2] for i in range(len(s) - 1)]


# 用领域实体做入口，避免“历史”“框架”“对称”等普通词误触发检索。
_ANCHORS = set("""英歌 战舞 鹰歌 秧歌 傩舞 傩文化 舞蛇 拿蛇 拿条蛇 耍蛇 布蛇 前棚 后棚 前后棚
双槌 击槌 撩击 七下槌 七下棰 7下槌 槌花 短槌 长槌 头槌 二槌 棒槌 舞槌 水浒 梁山好汉 大名府
八卦阵 双龙出海 麦穗花 田螺阵 领舞 慢板 中板 快板 巡游 勾脸 提颠步 锣鼓 鼓上蚤 黑旋风 花和尚 两根木棒
鼓手宋江 红脸 黑脸 鼓点 英雄衣 英歌队 杨卫 燕青 阮小七 仁记巷 三十六天罡 铜盂""".split())
_ANCHORS.update(n["name"] for n in NODES if n["category"] in {"roles", "action"})
_TITLES = {normalize(item["q"]) for item in (*QA_BANK, *ARTICLES)}
_PLACES = ("潮阳", "普宁", "潮汕", "甲子", "陆丰")
_FILLER = re.compile(r"请问|告诉我|想知道|为什么|有什么|什么|怎么|如何|的人|是谁|一下|怎样|介绍|可以|这个|几个|哪个")
_FOLLOW = re.compile(
    r"^(?:那么|那|请问)?(?:他|她|它|这|那|该)(?:们|个|种|里|些|支)?(?:是|的|有|在|叫|哪|怎么|为什么|还|呢|又|和|跟|能|用|做|拿|擅长|当时|多大)"
    r"|^(?:那么|那|请)?(?:是哪一?年|哪一?年|什么时候|为什么|还有|然后|怎么区分|怎么练|怎么跳|"
    r"具体点|展开说|再讲|详细|继续|举个例子|说得简单)(?:介绍|讲讲|解释|说说|说|讲|点|一点|一下|呢|吗|吧)*$"
)


def _build():
    records = []
    for item in [*QA_BANK, *ARTICLES]:
        records.append((item["q"], item["a"], item["keys"], item["nodes"], item.get("sources", [])))
    for node in NODES:
        records.append((node["name"], node["summary"] + "\n" + node["detail"],
                        node.get("aliases", []) + node.get("tags", []), [node["id"]], []))
    index, df = [], Counter()
    for title, text, tags, nodes, sources in records:
        keys = {normalize(t) for t in [title, *tags]} - {""}
        freq = Counter(_grams(title + " " + text))
        df.update(freq.keys())
        index.append((title, text, keys, nodes, sources, freq))
    avg = sum(row[-1].total() for row in index) / len(index)
    idf = {g: log1p((len(index) - n + .5) / (n + .5)) for g, n in df.items()}
    return index, avg, idf


_INDEX, _AVG, _IDF = _build()


def _rank(query):
    grams = {g for part in _FILLER.split(query) for g in _grams(part)}
    specific = grams - {"英歌", "歌舞"}
    ranked = []
    for title, text, keys, nodes, sources, freq in _INDEX:
        # BM25 字符二元组检索正文，标题、角色别名和专有词额外加权。
        k = 1.2 * (.25 + .75 * freq.total() / _AVG)
        score = sum(_IDF[g] * freq[g] * 2.2 / (freq[g] + k) for g in grams & freq.keys())
        matched = [word for word in keys if len(word) >= 2 and word in query
                   and word not in {"为什么", "这么多", "变化", "不同", "区别", "含义"}]
        if not matched and not (specific & freq.keys()):
            continue
        score += sum(min(5, len(w)) * 2 for w in matched)
        if normalize(title) == query:
            score += 20
        if score >= 3:
            ranked.append((score, title, text, nodes, sources))
    return sorted(ranked, key=lambda row: -row[0])


def _topic(q):
    if "英歌" in q or q in _TITLES:
        return True
    if re.search(r"模型|deepseek|chatgpt|你是谁|你叫什么", q):
        return False
    if any(word in q for word in _ANCHORS):
        return True
    if sum(place in q for place in _PLACES) >= 2 or re.search(r"(?:舞者|舞队|队员).*(?:木棒|木棍|槌|脸谱)", q):
        return True
    return bool(re.fullmatch(
        r"(?:那|请问|介绍一下|说说|讲讲)?(?:潮阳|普宁|潮汕|甲子|陆丰)?"
        r"(?:女生|女孩|女子|男生|小孩|舞者|演员|服饰|服装|脸谱|队形|非遗|传承人|阵法|舞棒|木棒|道具)"
        r"(?:也能跳吗|可以跳吗|能跳吗|怎么画|有什么含义|有哪些|怎么分|是什么|呢|吗)?", q))


def retrieve(question, history):
    """独立问题先判主题，指代追问只沿用未切换话题的最近语境。"""
    q = normalize(question)
    follow = _FOLLOW.search(q) and not re.search(r"模型|你是谁|deepseek", q)
    if follow:
        for turn in reversed(history):
            prior = normalize(turn["question"])
            if _topic(prior):
                q = prior + q
                break
            if not _FOLLOW.search(prior):
                break
    if not _topic(q):
        return [], [], []
    ranked = _rank(q)
    if not ranked:
        return [], [], []
    passages, links, ids = [], {}, {}
    for score, title, body, nodes, sources in ranked[:5]:
        if score < min(10, ranked[0][0] * .55):
            break
        passages.append(title + "\n" + body)
        for node_id in nodes:
            ids[node_id] = NODE_BY_ID[node_id]
        for s in sources:
            links[s["url"]] = s
    # 问答条目同时指向图谱，补上这些节点的完整正文，而非只发摘要。
    related = list(ids.values())[:6]
    for node in related:
        passage = node["name"] + "\n" + node["summary"] + "\n" + node["detail"]
        if passage not in passages:
            passages.append(passage)
    return passages, related, list(links.values())
