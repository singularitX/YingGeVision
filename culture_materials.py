"""英歌文化问答资料。正文为本地摘要，出处供查阅，离线检索无需访问原站。"""

_CHAOYANG = {
    "publisher": "中国非物质文化遗产网",
    "title": "英歌（潮阳英歌）",
    "url": "https://www.ihchina.cn/project_details/12901.html",
}
_PUNING = {
    "publisher": "中国非物质文化遗产网",
    "title": "英歌（普宁英歌）",
    "url": "https://www.ihchina.cn/project_details/12902.html",
}
_JIAZI = {
    "publisher": "中国非物质文化遗产网",
    "title": "英歌（甲子英歌）",
    "url": "https://www.ihchina.cn/project_details/12903.html",
}
_SHANTOU = {
    "publisher": "汕头市政府网站",
    "title": "为何被誉为“中华战舞”？潮汕英歌舞春节“霸屏”火出圈",
    "url": "https://www.shantou.gov.cn/stszcwyh/zwgk/gzdt/content/post_2181299.html",
}
_SHANWEI = {
    "publisher": "汕尾市人民政府",
    "title": "国家级非遗之甲子英歌",
    "url": "https://www.shanwei.gov.cn/slhwz/zjsw/content/post_1104466.html",
}
_FUMEI = {
    "publisher": "广州日报",
    "title": "槌花翻飞 猛虎下山“凶起来”",
    "url": "https://gzdaily.dayoo.com/h5/html5/2025-04/24/content_874_885105.htm",
}

ARTICLES = [
    {
        "q": "时迁手里的蛇有什么用",
        "a": "时迁走在队伍前面探路，手里的道具蛇能给后面的队员指方向。"
             "有的队伍还用哨声提示跑动、停步或换招。比如领队突然蹲下、蛇头朝地，"
             "两列队员就停下来，转身面对面击槌。各队的信号约定会有差别。",
        "keys": ["时迁", "舞蛇", "道具蛇", "布蛇", "拿蛇", "拿条蛇", "蛇头", "吹哨", "哨子", "哨声", "探路"],
        "nodes": ["role_shiqian", "form_list"],
        "sources": [_SHANTOU],
    },
    {
        "q": "英歌舞和《水浒传》有什么关系",
        "a": "许多英歌队把《水浒传》里的故事搬到街头。比如普宁英歌常演梁山好汉攻打大名府，"
             "队员画上人物脸谱，挥动双槌，变换队形来表现攻城的场面。"
             "在一些队伍里，还能看到李逵、关胜和“花和尚”鲁智深等人物。",
        "keys": ["水浒", "梁山", "大名府", "攻城", "好汉", "花和尚", "鲁提辖", "鲁达"],
        "nodes": ["story_daming", "school_puning", "role_luzhishen"],
        "sources": [
            _PUNING, _SHANTOU,
            {
                "publisher": "平凉市文体广电和旅游局",
                "title": "侠义平凉：渭州英雄何止鲁提辖",
                "url": "https://wlj.pingliang.gov.cn/xwdt/plwlxx/art/2025/art_48fdd99b3ab946a3bd56691f54f35565.html",
            },
        ],
    },
    {
        "q": "舞者为什么要敲两根木棒",
        "a": "这对短木棒叫英歌槌。舞者两手各握一支，跟着锣鼓交替挥动、碰击，槌声把舞步的节奏敲了出来。"
             "再看舞者手指拨动槌身，槌子转起来像一朵花，这就是“耍槌花”。",
        "keys": ["英歌槌", "英歌锤", "木棒", "木棍", "短棍", "棒槌", "棒子", "槌花", "耍槌", "敲棒"],
        "nodes": ["prop_chui", "music_ban", "action_xiongji"],
        "sources": [_CHAOYANG, _FUMEI],
    },
    {
        "q": "女生也能跳英歌吗",
        "a": "能。汕头潮阳就有西门女子英歌队，队员们一起练槌、排阵，也参加巡游和舞台演出。"
             "女子英歌的故事还可以取材于穆桂英挂帅、花木兰从军。",
        "keys": ["女生", "女孩", "女孩子", "女子", "女性", "姑娘", "只有男", "只能男", "西门", "穆桂英", "花木兰"],
        "nodes": ["school_chaoyang", "heritage_campus"],
        "sources": [
            {
                "publisher": "共青团汕头市委员会",
                "title": "女子英歌“不如男”？汕头95后女生霸气回应！",
                "url": "https://youth.shantou.gov.cn/youth/tqkd/202401/ec24b71d5c89465caf0e654d162eb2fa.shtml",
            },
        ],
    },
    {
        "q": "慢板、中板和快板怎么分",
        "a": "看潮阳英歌，可以先听鼓点，再看槌子。慢板常用较长的槌，三四下为一组，动作舒展。"
             "中板稍快，鼓点中会有停顿和延长。快板多用短槌，鼓点紧，队形一开一合，节奏也跟着变。",
        "keys": ["慢板", "中板", "快板", "板式", "快慢", "长槌", "短槌", "节奏", "鼓点"],
        "nodes": ["music_ban", "school_chaoyang", "prop_chui"],
        "sources": [_CHAOYANG],
    },
    {
        "q": "英歌队一定要凑齐 108 人吗",
        "a": "不用。以揭阳普宁为例，24 人、36 人、72 人和 108 人的队伍都有。"
             "有的队伍选 36 人，是为了呼应《水浒传》里的三十六天罡。看一场英歌，人数和队形都能有不同的安排。",
        "keys": ["108人", "一百零八", "多少人", "几个人", "几人", "人数", "编制", "36人", "72人", "天罡"],
        "nodes": ["school_puning", "story_daming", "form_list"],
        "sources": [_PUNING, _SHANTOU],
    },
    {
        "q": "英歌舞哪年入选国家级非遗",
        "a": "2006 年，汕头的潮阳英歌和揭阳的普宁英歌一同入选首批国家级非遗名录。"
             "2011 年，汕尾陆丰的甲子英歌作为扩展项目列入第三批名录。三者都归入传统舞蹈类的“英歌”项目，编号为 Ⅲ-8。",
        "keys": ["非遗", "非物质", "文化遗产", "名录", "入选", "列入", "项目编号", "国家级", "Ⅲ-8"],
        "nodes": ["heritage_ich", "school_chaoyang", "school_puning", "school_jiazi"],
        "sources": [_CHAOYANG, _PUNING, _JIAZI],
    },
    {
        "q": "前棚和后棚各演什么",
        "a": "在分前后棚的传统演出中，前棚先以锣鼓和英歌群舞开场，后棚接着演小戏或其他拿手节目。"
             "例如陆丰甲子英歌，舞队后面还有人边走边演《双竹槌》《双摇橹》等小戏。",
        "keys": ["前棚", "后棚", "前后棚", "小戏", "双竹槌", "双摇橹"],
        "nodes": ["yingge", "school_jiazi", "folk_festival"],
        "sources": [_CHAOYANG, _JIAZI],
    },
    {
        "q": "英歌队换动作时为什么要一起喊",
        "a": "整齐的吆喝让队员听得出什么时候换动作，也让围观的人感受到队伍的气势。"
             "例如甲子英歌换招前有八拍呼喊，头槌和二槌先领喊四拍，接下来的四拍大家一起回应。",
        "keys": ["吆喝", "呐喊", "呼喊", "喊声", "喊口号", "一起喊", "领喊", "八拍", "换招"],
        "nodes": ["school_jiazi", "music_emotion", "role_touchui", "role_erchui"],
        "sources": [_SHANWEI],
    },
    {
        "q": "怎样从脸谱认出时迁",
        "a": "看普宁南山英歌队的表演，可以留意眼睛、鼻子和嘴巴周围的彩绘。"
             "化妆师把这几处连起来画出蛇形，观众就容易认出时迁。同一支队里，燕青的脸谱有燕子，阮小七的脸谱有青蛙。",
        "keys": ["时迁脸谱", "认出时迁", "时迁的脸", "蛇形", "蛇纹", "燕青", "阮小七", "青蛙", "燕子"],
        "nodes": ["costume_face", "role_shiqian", "school_puning"],
        "sources": [
            {
                "publisher": "中国非物质文化遗产网",
                "title": "英歌舞“火”出圈，古老非遗实现华丽变身",
                "url": "https://www.ihchina.cn/art/detail/id/26621.html",
            },
        ],
    },
    {
        "q": "七下槌是谁编的",
        "a": "潮阳英歌代表性传承人杨卫在 1991 年编创了“七下槌”。"
             "他从小跟家人学英歌，15 岁已经掌握基本套路，18 岁当上领舞，后来又做了教练。",
        "keys": ["七下槌", "七下锤", "七下棰", "7下槌", "7下锤", "杨卫"],
        "nodes": ["school_chaoyang", "heritage_ich", "prop_chui"],
        "sources": [
            {
                "publisher": "中国非物质文化遗产网",
                "title": "杨卫",
                "url": "https://www.ihchina.cn/ccr_detail/1244.html",
            },
        ],
    },
    {
        "q": "哪些节日能看到英歌巡游",
        "a": "春节是潮汕英歌巡游的热闹时节。在陆丰甲子镇，元宵看灯、端午看龙舟、中秋赏月时，也有机会看到英歌队。"
             "每年具体在哪条街、几点开场，要看当地当次活动的安排。",
        "keys": ["节日", "节庆", "春节", "过年", "新年", "元宵", "端午", "中秋", "巡游", "何时表演", "何时演出"],
        "nodes": ["folk_festival", "school_jiazi"],
        "sources": [_SHANTOU, _JIAZI],
    },
    {
        "q": "去哪里看英歌博物馆",
        "a": "中国潮阳英歌博物馆在广东省汕头市潮阳区铜盂镇仁记巷。馆里分别陈列脸谱、哨子和服装。"
             "想在家看展，也可以找汕头职业技术学院建设的汕头市英歌舞数字艺术馆，在线了解阵法和道具。",
        "keys": ["博物馆", "艺术馆", "铜盂", "仁记巷", "看展", "线上展", "数字展", "实物展"],
        "nodes": ["school_chaoyang", "heritage_campus", "costume_face"],
        "sources": [
            {
                "publisher": "汕头市政府网站",
                "title": "走进汕头铜盂镇，探访中国潮阳英歌博物馆",
                "url": "https://www.shantou.gov.cn/hqsyq/hqxx/content/post_2430705.html",
            },
            {
                "publisher": "中国非物质文化遗产网",
                "title": "非遗正青春",
                "url": "https://www.ihchina.cn/news_1_details/30992.html",
            },
        ],
    },
]
