# -*- coding: utf-8 -*-
"""配乐与环境音效分轨（全部代码合成，无外部采样）；48kHz 立体声 24-bit FLAC
第8集《青帮大亨》：A 羽调五声古筝 + 低音拉弦长音 + 低沉铺底；三鑫 / 1927 / 三条路加暗线鼓点"""
import math, subprocess, sys
import numpy as np
from scipy.signal import fftconvolve, butter, sosfilt
import script_data as SD

SR = 48000
SEGS, TOTAL = SD.build()
NFRAMES = int(round(TOTAL * 24))
N = NFRAMES * SR // 24
LEN = N / SR
rng = np.random.default_rng(2028)


def ct(si, cj):
    return SEGS[si]['chunks'][cj]['start']


def cend(si, cj):
    return SEGS[si]['chunks'][cj]['end']


def bp(x, lo, hi, order=2):
    return sosfilt(butter(order, [lo, hi], btype="band", fs=SR, output="sos"), x)


def lp(x, f, order=2):
    return sosfilt(butter(order, f, btype="low", fs=SR, output="sos"), x)


def hp(x, f, order=2):
    return sosfilt(butter(order, f, btype="high", fs=SR, output="sos"), x)


def add(buf, sig, t, gain=1.0, pan=0.0):
    i = int(t * SR)
    if i >= N or i < 0: return
    sig = sig[: N - i]
    l = math.cos((pan + 1) * math.pi / 4); r = math.sin((pan + 1) * math.pi / 4)
    buf[i:i + len(sig), 0] += sig * gain * l * 1.414
    buf[i:i + len(sig), 1] += sig * gain * r * 1.414


def reverb(x, secs=2.2, mix=0.28, seed=1):
    r = np.random.default_rng(seed)
    n = int(secs * SR)
    env = np.exp(-np.linspace(0, 7, n))
    out = np.zeros_like(x)
    for ch in range(2):
        ir = lp(r.normal(0, 1, n) * env, 6000)
        ir /= np.sqrt(np.sum(ir ** 2))
        out[:, ch] = fftconvolve(x[:, ch], ir)[: len(x)]
    return x * (1 - mix) + out * mix * 1.6


def env_curve(points):
    ts = np.array([p[0] for p in points]); gs = np.array([p[1] for p in points])
    return np.interp(np.arange(N) / SR, ts, gs)


def mtof(m):
    return 440 * 2 ** ((m - 69) / 12)


# ---------------------------------------------------------------- 乐器
def pluck(freq, dur=2.6, decay=None, bright=6.0):
    """Karplus-Strong 拨弦（古筝 / 低音提琴共用）"""
    n = int(dur * SR)
    L = max(2, int(SR / freq))
    buf = lp(rng.uniform(-1, 1, L), min(freq * bright, 9000), 1)
    decay = decay if decay is not None else (0.996 if freq < 400 else 0.993)
    reps = n // L + 1
    out = np.empty(reps * L)
    cur = buf.copy()
    for k in range(reps):  # 按周期向量化
        out[k * L:(k + 1) * L] = cur
        cur = decay * 0.5 * (cur + np.roll(cur, -1))
    out = out[:n]
    out *= np.minimum(1, np.arange(n) / (0.002 * SR))
    out[-1500:] *= np.linspace(1, 0, 1500)
    return out


def zheng(freq, dur=2.6):
    o = pluck(freq, dur)
    return (o * 0.6 + bp(o, 180, 2400, 1) * 0.6) * 0.5


def dizi(freq, dur, vib=5.2):
    n = int(dur * SR); tt = np.arange(n) / SR
    vibr = 1 + 0.006 * np.sin(2 * math.pi * vib * tt) * np.clip((tt - 0.35) / 0.4, 0, 1)
    ph = 2 * math.pi * np.cumsum(freq * vibr) / SR
    tone = np.sin(ph) + 0.32 * np.sin(2 * ph) + 0.12 * np.sin(3 * ph) + 0.05 * np.sin(4 * ph)
    breath = bp(rng.normal(0, 1, n), freq * 0.9, min(freq * 4, 16000), 2) * 0.25
    att = np.clip(tt / 0.12, 0, 1); rel = np.clip((dur - tt) / 0.35, 0, 1)
    return (tone + breath) * att * rel * 0.22


def pad(f0, dur, bright=900):
    n = int(dur * SR); tt = np.arange(n) / SR
    s = sum(np.sin(2 * math.pi * f0 * m * tt + rng.uniform(0, 6)) / m ** 1.4 for m in (1, 2, 3, 4))
    lfo = 0.75 + 0.25 * np.sin(2 * math.pi * 0.07 * tt)
    env = np.clip(tt / 3, 0, 1) * np.clip((dur - tt) / 3, 0, 1)
    return lp(s, bright) * lfo * env * 0.08


def piano(freq, dur=1.2):
    n = int(dur * SR); tt = np.arange(n) / SR
    s = 0
    for m, a in ((1, 1.0), (2, 0.45), (3, 0.22), (4, 0.12), (5, 0.06)):
        s = s + a * np.sin(2 * math.pi * freq * m * 1.0006 ** m * tt) * np.exp(-tt * (2.2 + m * 0.9))
    att = np.clip(tt / 0.004, 0, 1); rel = np.clip((dur - tt) / 0.08, 0, 1)
    return s * att * rel * 0.18


def horn(freq, dur):
    """弱音小号/单簧管感的长音（锯齿 + 低通 + 颤音）"""
    n = int(dur * SR); tt = np.arange(n) / SR
    vib = 1 + 0.005 * np.sin(2 * math.pi * 5.5 * tt) * np.clip((tt - 0.25) / 0.3, 0, 1)
    ph = np.cumsum(freq * vib) / SR
    saw = 2 * (ph % 1) - 1
    s = lp(saw, freq * 3.2, 2)
    att = np.clip(tt / 0.06, 0, 1); rel = np.clip((dur - tt) / 0.12, 0, 1)
    return s * att * rel * 0.16


def ride(dur=0.5):
    n = int(dur * SR); tt = np.arange(n) / SR
    s = bp(rng.normal(0, 1, n), 5000, 12000) * np.exp(-tt * 9)
    s += 0.25 * sum(np.sin(2 * math.pi * f * tt) for f in (3170, 4310, 5530)) * np.exp(-tt * 7)
    return s * 0.12


def brush(dur=0.18):
    n = int(dur * SR); tt = np.arange(n) / SR
    e = np.clip(tt / 0.03, 0, 1) * np.exp(-tt * 18)
    return bp(rng.normal(0, 1, n), 1500, 7000) * e * 0.12


def kick(dur=0.3):
    n = int(dur * SR); tt = np.arange(n) / SR
    return np.sin(2 * math.pi * (55 + 50 * np.exp(-tt * 30)) * tt) * np.exp(-tt * 12) * 0.35


PENTA = [57, 60, 62, 64, 67]  # A 羽调五声（A C D E G），偏暗
SCALE = [p + 12 * o for o in (-1, 0, 1) for p in PENTA]
ROOTS = [45, 45, 41, 45, 40, 38, 43, 40, 45]          # 每镜铺底根音
DENS = [0.55, 0.6, 0.62, 0.6, 0.35, 0.2, 0.62, 0.35, 0.45]  # 古筝密度：三鑫、1927、三条路收紧
PULSE = {4: 0.6, 5: 1.0, 7: 0.7}                      # 低沉鼓点（暗线）


def erhu(freq, dur):
    """低音域拉弦长音（借笛子合成改低、颤音放慢）"""
    return lp(dizi(freq, dur, vib=4.2), 2600, 2) * 1.3


def music():
    buf = np.zeros((N, 2))
    beat = 60 / 66
    for i, s in enumerate(SEGS):  # 段铺底
        st = max(0, s['start'] - 1.5); en = min(LEN, s['end'] + 1.5)
        add(buf, pad(mtof(ROOTS[i] - 12), en - st, 700), st, 1.0)
        add(buf, pad(mtof(ROOTS[i] - 5), en - st, 900), st, 0.45, pan=0.3)
        add(buf, pad(mtof(ROOTS[i] + 3), en - st, 900), st, 0.25, pan=-0.3)
    t = 0.1; idx = 5
    ec = SEGS[8]['chunks'][-1]['start'] - 0.35
    while t < ec:
        si = max(i for i, s in enumerate(SEGS) if t >= s['start'] - 0.01)
        if rng.random() < DENS[si]:
            idx = int(np.clip(idx + rng.choice([-2, -1, -1, 1, 1, 2, 0]), 2, len(SCALE) - 4))
            add(buf, zheng(mtof(SCALE[idx])), t + rng.uniform(-0.01, 0.01), 0.5, pan=rng.uniform(-0.4, 0.4))
            if rng.random() < 0.2:
                add(buf, zheng(mtof(SCALE[idx] - 12)), t, 0.32, pan=-0.2)
        t += beat * (0.5 if rng.random() < 0.25 else 1.0)
    for i, g in PULSE.items():  # 暗线鼓点：两拍一下
        s = SEGS[i]
        tb = s['start'] + 0.3
        while tb < s['end'] - 0.5:
            add(buf, kick(0.45), tb, 0.9 * g)
            add(buf, kick(0.3), tb + beat * 0.5, 0.35 * g)
            tb += beat * 2
    for s in SEGS[1:]:  # 段首刮奏（下行）
        for k, nn in enumerate([81, 79, 76, 74, 72, 69, 67, 64]):
            add(buf, zheng(mtof(nn), 1.6), s['start'] - 0.6 + k * 0.05, 0.16, pan=0.5 - k * 0.12)
    phrases = [(SEGS[1]['start'] + 3, [69, 67, 64, 62, 64]), (SEGS[3]['start'] + 4, [64, 67, 69, 72, 69]),
               (SEGS[6]['start'] + 3, [69, 72, 74, 76, 74]), (SEGS[8]['start'] + 3, [64, 62, 60, 57])]
    for st, notes in phrases:
        tt = st
        for k, nn in enumerate(notes):
            d = beat * (2 if k < len(notes) - 1 else 4)
            add(buf, erhu(mtof(nn - 12), d + 0.3), tt, 0.55, pan=0.15)
            tt += d
    for nn in (45, 52, 57, 60, 64):  # 片尾 Am 长和弦
        add(buf, zheng(mtof(nn), 5.0), ec + 0.8, 0.5)
    add(buf, erhu(mtof(57), 3.5), ec + 0.8, 0.5)
    buf = reverb(buf, 2.2, 0.28, seed=3)
    fi = int(0.12 * SR); fo = int(2.2 * SR)
    buf[:fi] *= np.linspace(0, 1, fi)[:, None]
    buf[-fo:] *= np.linspace(1, 0.02, fo)[:, None]
    return buf


# ---------------------------------------------------------------- 环境与音效
def noise(n):
    return rng.normal(0, 1, n)


def brown(n):
    x = hp(np.cumsum(rng.normal(0, 1, n)), 20, 1)
    return x / (np.std(x) + 1e-9)


def tick(dur=0.08):
    n = int(dur * SR); tt = np.arange(n) / SR
    return bp(noise(n), 1500, 6000) * np.exp(-tt * 80) * 0.5


def thump(dur=0.35):
    n = int(dur * SR); tt = np.arange(n) / SR
    body = np.sin(2 * math.pi * (70 + 60 * np.exp(-tt * 30)) * tt) * np.exp(-tt * 14)
    return (body + bp(noise(n), 800, 5000) * np.exp(-tt * 60) * 0.5) * 0.9


def swish(dur=0.6):
    n = int(dur * SR); tt = np.arange(n) / SR
    return bp(noise(n), 1200, 7000) * np.sin(math.pi * np.clip(tt / dur, 0, 1)) ** 2 * 0.25


def bell(freq, dur=4.0):
    n = int(dur * SR); tt = np.arange(n) / SR
    s = sum(a * np.sin(2 * math.pi * freq * m * tt) * np.exp(-tt * d) for m, a, d in
            ((0.5, 0.5, 0.6), (1, 1, 0.9), (2.4, 0.5, 1.6), (3.0, 0.3, 2.4), (4.2, 0.2, 3.2)))
    return s * 0.2


def tram_bell():
    n = int(0.5 * SR); tt = np.arange(n) / SR
    s = sum(a * np.sin(2 * math.pi * f * tt) for f, a in ((1850, 1), (2710, 0.5), (4400, 0.25))) * np.exp(-tt * 7)
    return s * 0.18


def hoof(dur=0.09):
    n = int(dur * SR); tt = np.arange(n) / SR
    return (lp(noise(n), 900) * 0.8 + np.sin(2 * math.pi * 140 * tt)) * np.exp(-tt * 55) * 0.5


def murmur(dur, voices=14, lo=250, hi=2800):
    n = int(dur * SR)
    out = np.zeros(n)
    for v in range(voices):
        src = bp(noise(n), rng.uniform(lo, lo * 1.8), rng.uniform(hi * 0.6, hi), 2)
        syl = (np.sin(2 * math.pi * rng.uniform(3, 5.5) * np.arange(n) / SR + rng.uniform(0, 6)) > rng.uniform(-0.2, 0.4)).astype(float)
        out += src * np.clip(lp(syl, 18, 1), 0, 1) * rng.uniform(0.5, 1)
    return out / (np.std(out) + 1e-9) * 0.035


def place(buf, sig, t0, t1, gain, fade_in=1.5, fade_out=1.5, roll=240):
    n0 = int(t0 * SR); m = sig[: max(0, min(len(sig), N - n0))]
    tt = np.arange(len(m)) / SR; d = (t1 - t0)
    e = np.clip(tt / fade_in, 0, 1) * np.clip((d - tt) / fade_out, 0, 1)
    buf[n0:n0 + len(m), 0] += m * e * gain
    buf[n0:n0 + len(m), 1] += np.roll(m * e, roll) * gain


def whistle(dur=0.9):
    """巡捕哨子（两段）"""
    n = int(dur * SR); tt = np.arange(n) / SR
    tr = 1 + 0.02 * np.sin(2 * math.pi * 28 * tt)
    ph = 2 * math.pi * np.cumsum(2800 * tr) / SR
    e = np.clip(tt / 0.03, 0, 1) * np.clip((dur - tt) / 0.08, 0, 1)
    e = e * (1 - 0.8 * ((tt > 0.35) & (tt < 0.42)))
    return (np.sin(ph) * 0.4 + bp(noise(n), 2200, 4000) * 0.2) * e * 0.25


def rustle(dur=0.8):
    """翻报纸"""
    n = int(dur * SR); tt = np.arange(n) / SR
    crack = (rng.random(n) < 0.004) * rng.normal(0, 1, n) * 3
    s = bp(noise(n) * 0.4 + crack, 800, 9000) * np.sin(math.pi * np.clip(tt / dur, 0, 1))
    return s * 0.3


def clock_ticks(t0, t1, buf):
    t = t0; k = 0
    while t < t1:
        add(buf, tick(0.05), t, 0.45 if k % 2 == 0 else 0.3, 0.2)
        t += 1.0; k += 1


def fx():
    buf = np.zeros((N, 2))
    buf += np.stack([lp(brown(N), 600), lp(brown(N), 600)], 1) * 0.02  # 全程城市底噪
    S = SEGS
    L3 = S[2]['chunks'][2]['end'] - S[2]['chunks'][2]['start']
    # 镜1：三张肖像依次出现、印章、哨子、夜里
    for k in range(3):
        add(buf, swish(0.4), 0.1 + k * 0.35, 0.5, -0.4 + k * 0.4)
    add(buf, thump(), ct(0, 1) + 3.05, 0.75)
    place(buf, murmur(S[0]['end'] - ct(0, 2) + 1, 12), ct(0, 2) - 0.4, S[0]['end'], 0.6)
    add(buf, whistle(), ct(0, 2) + 1.2, 0.7, 0.3)
    add(buf, thump(0.4), cend(0, 4) - 0.2, 0.5)
    # 镜2：巡捕房——远处哨子、脚步
    add(buf, whistle(0.7), ct(1, 1) + 1.5, 0.35, -0.4)
    for k in range(10):
        add(buf, tick(0.06), ct(1, 1) + 2.5 + k * 0.5, 0.25, -0.2)
    # 镜3：门徒网络扩散（细碎点击）、口诀三印、卢小嘉
    for k in range(18):
        add(buf, tick(0.04), ct(2, 0) + 0.2 + k * 0.19, 0.25, rng.uniform(-0.6, 0.6))
    for k in range(3):
        add(buf, thump(), ct(2, 2) + k * L3 / 3 + 0.05, 0.6)
    place(buf, murmur(8, 10), ct(2, 3), ct(2, 5), 0.5)
    # 镜4：水果行人声、莱阳梨印章
    place(buf, murmur(7, 12, 220, 3000), ct(3, 1), ct(3, 2) + 1, 0.6)
    add(buf, thump(), ct(3, 2) + 0.15, 0.75)
    # 镜5：三鑫——算盘声、印章、钱币
    for k in range(14):
        add(buf, tick(0.05), ct(4, 1) + 0.3 + k * 0.23 + rng.uniform(-0.04, 0.04), 0.4, rng.uniform(-0.5, 0.5))
    add(buf, thump(), ct(4, 1) - 0.4 + 2.6 + 0.4, 0.5); add(buf, thump(), ct(4, 1) - 0.4 + 3.2 + 0.4, 0.5)
    add(buf, thump(), ct(4, 4) + 0.65, 0.85)
    for k in range(10):
        add(buf, bell(1800 + rng.uniform(-200, 300), 0.6), ct(4, 5) + k * 0.7, 0.12, rng.uniform(-0.5, 0.5))
    # 镜6：1927——钟表滴答，压低
    clock_ticks(S[5]['start'] + 0.5, S[5]['end'] - 0.5, buf)
    # 镜7：银行大厅人声
    place(buf, murmur(S[6]['end'] - S[6]['start'], 14, 260, 2600), S[6]['start'], S[6]['end'], 0.5)
    # 镜8：三条路——风声
    n = int((S[7]['end'] - S[7]['start']) * SR)
    wind = lp(bp(noise(n), 200, 1200), 800) * (0.6 + 0.4 * np.sin(2 * math.pi * 0.15 * np.arange(n) / SR))
    place(buf, wind * 0.08, S[7]['start'], S[7]['end'], 0.8, 2.0, 2.0)
    # 镜9：报纸、钟声、园林水声、孤岛风雨
    add(buf, rustle(), ct(8, 2) - 0.4, 0.8)
    add(buf, bell(196, 5.0), ct(8, 5) + 0.3, 0.35)
    n = int((ct(8, 7) - ct(8, 6) + 1) * SR)
    water = bp(noise(n), 400, 3000) * (0.5 + 0.5 * np.abs(np.sin(2 * math.pi * 0.7 * np.arange(n) / SR))) * 0.04
    place(buf, water, ct(8, 6) - 0.4, ct(8, 7), 0.7, 1.0, 1.0)
    n = int((LEN - ct(8, 7)) * SR)
    rain = hp(bp(noise(n), 2000, 9000), 1500) * 0.05 + lp(bp(noise(n), 150, 700), 500) * 0.05
    place(buf, rain, ct(8, 7) - 0.4, LEN, 0.8, 2.0, 1.5)
    add(buf, thump(), ct(8, 8) + 2.05, 0.7)
    # 段间转场
    for s in S[1:]:
        add(buf, swish(), s['start'] - 0.3, 0.7, rng.uniform(-0.3, 0.3))
    add(buf, swish(), S[8]['chunks'][-1]['start'] - 0.35, 0.6)
    buf = reverb(buf, 1.2, 0.18, seed=9)
    fi = int(0.05 * SR); fo = int(2.0 * SR)
    buf[:fi] *= np.linspace(0, 1, fi)[:, None]
    buf[-fo:] *= np.linspace(1, 0.2, fo)[:, None]
    return buf


def norm_rms(x, db):
    x = x * (10 ** (db / 20) / np.sqrt(np.mean(x ** 2)))
    pk = np.max(np.abs(x))
    return x * 0.89 / pk if pk > 0.89 else x


def write_flac(x, path):
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-",
                          "-c:a", "flac", "-sample_fmt", "s32", "-bits_per_raw_sample", "24", path], stdin=subprocess.PIPE)
    p.stdin.write(x.astype(np.float32).tobytes()); p.stdin.close()
    assert p.wait() == 0


if __name__ == "__main__":
    out = sys.argv[1]
    write_flac(norm_rms(music(), -24.0), f"{out}/stem_music.flac")
    write_flac(norm_rms(fx(), -34.0), f"{out}/stem_fx_ambience.flac")
    print("samples", N, "secs", LEN)
