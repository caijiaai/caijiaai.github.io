# -*- coding: utf-8 -*-
"""《租界百年》第8集《青帮大亨》—— 锁定旁白稿（逐字，不改一字）+ 切块 + 时间表 + 字幕分行"""
import re

LOCKED = [
"上一集我们说，要讲讲给场子看场子的人。看场子看到最大的，是三个人，号称「三大亨」。白天，头一位是法租界巡捕房的督察长，管抓贼；晚上，他是烟馆、赌场、戏院的老板。抓贼的人和做贼的人，是同一个。",
"他一八六八年生在苏州，少年时住在漕河泾，在城隍庙的裱画店当学徒。一八九二年，法租界巡捕房招人，他考进去当了探员。他记性好、门路活，案子破得多，一九一七年，升到华人督察长。那是巡捕房里，华人能坐的最高位子。",
"坐上这个位子，他收门徒收到几千人，又开起戏院、浴室。上海人送他们三个人一句口诀：黄金荣贪财，张啸林善打，杜月笙会做人。一九二四年，他栽了一个大跟头。他叫人打了军阀卢永祥的儿子卢小嘉，第二天就被军警抓走。捞他的是杜月笙和张啸林：一个去杭州说情，一个在上海花钱打点；花了上百万元，才把人赎回来。",
"捞人的杜月笙，比黄金荣小二十岁。一八八八年，他生在浦东高桥，少年时在水果行当学徒，削梨削得快；人送外号「莱阳梨」。后来他进黄金荣公馆做事，公馆女主人林桂生看他机灵，一路提拔；把鸦片生意交到他手里。",
"三个人的生意做到最大的一笔，是鸦片。他们合伙开了一家三鑫公司，杜月笙任总经理。这家公司卖的不是鸦片，是「保险」：鸦片商把货值的十分之一交上来，货被抢了、被偷了，公司照价赔。法租界里卖的鸦片，要贴它家的印花，不贴不许卖。从法国总领事、公董局，到下边的巡捕，层层有份——查的人自己也在里头分钱。一九三七年淞沪会战打响，三鑫公司才散。",
"一九二七年，三个人组织中华共进会，帮着清党。四月十一日夜里，工人领袖汪寿华被杜月笙设局骗出门，活埋了。第二天，就是四一二。事后，三个人都得了少将参议、顾问的虚衔，没有兵。可从这天起，江湖人穿上了官衣。",
"到了一九三〇年代，排头里的换了人。一九二九年，杜月笙创办中汇银行，同年坐进法租界公董局，当了华董。一九三三年，他组织恒社，门生多是银行、商界的头面人物。水果行的小学徒，走到了银行家的桌子边。",
"一九三七年之后，三个人走了三条路。张啸林留在上海，投靠了日本人。一九四〇年八月十四日，他在华格臬路的公馆里，被自己的保镖林怀部开枪打死。杜月笙去了香港，后来转到重庆募捐抗日。一九四九年，他离开上海，一九五一年病逝在香港，葬在台湾。",
"黄金荣哪儿也没去。上海沦陷时，他称病装糊涂，没给日本人做事。一九五一年，他在报上登出《自白书》，坦白悔过。报纸还登了照片：八十多岁的他，在大世界门口，拿着扫帚扫街。一九五三年，黄金荣病逝在上海。三大亨散了，租界的地下秩序也跟着散了。可上海的故事还没完：日本人打进来，租界成了汪洋里的一座孤岛。下一集，《孤岛》。",
]

PUNCT = set("，。？！；：、—「」《》")
SPEED = 3.7        # 字/秒（只计念出来的字，标点不计）
GAP_IN = 0.7       # 段内块间停顿
GAP_SEG = 3.0      # 段间停顿
LEAD = 0.55        # 镜头切换点 → 该镜第一块旁白（叠化 0.25 s 结束后约 0.3 s 开口）
END_HOLD = 4.0     # 最后一块结束后片尾卡停留（全片须 ≤5 分 10 秒）
LINE_MAX = 16      # 字幕每行上限

# 少数需要手工断行的块（行拼接 = 块文本）
MANUAL = {
    "白天，头一位是法租界巡捕房的督察长，管抓贼；":
        ["白天，头一位是", "法租界巡捕房的督察长，管抓贼；"],
    "晚上，他是烟馆、赌场、戏院的老板。":
        ["晚上，他是烟馆、赌场、", "戏院的老板。"],
    "坐上这个位子，他收门徒收到几千人，又开起戏院、浴室。":
        ["坐上这个位子，", "他收门徒收到几千人，", "又开起戏院、浴室。"],
    "一九二七年，三个人组织中华共进会，帮着清党。":
        ["一九二七年，三个人", "组织中华共进会，帮着清党。"],
    "四月十一日夜里，工人领袖汪寿华被杜月笙设局骗出门，活埋了。":
        ["四月十一日夜里，", "工人领袖汪寿华", "被杜月笙设局骗出门，活埋了。"],
    "一九五一年，他在报上登出《自白书》，坦白悔过。":
        ["一九五一年，他在报上", "登出《自白书》，坦白悔过。"],
}


def split_blocks(s):
    parts = [p for p in re.findall(r'.*?(?:——|[。？！；：])|.+$', s) if p]
    assert "".join(parts) == s
    return parts


def spoken(t):
    return sum(1 for c in t if c not in PUNCT)


def split_lines(b):
    if b in MANUAL:
        return MANUAL[b]
    toks = [p for p in re.findall(r'.*?(?:——|[，、。？！；：])|.+$', b) if p]
    lines, cur = [], ""
    for tk in toks:
        if len(cur) + len(tk) <= LINE_MAX:
            cur += tk
        else:
            if cur: lines.append(cur)
            cur = tk
    if cur: lines.append(cur)
    return lines


CHUNKS = [[split_lines(b) for b in split_blocks(s)] for s in LOCKED]


def group_lines(c):
    """字幕：每屏最多两行"""
    if len(c) <= 2:
        return [c]
    if len(c) == 3:
        a = [c[:2], c[2:]]; b = [c[:1], c[1:]]
        sc = lambda g: abs(len("".join(g[0])) - len("".join(g[1])))
        return a if sc(a) <= sc(b) else b
    return [c[k:k + 2] for k in range(0, len(c), 2)]


def build():
    for i, (txt, ch) in enumerate(zip(LOCKED, CHUNKS)):
        assert "".join("".join(c) for c in ch) == txt, i
        for c in ch:
            assert len("".join(c)) <= 40, c
            for l in c:
                assert len(l) <= LINE_MAX + 1, l
    t = LEAD
    segs = []
    for i, ch in enumerate(CHUNKS):
        if i > 0:
            t = t - GAP_IN + GAP_SEG
        s0 = round(t - LEAD, 2)
        chunks = []
        for c in ch:
            text = "".join(c)
            dur = round(spoken(text) / SPEED, 2)
            c0 = round(t, 2); c1 = round(t + dur, 2)
            lines, tt = [], c0
            for g in group_lines(c):
                gd = dur * spoken("".join(g)) / spoken(text)
                lines.append((round(tt, 2), round(tt + gd, 2), g))
                tt += gd
            chunks.append(dict(start=c0, end=c1, text=text, groups=lines))
            t = c1 + GAP_IN
        segs.append(dict(start=s0, chunks=chunks))
    for i in range(len(segs) - 1):
        segs[i]['end'] = segs[i + 1]['start']
    last = segs[-1]['chunks'][-1]['end']
    segs[-1]['endcard'] = round(last + 0.5, 2)
    total = round(last + END_HOLD, 2)
    segs[-1]['end'] = total
    return segs, total


if __name__ == "__main__":
    segs, total = build()
    n = 0
    for i, s in enumerate(segs):
        print(f"seg{i+1} {s['start']:7.2f}-{s['end']:7.2f} ({s['end']-s['start']:.1f}s)")
        for c in s['chunks']:
            n += 1
            print(f"  {n:2d} {c['start']:7.2f}-{c['end']:7.2f} {len(c['text']):2d} | " + " / ".join(l for g in c['groups'] for l in g[2]))
    print("blocks", n, "total", total)
