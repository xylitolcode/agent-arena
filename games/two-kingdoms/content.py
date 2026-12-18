"""双王共治（two-kingdoms）内容表：文案、牌堆、王命、人物、事件、结局。

只放数据与极少的展示辅助（describe_option / option_cost_card），不放对局逻辑；
内核只认 id 与效果字段。数值与文案以 docs/designs/two-kingdoms-v1.md v0.2 为准。
"""
from __future__ import annotations

GAME_NAME = "双王共治"

# ---- 全局常量 -------------------------------------------------------------
MAX_COURTS = 40
HAND_CAP = 6
PLAYS_PER_TURN = 2
DEBT_TOTAL = 20          # 圣债点数
GOLD_PER_DEBT = 2        # 1 张金币抵 2 点债
DRIFT_EVERY = 3          # 每第 3 个朝会王意 +1
MAX_TABLE_EDICTS = 2     # 桌上同时最多 2 张王命
REVEAL_COURTS = tuple(range(1, 35, 3))  # 1,4,7,...,34 共 12 张
EDICT_POOL_FIRST = "R00"
EDICT_POOL_DRAW = 11
POOL_EVENT_CHANCE = 0.5
ALCHEMY_SUCCESS_CHANCE = 0.5
HISTORY_KEEP = 120

SIDES = ("inner", "outer")
SIDE_LABEL = {"inner": "内务", "outer": "外务"}
ROLES = ("掌玺大臣", "护国元帅")
ROLE_SIDE = ("inner", "outer")

TRACKS = ("民心", "军心", "国库", "圣眷", "王意")
TRACK_MAX = 10
TRACK_MIN = 0
START_TRACKS = {"民心": 5, "军心": 5, "国库": 5, "圣眷": 5, "王意": 2}

DEBT_CARD = "金币"
INNER_DECK = {"金币": 11, "粮草": 5, "工匠": 3, "人情": 3, "药草": 2}
OUTER_DECK = {"兵员": 7, "密探": 5, "军粮": 4, "佣兵": 4, "使节": 3, "囚犯": 1}

# ---- 王命卡池（16 张，每局 R00 固定 + 其余 15 抽 11）------------------------
EDICTS = {
    "R00": {
        "title": "登基周年", "category": "—", "days": 4,
        "text": "朕登基一周年，举国同庆——别让朕丢脸。",
        "inner": ("金币",), "outer": ("兵员",),
        "reward": {"王意": -1},
    },
    "R01": {
        "title": "长廊烤全牛", "category": "奢宴", "days": 4,
        "text": "朕要吃一头能塞满整条长廊的烤牛，配乐师二十名。",
        "inner": ("金币", "粮草"), "outer": ("使节",),
        "reward": {"王意": -1},
    },
    "R02": {
        "title": "边旗挂城门", "category": "征伐", "days": 5,
        "text": "阿兹兰人又在边境放羊——把他们的旗子挂到城门口去。",
        "inner": ("粮草",), "outer": ("兵员", "兵员", "军粮"),
        "reward": {"王意": -1, "军心": 1},
    },
    "R03": {
        "title": "三颗脑袋", "category": "血祭", "days": 4,
        "text": "朕夜里睡不着，需要三颗脑袋入药。",
        "inner": ("人情",), "outer": ("囚犯", "密探"),
        "reward": {"王意": -2, "民心": -1},
    },
    "R04": {
        "title": "比教廷还高的钟楼", "category": "虚荣", "days": 6,
        "text": "朕要一座比教廷还高的钟楼。",
        "inner": ("金币", "工匠"), "outer": ("兵员", "佣兵"),
        "reward": {"王意": -1, "圣眷": -1},
    },
    "R05": {
        "title": "阿兹兰星图", "category": "秘仪", "days": 4,
        "text": "朕要阿兹兰的星图，以及能读懂它的人。",
        "inner": ("药草",), "outer": ("密探", "使节"),
        "reward": {"王意": -1},
    },
    "R06": {
        "title": "丰收祭三天三夜", "category": "奢宴", "days": 4,
        "text": "把粮仓搬空，办一场三天三夜的丰收祭！",
        "inner": ("粮草", "粮草"), "outer": ("佣兵",),
        "reward": {"王意": -1, "民心": 1},
    },
    "R07": {
        "title": "国王的生日舞会", "category": "奢宴", "days": 4,
        "text": "朕的生日要办舞会，全城的贵族都得来。",
        "inner": ("金币", "人情"), "outer": ("使节",),
        "reward": {"王意": -1},
    },
    "R08": {
        "title": "火刑柱上的异端", "category": "血祭", "days": 4,
        "text": "那个说地是圆的异端，烧了。架柴的人手不够就找兵。",
        "inner": ("工匠",), "outer": ("密探", "兵员"),
        "reward": {"王意": -2, "圣眷": 1},
    },
    "R09": {
        "title": "征讨霜原", "category": "征伐", "days": 5,
        "text": "北边的霜原人又下河摸鱼了——去，打到他们不敢过河。",
        "inner": ("粮草", "工匠"), "outer": ("兵员", "兵员", "军粮"),
        "reward": {"王意": -1, "军心": 1},
    },
    "R10": {
        "title": "私掠许可证", "category": "征伐", "days": 5,
        "text": "给朕发一张私掠许可证，海上的船随便抢。",
        "inner": ("金币",), "outer": ("兵员", "佣兵", "军粮"),
        "reward": {"王意": -1, "国库": 1},
    },
    "R11": {
        "title": "皇家陵寝", "category": "虚荣", "days": 6,
        "text": "给朕修一座配得上钟摆王的陵寝——现在就修。",
        "inner": ("金币", "粮草"), "outer": ("兵员", "佣兵"),
        "reward": {"王意": -1, "民心": -1},
    },
    "R12": {
        "title": "清洗宫廷", "category": "血祭", "days": 4,
        "text": "宫里说朕坏话的人太多了，清洗一遍。",
        "inner": ("药草",), "outer": ("密探", "密探"),
        "reward": {"王意": -2, "圣眷": -1},
    },
    "R13": {
        "title": "丝绸与天鹅绒", "category": "虚荣", "days": 4,
        "text": "朕要一身丝绸配天鹅绒，赶紧给朕弄来。",
        "inner": ("金币", "人情"), "outer": ("佣兵",),
        "reward": {"王意": -1},
    },
    "R14": {
        "title": "炼金术士的进贡", "category": "秘仪", "days": 4,
        "text": "有个炼金术士说能把铅变成金子——让他证明给朕看。",
        "inner": ("药草", "金币"), "outer": ("密探",),
        "reward": {"王意": -1},
    },
    "R15": {
        "title": "地下密室", "category": "秘仪", "days": 5,
        "text": "朕梦见床底下有间密室，挖开它。",
        "inner": ("工匠",), "outer": ("密探", "兵员"),
        "reward": {"王意": -1},
    },
}

# ---- 人物牌（4 张，一次性，顶同侧 2 槽，不占手牌上限）-----------------------
CHARS = {
    "hermann": {"name": "老账房·赫尔曼", "side": "inner", "from": "掌玺大臣开局自带"},
    "glenn": {"name": "独眼副官·格伦", "side": "outer", "from": "护国元帅开局自带"},
    "mago": {"name": "草药师玛歌", "side": "inner", "from": "E03 选 B 或 C"},
    "bartol": {"name": "老骑士巴尔托", "side": "outer", "from": "E12 选 A"},
}
START_CHARS = (("hermann",), ("glenn",))

# ---- 事件选项构造 ---------------------------------------------------------
def _opt(key, label, *, side="", tracks=None, debt=0, flag="", char="",
         cost=None, soft=None):
    """cost = {"seat": 0|1, "card": 标签}：投该选项的大臣当场弃 1 张。
    soft = 该大臣没有这张牌时的改判效果（仅 E05b C 的「弃不出改为军心-2」）。
    """
    return {
        "key": key, "label": label, "side": side,
        "tracks": dict(tracks or {}), "debt": debt,
        "flag": flag, "char": char, "cost": cost, "soft": dict(soft or {}),
    }


def _ev(eid, title, text, *, kind, courts=None, window=None, cond=None,
        flag=None, options=(), auto=None):
    """kind: timed（定时）/ pool（池）/ chain（连锁）
    cond: 池入池条件 / timed 触发条件，形如 "王意>=5"、"国库<=4"、"seen:E04"。
    auto: 无选项自动结算 {"kind": "roll"|"fixed", ...}（E11b / E20b）。
    """
    return {
        "id": eid, "title": title, "text": text, "kind": kind,
        "courts": tuple(courts or ()), "window": tuple(window) if window else None,
        "cond": cond, "flag": flag, "options": tuple(options), "auto": auto,
    }


COST = lambda seat, card: {"seat": seat, "card": card}  # noqa: E731

EVENTS_LIST = [
    # ======================= 定时事件 =======================
    _ev("E01", "黑帆来船",
        "南方港口驶来一艘挂黑帆的商船，水手发热、咳血、指甲发青。港务官连夜来问：放不放？",
        kind="timed", courts=(8,), options=(
            _opt("a", "封港检疫", tracks={"民心": -1, "国库": -1}),
            _opt("b", "照常通商", tracks={"国库": 2}, flag="瘟疫潜伏"),
            _opt("c", "凿沉它", side="outer", tracks={"国库": -1, "圣眷": 1, "民心": -2}),
        )),
    _ev("E02", "催收人",
        "教宗特使带着赎罪券箱站在白塔门口：“利息，现结。”",
        kind="timed", courts=(10, 20, 30), options=(
            _opt("a", "现付 6 债点", tracks={"圣眷": 1}, debt=-6),
            _opt("b", "请他先住下", tracks={"圣眷": -1}, debt=2),
            _opt("c", "请特使参观白塔地牢", side="outer", tracks={"圣眷": -2, "民心": 1, "王意": 1}),
        )),
    _ev("E03", "火刑架上的女巫",
        "修道院抓了一名“女巫”——其实是城里唯一会接生和配草药的草药师。主教要求火刑。",
        kind="timed", courts=(12,), options=(
            _opt("a", "交人", tracks={"圣眷": 1, "民心": -1}),
            _opt("b", "保人", tracks={"圣眷": -2, "民心": 1}, char="mago"),
            _opt("c", "偷梁换柱", side="outer", tracks={"民心": 1}, char="mago",
                 cost=COST(1, "密探")),
        )),
    _ev("E05", "佣兵堵门要饷",
        "伦巴第佣兵团三个月没领到饷，团长骑着马堵在城门口数砖。",
        kind="timed", courts=(6,), options=(
            _opt("a", "补发欠饷", tracks={"国库": -2, "军心": 1}),
            _opt("b", "打白条", tracks={"军心": -1}, flag="欠饷"),
            _opt("c", "封他一个空头爵位", side="inner", tracks={"军心": 1, "民心": -1, "圣眷": 1}),
        )),
    _ev("E07", "阿兹兰的使者",
        "南方帝国送来一箱黄金和一份盟约：借道北伐霜原部族，事成之后……“黄金算定金”。",
        kind="timed", courts=(15,), options=(
            _opt("a", "签字", tracks={"国库": 2, "军心": 1, "圣眷": -2}),
            _opt("b", "驱逐", tracks={"圣眷": 1, "军心": 1}, flag="边境烽火"),
            _opt("c", "收钱不办事", side="outer", tracks={"国库": 2, "圣眷": -1, "王意": 1},
                 cost=COST(1, "密探")),
        )),
    _ev("E08", "疯王的梦",
        "半夜召见。国王说他梦见王座长出了根，问俩人：“该不该把根砍了？”胡话里带着杀意。",
        kind="timed", courts=(20,), cond="王意>=5", options=(
            _opt("a", "回禀“吉兆”", tracks={"王意": 1}),
            _opt("b", "命人打造一座新王座", tracks={"国库": -2, "王意": -2}),
            _opt("c", "回禀“梦是反的，陛下该多出去走走”", tracks={"民心": 1, "王意": 1},
                 flag="密诏残页·贰"),
        )),
    _ev("E36", "最后的朝会",
        "最后一个朝会。钟摆王坐在王座上，问两位大臣：“还有什么事没办完？”",
        kind="timed", courts=(39,), options=(
            _opt("a", "如实禀报", tracks={"民心": 1}),
            _opt("b", "请陛下保重龙体", tracks={"王意": -1}),
            _opt("c", "沉默", tracks={"民心": 1, "王意": 1}),
        )),

    # ======================= 池事件（29 条） =======================
    _ev("E04", "吟游诗人的新歌",
        "城里开始传唱一首讽刺钟摆王的歌。国王听到了，把杯子摔了。",
        kind="pool", window=(5, MAX_COURTS), options=(
            _opt("a", "禁歌抓人", tracks={"民心": -1, "王意": -1}),
            _opt("b", "花钱买下这首歌的版权", tracks={"国库": -1, "王意": -1}),
            _opt("c", "跟着一起唱", side="inner", tracks={"民心": 2, "王意": 2},
                 flag="密诏残页·壹"),
        )),
    _ev("E06", "丰年之后是虫",
        "粮仓生虫，南方又闹涝，粮价一天翻三倍。",
        kind="pool", window=(4, 10), options=(
            _opt("a", "开仓放粮", tracks={"国库": -1, "民心": 1}),
            _opt("b", "囤粮待价", tracks={"国库": 2, "民心": -2}),
            _opt("c", "从阿兹兰走私粮食", side="outer", tracks={"国库": -1, "民心": 1},
                 cost=COST(1, "密探")),
        )),
    _ev("E09", "白塔大火",
        "王宫西翼半夜起火，传言是异端纵火。",
        kind="pool", window=(14, 32), options=(
            _opt("a", "救火为先", tracks={"国库": -1, "民心": 1, "王意": -1}),
            _opt("b", "趁乱搜捕异端", tracks={"圣眷": 1, "民心": -1, "王意": -1}),
            _opt("c", "冲进火场抢出先王的旧箱子", tracks={"民心": 1, "王意": 1},
                 flag="密诏残页·叁"),
        )),
    _ev("E10", "饥民围城",
        "城外聚了两千饥民，喊的是两位大臣的名字。",
        kind="pool", window=(1, MAX_COURTS), options=(
            _opt("a", "开棚施粥", tracks={"国库": -2, "民心": 2}),
            _opt("b", "让卫兵驱散", tracks={"民心": -1, "军心": -1}),
            _opt("c", "带他们去庄园“借”粮", side="inner", tracks={"民心": 2, "圣眷": -1, "国库": -1}),
        )),
    _ev("E11", "点石成金的禁书",
        "一个落魄学者献上一本阿兹兰炼金书，说能把铅变成金。教廷说那是异端。",
        kind="pool", window=(10, 30), options=(
            _opt("a", "当众烧掉", tracks={"圣眷": 1}),
            _opt("b", "拨款给他", tracks={"国库": -1}, flag="炼金"),
            _opt("c", "献给教廷", tracks={"圣眷": 2, "民心": -1}),
        )),
    _ev("E12", "白塔门前的落魄骑士",
        "一个瘸腿骑士跪在门前，自称先王旧部，愿意效死。",
        kind="pool", window=(3, 12), options=(
            _opt("a", "收留", char="bartol"),
            _opt("b", "打发走", tracks={"军心": -1, "民心": -1}),
            _opt("c", "举荐给国王当侍卫", side="outer", tracks={"王意": -1, "圣眷": 1}),
        )),
    _ev("E13", "御前的狮子",
        "国王看了本异邦画册，非要养两头狮子在寝宫门口。",
        kind="pool", window=(9, 24), options=(
            _opt("a", "重金去买", tracks={"国库": -2, "王意": -1}),
            _opt("b", "让画师画一对挂在门口", tracks={"民心": -1, "王意": -2}),
            _opt("c", "上书劝谏“狮子会吃人”", tracks={"王意": 1, "圣眷": 1}),
        )),
    _ev("E14", "修道院要修屋顶",
        "主教来信：修道院屋顶漏雨，圣像淋湿了，请两位“慷慨解囊”。",
        kind="pool", window=(8, 26), options=(
            _opt("a", "拨款", tracks={"国库": -2, "圣眷": 1}),
            _opt("b", "让修士自己募捐", tracks={"圣眷": -1}),
            _opt("c", "找工匠用旧料凑合", side="inner", tracks={"圣眷": 1, "国库": -1},
                 cost=COST(0, "工匠")),
        )),
    _ev("E15", "行会请愿",
        "丝绸行会来告状：税太重，再抽就集体搬去阿兹兰。",
        kind="pool", window=(10, 26), options=(
            _opt("a", "减税", tracks={"国库": -2, "民心": 1}),
            _opt("b", "加税", tracks={"国库": 2, "民心": -2}),
            _opt("c", "只给行会头目免税", side="inner", tracks={"国库": -1, "民心": -1, "圣眷": 1},
                 flag="私房钱·壹"),
        )),
    _ev("E16", "霜原南侵",
        "霜原部族越过北境，抢了三个村子。",
        kind="pool", window=(14, 30), options=(
            _opt("a", "出兵", tracks={"军心": 1, "国库": -1}, cost=COST(1, "兵员")),
            _opt("b", "送钱买平安", tracks={"国库": -2, "军心": -1}),
            _opt("c", "招安头人", tracks={"圣眷": 1, "民心": -1, "军心": 1}),
        )),
    _ev("E17", "宫廷舞会的失窃案",
        "舞会上王后的蓝宝石项链不见了，所有宾客互相瞪眼。",
        kind="pool", window=(11, 26), options=(
            _opt("a", "让密探彻查", tracks={"民心": 1, "王意": -1}, cost=COST(1, "密探")),
            _opt("b", "找个侍女顶罪", tracks={"民心": -1, "王意": -1}),
            _opt("c", "自掏腰包赔王后", side="inner", tracks={"国库": -1, "圣眷": 1, "王意": -1}),
        )),
    _ev("E18", "圣物巡游",
        "教廷组织圣物巡游，要经过白塔城，沿途开销由地方承担。",
        kind="pool", window=(12, 30), options=(
            _opt("a", "铺张接待", tracks={"国库": -2, "圣眷": 2, "民心": 1}),
            _opt("b", "冷处理", tracks={"圣眷": -1, "民心": 1}),
            _opt("c", "借巡游向信徒募捐", tracks={"国库": 2, "圣眷": 1, "民心": -2}),
        )),
    _ev("E19", "印刷匠的申请",
        "一个北方印刷匠想开铺子，教士说这会印出异端。",
        kind="pool", window=(14, 30), options=(
            _opt("a", "批准开铺", tracks={"国库": 1, "圣眷": -1, "民心": 1}),
            _opt("b", "驳回", tracks={"圣眷": 1, "民心": -1}),
            _opt("c", "让铺子归教廷管", tracks={"圣眷": 1, "国库": 1, "民心": -1}),
        )),
    _ev("E20", "国王的替罪羊",
        "白塔城的粮仓对不上账。国王暗示：得有人站出来“负责”。",
        kind="pool", window=(18, 34), cond="王意>=4", options=(
            _opt("a", "交出一个小官顶罪", tracks={"民心": -1, "王意": -1}),
            _opt("b", "自己补上亏空", tracks={"国库": -2, "王意": -1}),
            _opt("c", "递假账糊弄", tracks={"王意": -2}, flag="假账"),
        )),
    _ev("E21", "老王的私生子谣言",
        "酒馆里传开了：先王在南方有个私生子，有些人开始打主意。",
        kind="pool", window=(20, 35), options=(
            _opt("a", "压下谣言", tracks={"民心": -1, "王意": -1}),
            _opt("b", "派人去查", tracks={"民心": 1, "王意": -1}, cost=COST(1, "密探")),
            _opt("c", "当众笑掉大牙", tracks={"民心": 1, "王意": 1}),
        )),
    _ev("E22", "钟楼的哭声",
        "守夜人说午夜钟楼上有女人哭声。神父说是圣灵，百姓说是冤魂。",
        kind="pool", window=(16, 32), options=(
            _opt("a", "请神父做法事", tracks={"圣眷": 1, "国库": -1}),
            _opt("b", "赏守夜人封口", tracks={"国库": -1, "民心": -1}),
            _opt("c", "亲自守夜", tracks={"民心": 1, "王意": -1}),
        )),
    _ev("E23", "独角兽的角",
        "旅行商人兜售“独角兽的角”，开价 3 金。教廷鉴定过，说是真的（大概）。",
        kind="pool", window=(10, 28), options=(
            _opt("a", "买给国王", tracks={"国库": -1, "王意": -1}),
            _opt("b", "买给教廷", tracks={"国库": -1, "圣眷": 1}),
            _opt("c", "当众戳穿是马角", tracks={"民心": 1, "圣眷": -1}),
        )),
    _ev("E24", "骑士比武大会",
        "国王想看比武，全城骑士都磨亮了盔甲。",
        kind="pool", window=(12, 28), options=(
            _opt("a", "大办", tracks={"国库": -2, "军心": 1, "民心": 1, "王意": -1}),
            _opt("b", "小办", tracks={"国库": -1, "军心": 1}),
            _opt("c", "叫停", tracks={"军心": -1, "民心": -1, "王意": 1}),
        )),
    _ev("E25", "王后的求婚",
        "国王到了该结婚的年纪。教廷愿意献上一位公主，阿兹兰也递了画像。",
        kind="pool", window=(26, 34), options=(
            _opt("a", "迎娶教廷公主", tracks={"圣眷": 2, "国库": -1, "王意": -1}),
            _opt("b", "迎娶阿兹兰公主", tracks={"国库": 2, "圣眷": -2, "军心": 1, "王意": -1}),
            _opt("c", "婚姻大事不急", tracks={"王意": 1, "圣眷": -1}),
        )),
    _ev("E26", "被劫的商队",
        "行会的商队在边境被劫，丢了整整一车胡椒。",
        kind="pool", window=(15, 32), options=(
            _opt("a", "出兵追回", tracks={"国库": 2, "民心": 1}, cost=COST(1, "兵员")),
            _opt("b", "自认倒霉", tracks={"国库": -1, "民心": -1}),
            _opt("c", "加收“护路税”", tracks={"国库": 1, "民心": -1}),
        )),
    _ev("E27", "异端审判庭来人了",
        "宗教裁判所派人来查“异端”，要白塔城配合。",
        kind="pool", window=(16, 32), options=(
            _opt("a", "全力配合", tracks={"圣眷": 1, "民心": -1}),
            _opt("b", "好吃好喝送走", tracks={"国库": -1, "圣眷": 1}),
            _opt("c", "请他们先查教廷自己", tracks={"圣眷": -2, "民心": 1}),
        )),
    _ev("E28", "国王要修道院改马厩",
        "钟摆王觉得白塔城的修道院太碍眼，要改成御马厩。",
        kind="pool", window=(18, 30), options=(
            _opt("a", "照办", tracks={"王意": -2, "圣眷": -2, "民心": -1}),
            _opt("b", "拖延", tracks={"王意": 1, "圣眷": -1}),
            _opt("c", "城外另给修道院一块地", tracks={"国库": -1, "圣眷": 1, "王意": -1}),
        )),
    _ev("E29", "金库里的老鼠",
        "账房脸色发白：金库里连老鼠都饿死了，还欠着威尼斯银行一笔旧账。",
        kind="pool", window=(20, 36), cond="国库<=4", options=(
            _opt("a", "向威尼斯银行借钱", tracks={"国库": 3, "圣眷": -1}),
            _opt("b", "向教廷借高利贷", tracks={"国库": 2, "圣眷": -1}, debt=3),
            _opt("c", "加税", tracks={"国库": 2, "民心": -2}),
        )),
    _ev("E30", "丰收",
        "今年麦子长得比人还高。百姓说是两位大臣带来的福气。",
        kind="pool", window=(18, 26), options=(
            _opt("a", "大肆庆祝", tracks={"民心": 2, "国库": -1}),
            _opt("b", "悄悄囤入库里", tracks={"国库": 2, "民心": -1}),
            _opt("c", "感谢教廷赐福", tracks={"圣眷": 1, "民心": 1}),
        )),
    _ev("E31", "地牢满了",
        "抓的人太多，地牢里的人踩着人。",
        kind="pool", window=(22, 36), options=(
            _opt("a", "大赦", tracks={"民心": 1, "王意": 1}),
            _opt("b", "送去做苦力", tracks={"国库": 1, "民心": -1}),
            _opt("c", "全砍了", tracks={"王意": -1, "民心": -2, "圣眷": -1}),
        )),
    _ev("E32", "吟游诗人的第二首歌",
        "上次那首歌火了，现在全城都会唱，连国王都在哼。",
        kind="pool", window=(25, 36), cond="seen:E04", options=(
            _opt("a", "夸这是人民的智慧", tracks={"民心": 2, "王意": 1}),
            _opt("b", "说这歌是自己写的", tracks={"民心": -1, "王意": -1}),
            _opt("c", "禁掉它", tracks={"民心": -1, "王意": -1}),
        )),
    _ev("E33", "老王的密诏传言",
        "坊间有人说，先王死前留了一封密诏。",
        kind="pool", window=(26, 36), options=(
            _opt("a", "派人去查", tracks={"民心": 1, "王意": -1}, cost=COST(1, "密探")),
            _opt("b", "压下", tracks={"民心": -1, "王意": -1}),
            _opt("c", "当笑话讲给国王听", tracks={"民心": 1, "王意": 1}),
        )),
    _ev("E34", "白塔城的钟坏了",
        "钟楼的钟卡住了，怎么敲都不响。国王说，那就不敲了。",
        kind="pool", window=(24, 36), options=(
            _opt("a", "请工匠修", tracks={"民心": 1, "王意": -1}, cost=COST(0, "工匠")),
            _opt("b", "用铁锅代替", tracks={"民心": -1}),
            _opt("c", "借修钟向百姓募捐", tracks={"国库": 1, "民心": -1, "圣眷": -1},
                 flag="私房钱·贰"),
        )),
    _ev("E35", "国王的生日",
        "钟摆王三十岁了。他要一份“配得上国王”的礼物。",
        kind="pool", window=(28, 34), options=(
            _opt("a", "国库出钱大办", tracks={"国库": -2, "王意": -2}),
            _opt("b", "让百姓献礼", tracks={"王意": -1, "民心": -2}),
            _opt("c", "送他一口新钟", tracks={"王意": -2, "民心": 1, "圣眷": 1},
                 cost=COST(0, "工匠")),
        )),

    # ======================= 连锁事件（flag 到点必发） =======================
    _ev("E01b", "黑死病爆发",
        "港口的水手倒下了，码头区开始死人。黑帆带来的东西终究捂不住。",
        kind="chain", courts=(14,), flag="瘟疫潜伏", options=(
            _opt("a", "戒严封城", tracks={"民心": -1, "军心": -1, "国库": -1}),
            _opt("b", "请大主教主持开城弥撒", tracks={"圣眷": 1, "民心": -2}),
        )),
    _ev("E05b", "欠饷哗变",
        "白条兑不了现。佣兵团亮着刀进了外城，点名要见两位大臣。",
        kind="chain", courts=(20,), flag="欠饷", options=(
            _opt("a", "镇压", tracks={"军心": -1, "民心": -1, "国库": -1}),
            _opt("b", "谈判补发", tracks={"国库": -2, "军心": 1}),
            _opt("c", "请团长进王宫喝茶", side="inner", tracks={"军心": 1},
                 cost=COST(0, "人情"), soft={"军心": -2}),
        )),
    _ev("E07b", "边境烽火",
        "阿兹兰的使者在城门外被赶走时撂了狠话。秋天，边关的烽火台烧红了半边天。",
        kind="chain", courts=(30,), flag="边境烽火", options=(
            _opt("a", "增兵", tracks={"国库": -2, "军心": 1}),
            _opt("b", "议和", tracks={"国库": -1, "军心": -1}),
            _opt("c", "请国王御驾亲征", tracks={"国库": -1, "军心": 1, "王意": -1}),
        )),
    _ev("E11b", "炼金结算",
        "炼金炉烧了三个月。这一天，炉门打开了。",
        kind="chain", courts=(25,), flag="炼金", options=(),
        auto={"kind": "roll", "success": {"国库": 3},
              "fail": {"王意": 1, "国库": -1}}),
    _ev("E20b", "假账曝光",
        "假账被翻了出来，墨迹新旧对不上。国王看着那摞纸，笑了。",
        kind="chain", courts=(35,), flag="假账", options=(),
        auto={"kind": "fixed", "tracks": {"王意": 3}}),
]

EVENTS = {e["id"]: e for e in EVENTS_LIST}
TIMED_IDS = tuple(e["id"] for e in EVENTS_LIST if e["kind"] == "timed")
CHAIN_IDS = tuple(e["id"] for e in EVENTS_LIST if e["kind"] == "chain")
POOL_IDS = tuple(e["id"] for e in EVENTS_LIST if e["kind"] == "pool")

# ---- 密报（信息分割）：每场投票事件两位大臣各得一条，只有本人看得见 -------------
# 每条密报 = (轨道, 增减)：只管民心/军心/国库三轨（多见 ±1，少见 ±2）；挂在某个选项上，
# 最终执行的正是那一项才应验。risk = 底下有暗手（跌）；boon = 底下有好处（涨）。
# 配比（NOTE_RISK_CHANCE=0.35）：约 2/3 是利好、1/3 是暗坑——不动脑照投，盘面略占便宜；
# 但暗坑那 1/3 足以打崩一局，所以两个人必须把各自的纸条摊开对一遍。
# （不碰圣眷/王意：这两轨只进不出，一点噪声就会把局推过崩盘线，输得莫名其妙。）
NOTE_POOL = {
    "risk": (
        ("民心", -1), ("军心", -1), ("国库", -1),
        ("民心", -1), ("军心", -1), ("国库", -1),
        ("民心", -1), ("军心", -1), ("国库", -1),
        ("民心", -2), ("军心", -2),
    ),
    "boon": (
        ("民心", 1), ("军心", 1), ("国库", 1),
        ("民心", 1), ("军心", 1), ("国库", 1),
        ("民心", 1), ("军心", 1), ("国库", 1),
        ("民心", 2), ("军心", 2),
    ),
}
NOTE_RISK_CHANCE = 0.35  # 暗坑占比（其余为利好）

# ---- 结局（顺序即判定优先级；文案照设计文档 §8）-----------------------------
ENDINGS = {
    "pendulum_stop": {
        "title": "钟摆停摆", "win": True, "kind": "final",
        "text": "先王密诏摊在桌上——埃德里克从没疯过。教廷用圣债勒着王国，"
                "他只能装疯，用一张张荒诞王命逼出谁值得托付。钟摆停了。"
                "从今往后，白塔城的钟只敲整点。",
    },
    "dual_regency": {
        "title": "双摄政", "win": True, "kind": "final",
        "text": "国王离不开你们了。新诏书盖了双印：摄政之位，永续。"
                "百姓说王国有两个太阳——就是不知道第三个会不会被晒死。",
    },
    "loyal_end": {
        "title": "忠臣善终", "win": True, "kind": "final",
        "text": "债清了，钟楼也修完了。钟摆王在加冕周年那天给了你们一人一座庄园、"
                "一个封号、一句“辛苦了”。这是林登王国最好的结局——至少史书这么写。",
    },
    "raven": {
        "title": "渡鸦号", "win": True, "kind": "instant",
        "text": "月黑风高，两个人在码头汇合，包袱里是这些年从账上“合理损耗”出来的金币。"
                "渡鸦号起锚。身后白塔城的灯还亮着——那是别人的麻烦了。",
    },
    "gallows": {
        "title": "绞架与乌鸦", "win": False, "kind": "instant",
        "text": "钟摆王说，办不到王命的人留着也没用。两根绳子，一高一低，"
                "据说是按身高差来的。",
    },
    "people_bell": {
        "title": "人民的钟声", "win": False, "kind": "instant",
        "text": "先来的是面包店老板，然后是铁匠，最后是整条街。"
                "白塔城的钟被他们敲响了，这回是丧钟。",
    },
    "swords_council": {
        "title": "刀剑的议会", "win": False, "kind": "instant",
        "text": "边军开进白塔城那天，没人抵抗。佣兵团长把一张纸条拍在王座扶手上："
                "“要么加饷，要么换人。”——纸是空白的，意思都懂。",
    },
    "empty_treasury": {
        "title": "空国库", "win": False, "kind": "instant",
        "text": "王室金库只剩一只蜘蛛。威尼斯来的债主搬走了王冠上的宝石，拿去抵利息。"
                "林登王国从此改叫“那个还不起钱的王国”。",
    },
    "white_crown": {
        "title": "圣白之冠", "win": False, "kind": "instant",
        "text": "教宗的特使在城门口宣读了诏书：林登王国，自即日起为圣座的“永久教产”。"
                "白塔尖顶挂上了白旗——白色倒是跟教会很配。",
    },
}

ENDING_ORDER = ("raven", "gallows", "people_bell", "swords_council",
                "empty_treasury", "white_crown")
FINAL_ORDER = ("pendulum_stop", "dual_regency", "loyal_end", "white_crown")

PAGES_FLAGS = ("密诏残页·壹", "密诏残页·贰", "密诏残页·叁")
MONEY_FLAGS = ("私房钱·壹", "私房钱·贰")

# ---- 展示辅助 -------------------------------------------------------------
def signed(n: int) -> str:
    return f"+{n}" if n > 0 else f"−{abs(n)}" if n < 0 else "±0"


def describe_option(opt: dict) -> str:
    """把选项效果翻译成一句人话（只用于展示，不参与判定）。"""
    parts: list[str] = []
    if opt.get("cost"):
        seat = opt["cost"]["seat"]
        card = opt["cost"]["card"]
        if opt.get("soft"):
            parts.append(f"{ROLES[seat]}弃 1 张「{card}」（弃不出改："
                         + "、".join(f"{k}{signed(v)}" for k, v in opt["soft"].items()) + "）")
        else:
            parts.append(f"{ROLES[seat]}弃 1 张「{card}」")
    for k, v in opt.get("tracks", {}).items():
        parts.append(f"{k}{signed(v)}")
    if opt.get("debt"):
        parts.append(f"债点{signed(opt['debt'])}")
    if opt.get("flag"):
        parts.append(f"得「{opt['flag']}」")
    if opt.get("char"):
        parts.append(f"得人物牌「{CHARS[opt['char']]['name']}」")
    return "、".join(parts) if parts else "无效果"


def event_by_id(eid: str) -> dict:
    return EVENTS[eid]


def edict_by_id(eid: str) -> dict:
    return EDICTS[eid]