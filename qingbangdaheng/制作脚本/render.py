# -*- coding: utf-8 -*-
"""《租界百年》第8集《青帮大亨》—— 无旁白画面渲染（只用照片包真照片推拉横移 + 代码字卡/示意图）"""
import math, os, sys, random, functools
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageOps
import script_data as SD

W, H, FPS = 1080, 1920, 24
ASSET = os.environ.get("ASSET_DIR", "/home/claude/src_assets")
WORK = os.environ.get("WORK_DIR", "/home/claude/work")
PAPER = (239, 230, 210)
NIGHT = (22, 27, 46)
INK = (31, 53, 80)
LIGHT = (238, 230, 212)
RED = (184, 50, 42)
GOLD = (238, 186, 92)
NEON_P = (255, 92, 170)
NEON_C = (90, 230, 255)
SEGS, TOTAL = SD.build()
NFRAMES = int(round(TOTAL * FPS))
# 每镜的“天色”：0 白天纸面 → 1 夜色
NIGHTNESS = [0.0, 0.0, 0.05, 0.0, 0.22, 0.3, 0.0, 0.15, 0.1]

SANS_B = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
SERIF_B = "/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc"
SERIF_K = "/usr/share/fonts/opentype/noto/NotoSerifCJK-Black.ttc"


@functools.lru_cache(None)
def font(path, size):
    return ImageFont.truetype(path, size, index=2)  # SC


def clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x


def ease(x):
    x = clamp(x); return x * x * (3 - 2 * x)


def ease_out(x):
    x = clamp(x); return 1 - (1 - x) ** 3


def ease_back(x):
    x = clamp(x); c1 = 1.5; c3 = c1 + 1
    return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2


def fade(t, t0, d=0.45):
    return ease((t - t0) / d)


def win(t, a, b, d=0.45):
    """a 时淡入、b 时淡出"""
    return fade(t, a, d) * (1 - fade(t, b, d))


def ct(si, cj):
    return SEGS[si]['chunks'][cj]['start']


def cend(si, cj):
    return SEGS[si]['chunks'][cj]['end']


def mix(c1, c2, k):
    return tuple(int(a + (b - a) * k) for a, b in zip(c1, c2))


# ---------------------------------------------------------------- 底图
@functools.lru_cache(None)
def background(n):
    """n: 0 纸面白天 … 1 夜色；带纸纹与暗角"""
    rng = np.random.default_rng(7)
    h, w = H, W
    stops = [(0.0, PAPER), (0.35, (222, 184, 140)), (0.6, (78, 62, 96)), (0.85, (36, 36, 64)), (1.0, NIGHT)]
    for (n0, c0), (n1, c1) in zip(stops, stops[1:]):
        if n0 <= n <= n1:
            k = (n - n0) / (n1 - n0)
            col = np.array(c0, np.float32) * (1 - k) + np.array(c1, np.float32) * k
            break
    base = np.ones((h, w, 3), np.float32) * col
    low = np.array(Image.fromarray(rng.normal(0, 1, (h // 60 + 2, w // 60 + 2)).astype(np.float32)).resize((w, h), Image.BICUBIC))
    mid = np.array(Image.fromarray(rng.normal(0, 1, (h // 8 + 2, w // 8 + 2)).astype(np.float32)).resize((w, h), Image.BICUBIC))
    grain = rng.normal(0, 1, (h, w)).astype(np.float32)
    amp = 1 - 0.55 * n
    shade = (low * 5 + mid * 2.2 + grain * 2.0) * amp
    yy, xx = np.mgrid[0:h, 0:w]
    vig = ((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2
    out = base + shade[..., None] - (vig * (10 + 14 * n))[..., None]
    if n > 0.3:  # 夜里：顶部一点暖色天光（城市灯火反照）
        glow = np.exp(-((yy - h * 0.05) / (h * 0.35)) ** 2) * 18 * n
        out[..., 0] += glow; out[..., 1] += glow * 0.55; out[..., 2] += glow * 0.3
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)).convert("RGBA")


def bg(si):
    return background(NIGHTNESS[si]).copy()


def fg(si):
    """标题/标注文字颜色随天色切换"""
    return INK if NIGHTNESS[si] < 0.5 else LIGHT


def with_alpha(img, a):
    if a >= 0.999:
        return img
    arr = np.array(img)
    arr[..., 3] = (arr[..., 3].astype(np.float32) * max(a, 0)).astype(np.uint8)
    return Image.fromarray(arr)


def put(frame, img, x, y, a=1.0, anchor="lt"):
    if a <= 0.003:
        return
    w, h = img.size
    if anchor[0] == "m": x -= w / 2
    if anchor[0] == "r": x -= w
    if anchor[1] == "m": y -= h / 2
    if anchor[1] == "b": y -= h
    x, y = int(round(x)), int(round(y))
    sx0, sy0 = max(0, -x), max(0, -y)
    sx1, sy1 = min(w, W - x), min(h, H - y)
    if sx1 <= sx0 or sy1 <= sy0:
        return
    src_ = img.crop((sx0, sy0, sx1, sy1)) if (sx0, sy0, sx1, sy1) != (0, 0, w, h) else img
    frame.alpha_composite(with_alpha(src_, a), dest=(x + sx0, y + sy0))


@functools.lru_cache(None)
def text_img(text, path, size, color=INK, stroke=0, stroke_color=(0, 0, 0), alpha=255):
    f = font(path, size)
    bb = f.getbbox(text, stroke_width=stroke)
    pad = 6 + stroke
    w = bb[2] - bb[0] + pad * 2; h = bb[3] - bb[1] + pad * 2
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((pad - bb[0], pad - bb[1]), text, font=f, fill=color + (alpha,),
                            stroke_width=stroke, stroke_fill=stroke_color + (alpha,))
    return im


@functools.lru_cache(None)
def rich_line(parts, path, size):
    ims = [text_img(t, path, size, c) for t, c in parts]
    w = sum(i.size[0] for i in ims) - 12 * (len(ims) - 1)
    h = max(i.size[1] for i in ims)
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    x = 0
    f = font(path, size)
    for (t, c), i in zip(parts, ims):
        bb = f.getbbox(t)
        out.alpha_composite(i, (x, max(0, bb[1] - f.getbbox("国")[1])))
        x += i.size[0] - 12
    return out


@functools.lru_cache(None)
def card(parts, size=44, path=SERIF_B, bar=True, padx=30, pady=16):
    """字卡：浅纸条 + 墨线框 + 朱红左条（夜里同样用浅纸色，保证可读）"""
    if isinstance(parts, str):
        parts = ((parts, INK),)
    t = rich_line(parts, path, size)
    w = t.size[0] + padx * 2 + (14 if bar else 0)
    h = t.size[1] + pady * 2
    im = Image.new("RGBA", (w + 12, h + 12), (0, 0, 0, 0))
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle((8, 9, w + 4, h + 5), 10, fill=(20, 15, 10, 90))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(5)))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((2, 2, w, h), 10, fill=(250, 245, 233, 245), outline=INK + (255,), width=2)
    if bar:
        d.rectangle((10, 12, 20, h - 10), fill=RED + (255,))
    im.alpha_composite(t, (2 + padx + (14 if bar else 0), 2 + pady))
    return im


def card_in(f, parts, x, y, t, t0, size=44, anchor="lt", t1=None, **kw):
    a = fade(t, t0)
    if t1 is not None:
        a *= 1 - fade(t, t1)
    put(f, card(parts, size, **kw), x, y + (1 - fade(t, t0)) * 20, a, anchor)


@functools.lru_cache(None)
def label(text, dark=False):
    """照片标注：朱红小方块 + 文字（只标地点/实物名，不标年份）"""
    col = LIGHT if dark else INK
    t = text_img(text, SERIF_B, 36, col)
    im = Image.new("RGBA", (t.size[0] + 40, t.size[1]), (0, 0, 0, 0))
    ImageDraw.Draw(im).rectangle((4, t.size[1] // 2 - 9, 22, t.size[1] // 2 + 9), fill=RED + (255,))
    im.alpha_composite(t, (32, 0))
    return im


@functools.lru_cache(None)
def shiyi_tag():
    t = text_img("示意", SERIF_B, 32, RED)
    im = Image.new("RGBA", (t.size[0] + 20, t.size[1] + 8), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rectangle((1, 1, im.size[0] - 2, im.size[1] - 2), fill=(250, 245, 233, 235), outline=RED + (255,), width=3)
    im.alpha_composite(t, (10, 4))
    return im


@functools.lru_cache(None)
def seal(text, size=120, path=SERIF_K, rot=0.0, seed=1, pad=None):
    f = font(path, int(size * 0.72))
    pad = pad if pad is not None else int(size * 0.14)
    bb = f.getbbox(text)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    w = max(size, tw + pad * 2); h = size
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, w - 1, h - 1), int(size * 0.1), fill=RED + (255,))
    d.rounded_rectangle((5, 5, w - 6, h - 6), int(size * 0.08), outline=(250, 240, 225, 255), width=max(2, size // 40))
    d.text(((w - tw) / 2 - bb[0], (h - th) / 2 - bb[1]), text, font=f, fill=(250, 240, 225, 255))
    rng = np.random.default_rng(seed)
    arr = np.array(im)
    n = rng.random(arr.shape[:2])
    blot = np.array(Image.fromarray((rng.random((h // 6 + 1, w // 6 + 1)) * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC)) / 255
    keep = (n > 0.08) & (blot > 0.18)
    arr[..., 3] = (arr[..., 3] * np.where(keep, 1.0, 0.25)).astype(np.uint8)
    im = Image.fromarray(arr)
    if rot:
        im = im.rotate(rot, resample=Image.BICUBIC, expand=True)
    return im


@functools.lru_cache(None)
def shadow(w, h, r=14, a=90):
    im = Image.new("RGBA", (w + 4 * r, h + 4 * r), (0, 0, 0, 0))
    ImageDraw.Draw(im).rectangle((2 * r, 2 * r + 6, 2 * r + w, 2 * r + h + 6), fill=(10, 8, 5, a))
    return im.filter(ImageFilter.GaussianBlur(r))


@functools.lru_cache(None)
def neon_text(text, size, color, path=SERIF_K):
    """霓虹字（图形字卡，不冒充照片）"""
    core = text_img(text, path, size, (255, 250, 245))
    pad = 40
    im = Image.new("RGBA", (core.size[0] + pad * 2, core.size[1] + pad * 2), (0, 0, 0, 0))
    col = text_img(text, path, size, color, stroke=3, stroke_color=color)
    g1 = Image.new("RGBA", im.size, (0, 0, 0, 0)); g1.alpha_composite(col, (pad - 3, pad - 3))
    im.alpha_composite(g1.filter(ImageFilter.GaussianBlur(18)))
    im.alpha_composite(g1.filter(ImageFilter.GaussianBlur(6)))
    im.alpha_composite(g1)
    im.alpha_composite(core, (pad, pad))
    return im


def heading(f, si, text, a=1.0):
    c = fg(si)
    put(f, text_img("租界百年 · 青帮大亨", SERIF_B, 34, mix(c, (128, 118, 100), 0.45)), 540, 150, a, "mt")
    t = text_img(text, SERIF_K, 68, c)
    put(f, t, 540, 205, a, "mt")
    put(f, Image.new("RGBA", (t.size[0] + 60, 6), RED + (255,)), 540, 300, a * 0.9, "mt")


# ---------------------------------------------------------------- 照片
@functools.lru_cache(None)
def src(name):
    return Image.open(os.path.join(ASSET, name)).convert("RGB")


def kenburns(name, out_w, out_h, z, cx, cy, tint=None):
    """z>=1；(cx,cy) 为原图坐标的取景中心。只做插值缩放/平移，不做修复重绘"""
    im = src(name)
    sw, sh = im.size
    aspect = out_w / out_h
    bw = sw / z; bh = bw / aspect
    if bh > sh / z * 1.0001 and bh > sh:
        bh = sh / z; bw = bh * aspect
    if bh > sh:
        bh = sh; bw = bh * aspect
    if bw > sw:
        bw = sw; bh = bw / aspect
    x0 = clamp(cx - bw / 2, 0, sw - bw); y0 = clamp(cy - bh / 2, 0, sh - bh)
    out = im.resize((out_w, out_h), Image.BICUBIC, box=(x0, y0, x0 + bw, y0 + bh)).convert("RGBA")
    return out


def mounted(frame, img, x, y, a=1.0, border=10, rot=0.0):
    """照片：白边 + 投影（明信片式）"""
    w, h = img.size
    m = Image.new("RGBA", (w + border * 2, h + border * 2), (250, 247, 238, 255))
    m.paste(img, (border, border))
    if rot:
        m = m.rotate(rot, resample=Image.BICUBIC, expand=True)
        cx, cy = x + w / 2, y + h / 2
        put(frame, shadow(m.size[0], m.size[1]), cx - m.size[0] / 2 - 28, cy - m.size[1] / 2 - 28, a)
        put(frame, m, cx, cy, a, "mm")
        return
    put(frame, shadow(w + border * 2, h + border * 2), x - border - 28, y - border - 28, a)
    put(frame, m, x - border, y - border, a)


def photo(f, si, name, x, y, w, h, t, t0, z0, z1, c0, c1, dur, a=1.0, lab=None, rot=0.0, border=10):
    u = ease((t - t0) / dur)
    z = z0 + (z1 - z0) * u
    cx = c0[0] + (c1[0] - c0[0]) * u; cy = c0[1] + (c1[1] - c0[1]) * u
    img = kenburns(name, w, h, z, cx, cy)
    mounted(f, img, x, y, a, border=border, rot=rot)
    if lab:
        put(f, label(lab, NIGHTNESS[si] >= 0.5), x - 6, y + h + 28 + (abs(rot) * 6), a)


# ---------------------------------------------------------------- 第8集通用件
HJR = "huang_jinrong_portrait.jpg"
DYS = "du_yuesheng_portrait.jpg"
DYS2 = "du_yuesheng_2.jpg"
ZXL = "zhang_xiaolin_portrait.jpg"
COUNCIL = "french_council_old.jpg"
OPIUM = "opium_den.jpg"
GOLDC = (214, 168, 70)
GREYTXT = (128, 118, 100)


def pimg(name, w, z=1.0, fy=0.42, grey=0.0, h=None):
    """肖像/照片：按原图比例取宽 w；只做插值缩放与裁取，grey 为转灰程度"""
    sw, sh = src(name).size
    if h is None:
        h = int(round(w * sh / sw))
    img = kenburns(name, w, h, z, sw / 2, sh * fy)
    if grey > 0.01:
        g = ImageOps.grayscale(img.convert("RGB")).convert("RGBA")
        img = Image.blend(img, g, clamp(grey))
    return img


def darken(img, k, col=(12, 14, 26)):
    if k <= 0.01:
        return img
    ov = Image.new("RGBA", img.size, col + (int(255 * clamp(k)),))
    out = img.copy(); out.alpha_composite(ov)
    return out


def headings(f, si, items, t):
    """items: [(起始时刻, 标题)]，标题切换时交叉淡化"""
    for k, (t0, txt) in enumerate(items):
        a = fade(t, t0, 0.4) if k > 0 else 1.0
        if k + 1 < len(items):
            a *= 1 - fade(t, items[k + 1][0], 0.4)
        if a > 0:
            heading(f, si, txt, a)


def portrait_row(f, si, t, order, a=1.0, grey=0.0, z=1.0, y_mid=660, w=300, appear=None, lab_y=None):
    """三张肖像并置；appear: 每张的出现时刻"""
    lab_y = lab_y or y_mid + 250
    for k, (n, lab) in enumerate(order):
        ak = a * (fade(t, appear[k], 0.45) if appear else 1.0)
        if ak <= 0:
            continue
        img = pimg(n, w, z, grey=grey)
        x = 60 + k * 340
        mounted(f, img, x, y_mid - img.size[1] / 2, ak, border=8)
        put(f, label(lab, NIGHTNESS[si] >= 0.5), x - 6, lab_y, ak)


def arrow(d, p0, p1, col, w=6, head=22):
    d.line([p0, p1], fill=col, width=w)
    ang = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
    a1 = ang + 2.6; a2 = ang - 2.6
    d.polygon([p1, (p1[0] + head * math.cos(a1), p1[1] + head * math.sin(a1)),
               (p1[0] + head * math.cos(a2), p1[1] + head * math.sin(a2))], fill=col)


def box(im, xy, text, size=44, fill=(250, 245, 233, 255), outline=INK, tcol=INK, r=12, width=3):
    d = ImageDraw.Draw(im)
    d.rounded_rectangle(xy, r, fill=fill, outline=outline + (255,), width=width)
    ti = text_img(text, SERIF_K, size, tcol)
    x0, y0, x1, y1 = xy
    im.alpha_composite(ti, (int((x0 + x1 - ti.size[0]) / 2), int((y0 + y1 - ti.size[1]) / 2)))


def panel(w=1000, h=760, fill=(240, 233, 216, 255)):
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(im).rounded_rectangle((0, 0, w - 1, h - 1), 16, fill=fill, outline=INK + (255,), width=2)
    return im


def show_panel(f, im, a, x=40, y=360, tag=True):
    put(f, shadow(im.size[0], im.size[1]), x - 28, y - 28, a)
    put(f, im, x, y, a)
    if tag:
        put(f, shiyi_tag(), x + im.size[0] - 16, y + 16, a, "rt")


# ---------------------------------------------------------------- 镜 1 钩子
def scene1(t):
    si = 0
    f = bg(si)
    put(f, text_img("租界百年", SERIF_B, 40, GREYTXT), 540, 150, 1, "mt")
    sw_c = ct(0, 2) - 0.4
    title_on = cend(0, 4) - 0.2
    a0 = 1 - fade(t, sw_c, 0.6)
    if a0 > 0:  # 三大亨肖像并置推近
        u = ease(t / sw_c)
        portrait_row(f, si, t, [(HJR, "黄金荣"), (DYS, "杜月笙"), (ZXL, "张啸林")], a0, z=1.0 + 0.14 * u,
                     y_mid=640, appear=[0.15, 0.5, 0.85], lab_y=890)
        p = clamp((t - ct(0, 1) - 3.0) / 0.35)
        if p > 0:
            sc = 1.6 - 0.6 * ease_out(p)
            sm = seal("三大亨", 150, seed=8)
            sm = sm.resize((int(sm.size[0] * sc), int(sm.size[1] * sc)), Image.BICUBIC)
            put(f, sm, 540, 1080, clamp(p * 1.6) * a0, "mm")
        card_in(f, "黄金荣 · 杜月笙 · 张啸林", 540, 1220, t, ct(0, 1) + 3.6, size=48, anchor="mt", t1=sw_c)
    a1 = fade(t, sw_c, 0.6) * (1 - fade(t, title_on, 0.6))
    if a1 > 0:  # 法租界公董局旧楼：白天 → 夜里压暗
        u = clamp((t - sw_c) / (title_on - sw_c))
        img = kenburns(COUNCIL, 1000, 670, 1.0 + 0.16 * ease(u), 420, 280)
        img = darken(img, 0.55 * fade(t, ct(0, 3) - 0.3, 0.8))
        mounted(f, img, 40, 380, a1)
        put(f, label("法租界公董局"), 34, 1078, a1)
        card_in(f, (("白天", RED), (" · 巡捕房督察长", INK)), 60, 1170, t, ct(0, 2) + 0.4, size=48, t1=ct(0, 3) - 0.3)
        ao = fade(t, ct(0, 3) + 0.4, 0.5) * a1
        if ao > 0:  # 烟馆老照片：小幅面插入
            op = kenburns(OPIUM, 496, 293, 1.0, 248, 146)
            mounted(f, op, 500, 760, ao, border=10, rot=-3)
            put(f, label("烟馆", True), 520, 690, ao)
    if t >= title_on - 0.1:
        b = fade(t, title_on, 0.6)
        put(f, text_img("第八集", SERIF_B, 56, GREYTXT), 540, 520, b, "mt")
        put(f, text_img("《青帮大亨》", SERIF_K, 120, INK), 540, 600 + (1 - b) * 30, b, "mt")
        put(f, Image.new("RGBA", (480, 6), RED + (255,)), 540, 780, b, "mt")
    card_in(f, (("抓贼的人", INK), (" ＝ ", RED), ("做贼的人", INK)), 540, 1170, t, ct(0, 4) + 0.3, size=52, anchor="mt")
    return f


# ---------------------------------------------------------------- 镜 2 黄金荣上
def scene2(t):
    si = 1
    f = bg(si); heading(f, si, "黄金荣")
    s0 = SEGS[1]['start']
    u = ease((t - s0) / (SEGS[1]['end'] - s0))
    bgc = kenburns(COUNCIL, 1000, 670, 1.05 + 0.08 * u, 470, 300)
    bgc = with_alpha(Image.blend(bgc, ImageOps.grayscale(bgc.convert("RGB")).convert("RGBA"), 0.6), 0.45)
    put(f, bgc, 40, 380)
    put(f, label("法租界公董局"), 620, 1060, 0.9)
    img = pimg(HJR, 470, 1.0 + 0.12 * u, fy=0.4)
    mounted(f, img, 70, 400)
    put(f, label("黄金荣"), 64, 1100)
    card_in(f, (("1868", RED), (" · 生于苏州", INK)), 60, 1180, t, ct(1, 0) + 0.3, t1=ct(1, 1) - 0.3)
    card_in(f, "城隍庙裱画店学徒", 60, 1290, t, ct(1, 0) + 4.6, size=42, t1=ct(1, 1) - 0.3)
    card_in(f, (("1892", RED), (" · 进法租界巡捕房", INK)), 60, 1180, t, ct(1, 1) + 0.3)
    card_in(f, (("1917", RED), (" · 华人督察长", INK)), 60, 1290, t, ct(1, 2) + 4.2)
    card_in(f, "巡捕房里华人能坐的最高位子", 60, 1400, t, ct(1, 3) + 0.6, size=40)
    return f


# ---------------------------------------------------------------- 镜 3 门徒 · 口诀 · 卢小嘉
@functools.lru_cache(None)
def net_layout():
    rng = random.Random(17)
    cx, cy = 500, 380
    nodes = []
    for i in range(150):
        ang = rng.uniform(0, 2 * math.pi)
        r = 120 + 300 * math.sqrt(rng.random())
        nodes.append((r, cx + r * math.cos(ang) * 1.18, cy + r * math.sin(ang) * 0.92))
    nodes.sort()
    out = []
    for k, (r, x, y) in enumerate(nodes):
        par = (cx, cy)
        best = 1e9
        for (r2, x2, y2) in nodes[:k]:
            if r2 < r - 40:
                dd = (x - x2) ** 2 + (y - y2) ** 2
                if dd < best:
                    best = dd; par = (x2, y2)
        if best > 190 ** 2:
            par = (cx, cy)
        out.append((x, y, par))
    return out


@functools.lru_cache(None)
def round_portrait(d=170):
    im = pimg(HJR, d, 1.0, fy=0.3, h=d).copy()
    m = Image.new("L", (d, d), 0); ImageDraw.Draw(m).ellipse((0, 0, d - 1, d - 1), fill=255)
    im.putalpha(m)
    ring = Image.new("RGBA", (d + 12, d + 12), (0, 0, 0, 0))
    ImageDraw.Draw(ring).ellipse((0, 0, d + 11, d + 11), fill=RED + (255,))
    ring.alpha_composite(im, (6, 6))
    return ring


def network_panel(p, q):
    """门徒网络（示意）：p 门徒扩散进度，q 产业连线进度"""
    im = panel(1000, 760, (236, 229, 212, 255))
    d = ImageDraw.Draw(im)
    nodes = net_layout()
    n = int(len(nodes) * clamp(p))
    for x, y, par in nodes[:n]:
        d.line([par, (x, y)], fill=(150, 130, 110, 255), width=2)
    for x, y, par in nodes[:n]:
        d.ellipse((x - 7, y - 7, x + 7, y + 7), fill=INK + (255,))
    biz = [("戏院", (130, 160)), ("浴室", (870, 160)), ("茶楼", (500, 690))]
    for k, (nm, (bx, by)) in enumerate(biz):
        a = clamp((q - k * 0.25) / 0.3)
        if a <= 0:
            continue
        lay = Image.new("RGBA", im.size, (0, 0, 0, 0))
        ld = ImageDraw.Draw(lay)
        ld.line([(500, 380), (bx, by)], fill=RED + (255,), width=6)
        box(lay, (bx - 85, by - 42, bx + 85, by + 42), nm, 44, outline=RED, tcol=RED)
        im.alpha_composite(with_alpha(lay, a))
    rp = round_portrait()
    im.alpha_composite(rp, (500 - rp.size[0] // 2, 380 - rp.size[1] // 2))
    return im


def scene3(t):
    si = 2
    f = bg(si)
    s0 = SEGS[2]['start']
    sw_k = ct(2, 1) - 0.4
    sw_lu = ct(2, 3) - 0.4
    headings(f, si, [(s0, "门徒数以千计"), (sw_k, "一句口诀"), (sw_lu, "卢小嘉事件")], t)
    a0 = 1 - fade(t, sw_k, 0.6)
    if a0 > 0:
        p = ease((t - ct(2, 0) - 0.2) / 3.4); q = clamp((t - ct(2, 0) - 3.6) / 1.6)
        show_panel(f, network_panel(p, q), a0)
        put(f, label("门徒网络（示意）"), 34, 1146, a0)
        card_in(f, "门徒数以千计", 60, 1220, t, ct(2, 0) + 1.2, size=48, t1=sw_k)
        card_in(f, "开戏院 · 浴室 · 茶楼", 540, 1220, t, ct(2, 0) + 3.8, size=40, t1=sw_k)
    a1 = win(t, sw_k, sw_lu, 0.6)
    if a1 > 0:  # 口诀：黄 · 张 · 杜
        order = [(HJR, "黄金荣"), (ZXL, "张啸林"), (DYS, "杜月笙")]
        portrait_row(f, si, t, order, a1, z=1.0 + 0.06 * ease((t - sw_k) / 9), y_mid=620, lab_y=870)
        words = ["贪财", "善打", "会做人"]
        L = cend(2, 2) - ct(2, 2)
        for k, wd in enumerate(words):
            t0 = ct(2, 2) + k * L / 3 - 0.1
            pk = clamp((t - t0) / 0.3)
            if pk > 0:
                sc = 1.5 - 0.5 * ease_out(pk)
                sm = seal(wd, 104, seed=30 + k, rot=-3 + 3 * k)
                sm = sm.resize((int(sm.size[0] * sc), int(sm.size[1] * sc)), Image.BICUBIC)
                put(f, sm, 210 + k * 340, 1010, clamp(pk * 1.6) * a1, "mm")
        card_in(f, "上海人的口诀", 540, 1170, t, ct(2, 1) + 0.3, size=44, anchor="mt", t1=sw_lu)
    a2 = fade(t, sw_lu, 0.6)
    if a2 > 0:  # 卢小嘉事件：只用字卡叙事
        img = pimg(HJR, 250, 1.0, grey=0.5)
        mounted(f, img, 70, 380, a2)
        put(f, label("黄金荣"), 64, 760, a2)
        card_in(f, (("1924", RED), (" · 卢小嘉事件", INK)), 370, 390, t, ct(2, 3) + 0.2, size=48)
        card_in(f, "打了卢永祥之子卢小嘉", 370, 505, t, ct(2, 4) + 0.6, size=40)
        card_in(f, (("次日", RED), (" · 被军警抓走", INK)), 370, 615, t, ct(2, 4) + 4.6, size=40)
        b = fade(t, ct(2, 5) + 0.2, 0.5)
        if b > 0:
            for k, (n, nm, txt, x) in enumerate([(ZXL, "张啸林", "赴杭州说情", 110), (DYS, "杜月笙", "在上海花钱打点", 590)]):
                bk = fade(t, ct(2, 6) + k * 1.9 - 0.2, 0.5)
                img = pimg(n, 230, 1.0, fy=0.38, h=300)
                mounted(f, img, x, 840, b)
                put(f, label(nm), x - 6, 1160, b)
                card_in(f, txt, x - 10, 1230, t, ct(2, 6) + k * 1.9 - 0.2, size=40)
        card_in(f, (("花了", INK), ("上百万元", RED), ("，才把人赎回", INK)), 540, 1360, t, ct(2, 7) + 0.3, size=44, anchor="mt")
    return f


# ---------------------------------------------------------------- 镜 4 杜月笙上
def scene4(t):
    si = 3
    f = bg(si); heading(f, si, "杜月笙")
    s0 = SEGS[3]['start']
    u = ease((t - s0) / (SEGS[3]['end'] - s0))
    img = pimg(DYS, 540, 1.0 + 0.14 * u, fy=0.38)
    mounted(f, img, 270, 380)
    put(f, label("杜月笙"), 264, 1060)
    p = clamp((t - ct(3, 2) - 0.1) / 0.3)
    if p > 0:  # 外号印章
        sc = 1.6 - 0.6 * ease_out(p)
        sm = seal("莱阳梨", 140, seed=12, rot=-6)
        sm = sm.resize((int(sm.size[0] * sc), int(sm.size[1] * sc)), Image.BICUBIC)
        put(f, sm, 830, 900, clamp(p * 1.6) * (1 - fade(t, ct(3, 3) + 1.5)), "mm")
    card_in(f, (("1888", RED), (" · 生于浦东高桥", INK)), 60, 1170, t, ct(3, 1) + 0.3, t1=ct(3, 3) - 0.3)
    card_in(f, "水果行学徒 · 外号「莱阳梨」", 60, 1280, t, ct(3, 1) + 4.0, size=42, t1=ct(3, 3) - 0.3)
    a = fade(t, ct(3, 3) + 0.2, 0.5)
    if a > 0:  # 黄金荣公馆：小幅肖像
        hi = pimg(HJR, 210, 1.0, grey=0.3)
        mounted(f, hi, 800, 420, a, border=8, rot=3)
        put(f, label("黄金荣"), 806, 760, a)
    card_in(f, "进黄金荣公馆 · 受林桂生提拔", 60, 1170, t, ct(3, 3) + 0.4, size=42)
    card_in(f, (("由", INK), ("鸦片生意", RED), ("起家", INK)), 60, 1280, t, ct(3, 4) + 0.2, size=44)
    return f


# ---------------------------------------------------------------- 镜 5 三鑫
def org_panel(r):
    im = panel(1000, 760)
    d = ImageDraw.Draw(im)
    a1 = clamp(r / 0.5)
    lay = Image.new("RGBA", im.size, (0, 0, 0, 0))
    box(lay, (300, 70, 700, 200), "三鑫公司", 72, fill=(250, 240, 225, 255), outline=RED, tcol=RED, width=5)
    im.alpha_composite(with_alpha(lay, a1))
    names = [("黄金荣", 180), ("杜月笙", 500), ("张啸林", 820)]
    for k, (nm, x) in enumerate(names):
        a = clamp((r - 0.6 - k * 0.3) / 0.4)
        if a <= 0:
            continue
        lay = Image.new("RGBA", im.size, (0, 0, 0, 0))
        ld = ImageDraw.Draw(lay)
        ld.line([(x, 330), (500, 200)], fill=INK + (255,), width=4)
        box(lay, (x - 130, 330, x + 130, 440), nm, 52)
        im.alpha_composite(with_alpha(lay, a))
    roles = [("总经理", 500), ("副经理", 820)]
    for k, (rl, x) in enumerate(roles):
        a = clamp((r - 2.6 - k * 0.6) / 0.4)
        if a <= 0:
            continue
        ti = seal(rl, 84, seed=40 + k)
        im.alpha_composite(with_alpha(ti, a), (x - ti.size[0] // 2, 470))
    a = clamp((r - 1.6) / 0.4)
    if a > 0:
        ti = text_img("等人合伙", SERIF_B, 40, GREYTXT)
        im.alpha_composite(with_alpha(ti, a), (500 - ti.size[0] // 2, 640))
    return im


def flow_panel(r, stamp_r=None):
    """保险生意（示意）：鸦片商 —保险费→ 三鑫；货损 —照价赔→ 鸦片商"""
    im = panel(1000, 760)
    d = ImageDraw.Draw(im)
    box(im, (60, 300, 360, 440), "鸦片商", 56)
    box(im, (640, 300, 940, 440), "三鑫公司", 56, outline=RED, tcol=RED, width=5)
    p1 = clamp(r / 1.2)
    if p1 > 0:
        x1 = 370 + (260 * p1)
        arrow(d, (370, 330), (x1, 330), INK + (255,), 7)
        ti = text_img("交保险费", SERIF_B, 40, INK)
        im.alpha_composite(with_alpha(ti, p1), (500 - ti.size[0] // 2, 220))
        k = int((r * 1.6) % 3)
        for c in range(3):  # 钱袋在路上
            cx = 380 + ((r * 120 + c * 90) % 250)
            if cx < x1 - 20:
                d.ellipse((cx - 14, 316 - 14, cx + 14, 316 + 14), fill=GOLDC + (255,))
    p2 = clamp((r - 4.6) / 1.2)
    if p2 > 0:
        x2 = 630 - 260 * p2
        arrow(d, (630, 410), (x2, 410), RED + (255,), 7)
        ti = text_img("货被抢、被偷 · 照价赔", SERIF_B, 40, RED)
        im.alpha_composite(with_alpha(ti, p2), (500 - ti.size[0] // 2, 470))
    if stamp_r is not None and stamp_r > 0:  # 印花
        crate = (330, 560, 670, 720)
        d.rectangle(crate, fill=(196, 170, 130, 255), outline=INK + (255,), width=3)
        for y in (600, 640, 680):
            d.line([(334, y), (666, y)], fill=(150, 120, 90, 255), width=2)
        ti = text_img("鸦片货箱", SERIF_B, 32, INK)
        im.alpha_composite(ti, (500 - ti.size[0] // 2, 568))
        ps = clamp(stamp_r / 0.3)
        sc = 1.7 - 0.7 * ease_out(ps)
        sm = seal("印花", 110, seed=55, rot=-8)
        sm = sm.resize((int(sm.size[0] * sc), int(sm.size[1] * sc)), Image.BICUBIC)
        im.alpha_composite(with_alpha(sm, clamp(ps * 1.6)), (610 - sm.size[0] // 2, 668 - sm.size[1] // 2))
    return im


TIERS = ["法国总领事", "公董局", "巡捕房总巡", "下层巡捕"]


def share_panel(r, greyk=0.0):
    """分润层级（示意）：三鑫的钱按位分到每一层"""
    im = panel(1000, 760)
    d = ImageDraw.Draw(im)
    box(im, (50, 290, 280, 430), "三鑫", 64, outline=RED, tcol=RED, width=5)
    for k, nm in enumerate(TIERS):
        a = clamp((r - k * 0.9) / 0.4)
        if a <= 0:
            continue
        y = 60 + k * 170
        wdt = 300 + k * 60
        lay = Image.new("RGBA", im.size, (0, 0, 0, 0))
        ld = ImageDraw.Draw(lay)
        ld.line([(280, 360), (470, y + 60)], fill=GOLDC + (255,), width=5)
        box(lay, (470, y, 470 + wdt, y + 120), nm, 48)
        im.alpha_composite(with_alpha(lay, a))
        for c in range(2):  # 钱沿线走
            s = ((r * 0.8 + c * 0.5) % 1.0)
            cx = 280 + (470 - 280) * s; cy = 360 + (y + 60 - 360) * s
            d.ellipse((cx - 12, cy - 12, cx + 12, cy + 12), fill=GOLDC + (int(255 * a),))
    if greyk > 0:
        g = ImageOps.grayscale(im.convert("RGB")).convert("RGBA")
        g.putalpha(im.getchannel("A"))
        im = Image.blend(im, g, clamp(greyk))
    return im


def scene5(t):
    si = 4
    f = bg(si)
    s0 = SEGS[4]['start']
    sw_org = ct(4, 1) - 0.4
    sw_flow = ct(4, 2) - 0.3
    sw_share = ct(4, 5) - 0.4
    headings(f, si, [(s0, "鸦片"), (sw_org, "三鑫公司")], t)
    a0 = 1 - fade(t, sw_org, 0.6)
    if a0 > 0:  # 烟馆老照片：只许小幅面（约 1.1 倍）
        u = clamp((t - s0) / 5)
        op = kenburns(OPIUM, 560, 331, 1.0 + 0.05 * u, 248, 146)
        mounted(f, op, 260, 560, a0, border=12, rot=-2)
        put(f, label("烟馆"), 270, 960, a0)
    a1 = win(t, sw_org, sw_flow, 0.6)
    if a1 > 0:
        show_panel(f, org_panel(t - sw_org), a1)
    a2 = win(t, sw_flow, sw_share, 0.6)
    if a2 > 0:
        sr = (t - ct(4, 4) - 0.6) if t > ct(4, 4) else None
        show_panel(f, flow_panel(t - ct(4, 3) + 0.3 if t > ct(4, 3) - 0.3 else -1, sr), a2)
        put(f, label("三鑫的「保险」生意（示意）"), 34, 1146, a2)
        card_in(f, (("卖的不是鸦片", INK), (" · 是「保险」", RED)), 60, 1220, t, ct(4, 2) + 0.4, size=44, t1=ct(4, 3) + 0.2)
        card_in(f, (("保险费", INK), (" ＝ 货值一成", RED)), 60, 1220, t, ct(4, 3) + 0.6, size=44, t1=ct(4, 4) - 0.3)
        card_in(f, "货损照价赔", 600, 1220, t, ct(4, 3) + 4.9, size=44, t1=ct(4, 4) - 0.3)
        card_in(f, (("印花", RED), (" · 法租界里卖鸦片须贴", INK)), 60, 1220, t, ct(4, 4) + 1.0, size=44)
    a3 = fade(t, sw_share, 0.6)
    if a3 > 0:
        gk = fade(t, ct(4, 7) + 1.6, 1.2)
        show_panel(f, share_panel(t - ct(4, 5) + 0.2, gk), a3)
        put(f, label("分润层级（示意）"), 34, 1146, a3)
        card_in(f, (("层层有份", RED),), 60, 1220, t, ct(4, 6) + 0.2, size=48, t1=ct(4, 7) - 0.3)
        card_in(f, (("1937", RED), (" · 淞沪会战 · 三鑫解体", INK)), 60, 1220, t, ct(4, 7) + 0.3, size=46)
    return f


# ---------------------------------------------------------------- 镜 6 1927
def scene6(t):
    si = 5
    f = bg(si); heading(f, si, "1927")
    s0 = SEGS[5]['start']
    g = fade(t, s0 + 0.5, 3.0)
    u = ease((t - s0) / (SEGS[5]['end'] - s0))
    portrait_row(f, si, t, [(HJR, "黄金荣"), (DYS, "杜月笙"), (ZXL, "张啸林")], 1.0, grey=g, z=1.0 + 0.1 * u,
                 y_mid=620, lab_y=870)
    sw2 = ct(5, 1) - 0.3; sw4 = ct(5, 3) - 0.3
    card_in(f, (("1927", RED), (" · 中华共进会", INK)), 60, 990, t, ct(5, 0) + 0.3, size=52, t1=sw2)
    card_in(f, "配合清党", 60, 1110, t, ct(5, 0) + 2.6, size=44, t1=sw2)
    card_in(f, (("4 月 11 日夜", RED), (" · 工人领袖汪寿华被害", INK)), 60, 990, t, ct(5, 1) + 0.4, size=40, t1=sw4)
    card_in(f, (("次日", INK), (" · 四一二", RED)), 60, 1110, t, ct(5, 2) + 0.2, size=52, t1=sw4)
    card_in(f, "少将参议 · 顾问 · 虚衔", 60, 990, t, ct(5, 3) + 0.6, size=48)
    card_in(f, (("有衔", INK), ("无兵", RED)), 60, 1110, t, ct(5, 3) + 3.6, size=52)
    return f


# ---------------------------------------------------------------- 镜 7 杜月笙登顶
def scene7(t):
    si = 6
    f = bg(si)
    s0 = SEGS[6]['start']
    sw_bank = ct(6, 1) - 0.4
    sw_cmp = ct(6, 3) - 0.4
    headings(f, si, [(s0, "后来居上"), (sw_cmp, "杜月笙公馆 · 今")], t)
    a0 = 1 - fade(t, sw_bank, 0.6)
    if a0 > 0:
        u = ease((t - s0) / (sw_bank - s0))
        img = pimg(DYS2, 400, 1.0 + 0.08 * u, fy=0.35, h=560)
        mounted(f, img, 340, 380, a0)
        put(f, label("杜月笙"), 334, 1030, a0)
        card_in(f, (("1930 年代", RED), (" · 杜月笙后来居上", INK)), 60, 1150, t, ct(6, 0) + 0.3, size=46)
    a1 = win(t, sw_bank, sw_cmp, 0.6)
    if a1 > 0:
        u = ease((t - sw_bank) / (sw_cmp - sw_bank))
        img = kenburns("du_with_daili.jpg", 1000, 553, 1.0 + 0.1 * u, 350 + 10 * u, 190)
        mounted(f, img, 40, 400, a1)
        put(f, label("杜月笙与戴笠等合影"), 34, 985, a1)
        card_in(f, (("1929", RED), (" · 中汇银行", INK)), 60, 1080, t, ct(6, 1) + 0.6, size=46, t1=ct(6, 2) - 0.3)
        card_in(f, (("1929", RED), (" · 公董局华董", INK)), 60, 1190, t, ct(6, 1) + 4.2, size=46, t1=ct(6, 2) - 0.3)
        card_in(f, (("1933", RED), (" · 恒社", INK)), 60, 1080, t, ct(6, 2) + 0.4, size=46, t1=sw_cmp)
        card_in(f, "门生多是银行、商界头面人物", 60, 1190, t, ct(6, 2) + 2.6, size=42, t1=sw_cmp)
    a2 = fade(t, sw_cmp, 0.6)
    if a2 > 0:  # 今昔对比
        put(f, text_img("当年", SERIF_B, 40, INK), 275, 345, a2, "mt")
        put(f, text_img("今天", SERIF_B, 40, RED), 805, 345, a2, "mt")
        img = pimg(DYS, 470, 1.0, fy=0.4, h=620)
        mounted(f, img, 40, 420, a2)
        put(f, label("杜月笙"), 34, 1068, a2)
        u = clamp((t - sw_cmp) / 7)
        img2 = kenburns("du_gongguan.jpg", 470, 620, 1.0 + 0.08 * ease(u), 430, 290)
        a3 = fade(t, sw_cmp + 0.5, 0.6)
        mounted(f, img2, 570, 420, a3)
        put(f, label("杜月笙公馆（今东湖宾馆）"), 534, 1068, a3)
        card_in(f, (("水果行学徒", INK), (" → ", RED), ("银行家", RED)), 540, 1160, t, ct(6, 3) + 1.2, size=48, anchor="mt")
    return f


# ---------------------------------------------------------------- 镜 8 三种下场（张 · 杜）
def scene8(t):
    si = 7
    f = bg(si); heading(f, si, "三条路")
    s0 = SEGS[7]['start']
    sw_z = ct(7, 1) - 0.4
    sw_d = ct(7, 3) - 0.4
    sw_tomb = ct(7, 4) - 0.4
    a0 = 1 - fade(t, sw_z, 0.6)
    if a0 > 0:
        portrait_row(f, si, t, [(HJR, "黄金荣"), (DYS, "杜月笙"), (ZXL, "张啸林")], a0, y_mid=620, lab_y=870)
        card_in(f, (("1937", RED), (" 年之后 · 三条路", INK)), 540, 990, t, ct(7, 0) + 0.3, size=52, anchor="mt")
    a1 = win(t, sw_z, sw_d, 0.6)
    if a1 > 0:  # 张啸林：只许肖像 + 字卡
        u = ease((t - sw_z) / (sw_d - sw_z))
        img = pimg(ZXL, 440, 1.0 + 0.08 * u, fy=0.38, grey=fade(t, ct(7, 2) + 0.5, 2.0))
        mounted(f, img, 320, 380, a1)
        put(f, label("张啸林"), 314, 1000, a1)
        card_in(f, "留在上海 · 投靠日本人", 60, 1100, t, ct(7, 1) + 0.3, size=46, t1=ct(7, 2) - 0.3)
        card_in(f, (("1940", RED), (" · 张啸林被刺", INK)), 60, 1100, t, ct(7, 2) + 0.4, size=48)
        card_in(f, "华格臬路（今宁海西路）张公馆", 60, 1210, t, ct(7, 2) + 3.4, size=40)
    a2 = win(t, sw_d, sw_tomb, 0.6)
    if a2 > 0:
        u = ease((t - sw_d) / (sw_tomb - sw_d))
        img = pimg(DYS, 420, 1.0 + 0.06 * u, fy=0.38)
        mounted(f, img, 330, 380, a2)
        put(f, label("杜月笙"), 324, 915, a2)
        card_in(f, (("赴香港", INK), (" → ", RED), ("重庆 · 募捐抗日", INK)), 60, 1100, t, ct(7, 3) + 0.3, size=46)
    a3 = fade(t, sw_tomb, 0.6)
    if a3 > 0:
        u = clamp((t - sw_tomb) / 8)
        img = kenburns("du_tomb.jpg", 1000, 562, 1.0 + 0.1 * ease(u), 420, 230)
        mounted(f, img, 40, 400, a3)
        put(f, label("杜月笙墓 · 台湾"), 34, 990, a3)
        card_in(f, (("1949", RED), (" · 离开上海赴港", INK)), 60, 1090, t, ct(7, 4) + 0.3, size=44)
        card_in(f, (("1951", RED), (" · 杜月笙病逝香港 · 葬于台湾", INK)), 60, 1200, t, ct(7, 4) + 3.2, size=42)
    return f


# ---------------------------------------------------------------- 镜 9 黄金荣收束
@functools.lru_cache(None)
def news_base():
    """《自白书》报纸版式字卡（只有文字版式 + 包内真肖像，标示意；不画任何扫街画面）"""
    w, h = 1000, 860
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, w - 1, h - 1), fill=(232, 224, 204, 255), outline=(120, 110, 95, 255), width=2)
    rng = np.random.default_rng(5)
    arr = np.array(im).astype(np.float32)
    arr[..., :3] += rng.normal(0, 4, (h, w, 1))
    im = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    d.line([(40, 120), (w - 40, 120)], fill=(60, 55, 50, 255), width=4)
    d.line([(40, 130), (w - 40, 130)], fill=(60, 55, 50, 255), width=1)
    yr = text_img("1951", SERIF_B, 40, (90, 80, 70))
    im.alpha_composite(yr, (50, 50))
    tt = text_img("自白书", SERIF_K, 132, (30, 28, 26))
    im.alpha_composite(tt, (w - 60 - tt.size[0], 155))
    pi = pimg(HJR, 300, 1.0, fy=0.4, h=420, grey=1.0)
    m = Image.new("RGBA", (pi.size[0] + 8, pi.size[1] + 8), (60, 55, 50, 255)); m.paste(pi, (4, 4))
    im.alpha_composite(m, (50, 160))
    rr = random.Random(9)
    for col in range(3):  # 文字栏：灰条，不写具体内容
        x0 = 400 + col * 200 if col < 3 else 0
        for k in range(22):
            y = 330 + k * 22
            if y > 800: break
            ln = rr.uniform(120, 170)
            d.rectangle((x0, y, x0 + ln, y + 9), fill=(120, 112, 100, 255))
    for k in range(12):
        y = 620 + k * 18
        d.rectangle((50, y, 50 + rr.uniform(220, 300), y + 8), fill=(120, 112, 100, 255))
    d.line([(390, 320), (390, 820)], fill=(150, 140, 125, 255), width=1)
    return im


def scene9(t):
    si = 8
    s0 = SEGS[8]['start']
    ec = ENDCARD
    xf = ease((t - ec) / 0.7)
    if xf >= 1:
        return endcard(t)
    f = bg(si)
    sw_news = ct(8, 2) - 0.4
    sw_die = ct(8, 5) - 0.4
    sw_park = ct(8, 6) - 0.4
    sw_isle = ct(8, 7) - 0.4
    headings(f, si, [(s0, "黄金荣"), (sw_news, "《自白书》"), (sw_die, "黄金荣"), (sw_park, "漕河泾花园 · 今"), (sw_isle, "下一集")], t)
    a0 = 1 - fade(t, sw_news, 0.6)
    if a0 > 0:
        u = ease((t - s0) / (sw_news - s0))
        img = pimg(HJR, 480, 1.0 + 0.1 * u, fy=0.4)
        mounted(f, img, 300, 380, a0)
        put(f, label("黄金荣"), 294, 1090, a0)
        card_in(f, "沦陷期间 · 称病装糊涂", 60, 1170, t, ct(8, 1) + 0.3, size=46)
        card_in(f, "不为日本人做事", 60, 1280, t, ct(8, 1) + 2.6, size=46)
    a1 = win(t, sw_news, sw_die, 0.6)
    if a1 > 0:
        put(f, shadow(1000, 860), 12, 332, a1)
        put(f, news_base(), 40, 360, a1)
        put(f, shiyi_tag(), 1024, 376, a1, "rt")
        put(f, label("《自白书》登报（示意）"), 34, 1246, a1)
        card_in(f, (("1951", RED), (" · 登报《自白书》 · 坦白悔过", INK)), 60, 1320, t, ct(8, 2) + 0.4, size=42)
    a2 = win(t, sw_die, sw_park, 0.6)
    if a2 > 0:
        img = pimg(HJR, 480, 1.1, fy=0.4, grey=1.0)
        mounted(f, img, 300, 380, a2)
        put(f, label("黄金荣"), 294, 1090, a2)
        card_in(f, (("1953", RED), (" · 黄金荣病逝上海", INK)), 60, 1180, t, ct(8, 5) + 0.3, size=48)
    a3 = win(t, sw_park, sw_isle, 0.6)
    if a3 > 0:  # 今昔对比：黄金荣漕河泾花园旧址 → 桂林公园
        put(f, text_img("当年", SERIF_B, 40, INK), 275, 345, a3, "mt")
        put(f, text_img("今天", SERIF_B, 40, RED), 805, 345, a3, "mt")
        img = pimg(HJR, 470, 1.0, fy=0.4, h=620, grey=1.0)
        mounted(f, img, 40, 420, a3)
        put(f, label("黄金荣"), 34, 1068, a3)
        u = clamp((t - sw_park) / 6)
        img2 = kenburns("guilin_park_lake.jpg", 470, 620, 1.0 + 0.08 * ease(u), 400 + 40 * u, 236)
        a4 = fade(t, sw_park + 0.5, 0.6)
        mounted(f, img2, 570, 420, a3 * a4)
        put(f, label("桂林公园（今）"), 564, 1068, a3 * a4)
        card_in(f, (("漕河泾花园旧址", INK), (" → ", RED), ("今桂林公园", RED)), 540, 1160, t, ct(8, 6) + 0.2, size=44, anchor="mt")
    a5 = fade(t, sw_isle, 0.8)
    if a5 > 0:  # 钩下集：公董局旧楼渐暗
        u = clamp((t - sw_isle) / (ec - sw_isle))
        img = kenburns(COUNCIL, 1000, 670, 1.1 + 0.08 * u, 420, 280)
        img = darken(img, 0.25 + 0.5 * ease(u))
        mounted(f, img, 40, 380, a5)
        put(f, label("法租界公董局"), 34, 1078, a5)
        p = clamp((t - ct(8, 8) - 2.0) / 0.35)
        if p > 0:
            sc = 1.6 - 0.6 * ease_out(p)
            sm = seal("孤岛", 170, seed=77)
            sm = sm.resize((int(sm.size[0] * sc), int(sm.size[1] * sc)), Image.BICUBIC)
            put(f, sm, 540, 1250, clamp(p * 1.6) * a5, "mm")
    if xf > 0:
        return Image.blend(f, endcard(t), xf)
    return f


ENDCARD = round(SEGS[8]['chunks'][-1]['start'] - 0.35, 2)


def endcard(t):
    f = background(0.85).copy()
    r = t - ENDCARD
    a = fade(r, 0.2, 0.6)
    put(f, seal("租界百年", 170, seed=21), 540, 520 + (1 - a) * 30, a, "mt")
    b = fade(r, 0.6, 0.6)
    put(f, text_img("第八集", SERIF_B, 56, (200, 190, 170)), 540, 790, b, "mt")
    put(f, text_img("青帮大亨", SERIF_K, 128, LIGHT), 540, 860 + (1 - b) * 20, b, "mt")
    c = fade(r, 1.2, 0.6)
    put(f, Image.new("RGBA", (380, 6), RED + (255,)), 540, 1060, c, "mt")
    put(f, text_img("熊吉大王", SERIF_B, 52, LIGHT), 540, 1095, c, "mt")
    e = fade(r, 1.8, 0.6)
    put(f, text_img("下一集 ·《孤岛》", SERIF_B, 46, GOLD), 540, 1260, e, "mt")
    return f


SCENES = [scene1, scene2, scene3, scene4, scene5, scene6, scene7, scene8, scene9]

# ---------------------------------------------------------------- 字幕 / 水印
SUB_EVENTS = []
for s in SEGS:
    for c in s['chunks']:
        for g0, g1, lines in c['groups']:
            SUB_EVENTS.append((g0, g1, tuple(lines)))
SUB_SHOW = []
for k, (g0, g1, lines) in enumerate(SUB_EVENTS):
    nxt = SUB_EVENTS[k + 1][0] if k + 1 < len(SUB_EVENTS) else 1e9
    SUB_SHOW.append((g0, min(g1 + 0.3, nxt), lines))


@functools.lru_cache(None)
def sub_img(lines):
    ims = [text_img(l, SANS_B, 56, (255, 255, 255), stroke=5, stroke_color=(20, 22, 28)) for l in lines]
    w = max(i.size[0] for i in ims); lh = 78
    out = Image.new("RGBA", (w, lh * len(ims) + 10), (0, 0, 0, 0))
    for k, i in enumerate(ims):
        out.alpha_composite(i, ((w - i.size[0]) // 2, k * lh))
    return out


def subtitles(f, t):
    for g0, g1, lines in SUB_SHOW:
        if g0 <= t < g1:
            a = min(clamp((t - g0) / 0.1 + 0.2), clamp((g1 - t) / 0.1))
            put(f, sub_img(lines), 540, 1535, a, "mt")


@functools.lru_cache(None)
def watermark():
    return text_img("熊吉大王", SANS_B, 34, (255, 255, 255), stroke=2, stroke_color=(40, 40, 40))


def frame_at(n):
    t = n / FPS
    si = 0
    for i, s in enumerate(SEGS):
        if t >= s['start']:
            si = i
    f = SCENES[si](t)
    XF = 0.25
    if si + 1 < len(SEGS) and t > SEGS[si + 1]['start'] - XF:
        w = (t - (SEGS[si + 1]['start'] - XF)) / (2 * XF)
        f = Image.blend(f, SCENES[si + 1](t), ease(w))
    elif si > 0 and t < SEGS[si]['start'] + XF:
        w = (t - (SEGS[si]['start'] - XF)) / (2 * XF)
        f = Image.blend(SCENES[si - 1](t), f, ease(w))
    subtitles(f, t)
    put(f, watermark(), W - 36, H - 150, 0.5, "rt")
    return f.convert("RGB")


def scene_frames():
    b = [int(round(s['start'] * FPS)) for s in SEGS] + [NFRAMES]
    return [(b[i], b[i + 1]) for i in range(len(SEGS))]


if __name__ == "__main__":
    import subprocess
    mode = sys.argv[1]
    if mode == "still":
        os.makedirs(f"{WORK}/stills", exist_ok=True)
        for tt in sys.argv[2:]:
            n = int(round(float(tt) * FPS))
            frame_at(n).save(f"{WORK}/stills/still_{float(tt):07.2f}.jpg", quality=88)
    elif mode == "scene":
        i = int(sys.argv[2])
        a, b = scene_frames()[i]
        out = f"{WORK}/scenes/s{i+1}.mp4"
        tmp = out.replace(".mp4", ".part.mp4")
        os.makedirs(os.path.dirname(out), exist_ok=True)
        p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                              "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "18",
                              "-preset", "veryfast", "-pix_fmt", "yuv420p", "-r", str(FPS), tmp], stdin=subprocess.PIPE)
        for n in range(a, b):
            p.stdin.write(frame_at(n).tobytes())
        p.stdin.close()
        if p.wait() == 0:
            os.replace(tmp, out)
            print("ok", out, b - a)
        else:
            sys.exit(1)
