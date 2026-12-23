"""v5 (subtle): V2 artwork + real puppet animation. Renders build/film2_base.mp4 (59.5 s, 1920x1080, 24 fps).
usage: film2.py [shot numbers...]  (renders only those shots to build/f2_NN.mp4, then concatenates all available)"""
import sys, math, random, subprocess, os
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFilter
from puppet import *
from comp import cover, R

W, H, FPS, D = 1920, 1080, 24, 3.5
NF = int(FPS * D)
ease = lambda u: .5 - .5 * math.cos(math.pi * max(0, min(1, u)))
sm = lambda a, b, x: ease((x - a) / (b - a))
pulse = lambda t, c, w: math.exp(-((t - c) / w) ** 2)
def bg(path, **kw): return np.array(cover(path, **kw)).astype(np.float32)
def bigbg(path, zoom=1.0, blur=0, extra=1.25):
    im = Image.open(path).convert('RGB'); s = max(W * extra / im.width, H / im.height) * zoom
    im = im.resize((int(im.width * s), int(im.height * s)), Image.LANCZOS)
    if blur: im = im.filter(ImageFilter.GaussianBlur(blur))
    return np.array(im).astype(np.float32)
def slice_(big, x, y=None):
    y = (big.shape[0] - H) // 2 if y is None else y; x = int(max(0, min(big.shape[1] - W, x))); return big[y:y + H, x:x + W].copy()

GP = build_gift(); D1 = build_doll1(); D2 = build_doll2(); JPp = build_jp()
FL = rgba('cut/flies.png'); FLf = FL[:, ::-1].copy(); GR = rgba('cut/granny.png'); TE = rgba('loc/raw/teacher.png')


# ---------- organic motion helpers
def nz(t, seed=0.0, f=1.0):
    """smooth pseudo-noise in ~[-1,1] (sum of incommensurate sines)"""
    return (math.sin(t * f * 1.13 + seed * 7.1) * .5 + math.sin(t * f * 2.37 + seed * 3.3 + 1.7) * .3 + math.sin(t * f * 0.61 + seed * 5.9 + .4) * .2)
def outback(u, s=1.15):
    u = max(0, min(1, u)) - 1; return 1 + u * u * ((s + 1) * u + s)
def act(t, a, b, s=1.1): return outback((t - a) / (b - a), s) if t > a else 0.0
def blink1(t, c):
    d = t - c
    if d < -.06 or d > .16: return 0.0
    return ease((d + .06) / .06) if d < 0 else 1 - ease(d / .16)
def blinks(t, times): return max([blink1(t, c) for c in times] + [0.0])
def E(look=(0, 0), lid=0.0): return [dict(look=look, lid=min(1, lid)), dict(look=look, lid=min(1, lid))]
def breathe(t, seed=0.0, a=.006): return 1 + a * math.sin(t * 2 * math.pi * .32 + seed)
def micro_look(t, seed=0.0):
    """tiny saccades: hold, then quick small jumps"""
    k = int(t / .9 + seed); u = (t / .9 + seed) - k; r = random.Random(int(seed * 100) + k)
    r0 = random.Random(int(seed * 100) + k - 1); a = (r0.uniform(-.12, .12), r0.uniform(-.08, .08)); b = (r.uniform(-.12, .12), r.uniform(-.08, .08))
    w = ease(min(1, u / .12)); return (a[0] + (b[0] - a[0]) * w, a[1] + (b[1] - a[1]) * w)
def addv(a, b): return (a[0] + b[0], a[1] + b[1])

def gift(fr, x, y, h, t=0, walk=0.0, arms=None, legs=None, eyes=None, mouth=('orig', 1), rot=0.0, sx=1.0, sy=1.0, shadow=True, sass=1.0, seed=0.0):
    ph = t * walk * 2 * math.pi; s = math.sin(ph)
    if walk:
        pa = {'armR': -64 + 7 * s, 'armL': 64 + 7 * s, 'legL': 13 * s, 'legR': -13 * s}
        b = (1 - math.cos(2 * ph)) * .5 * h * .016; r = 1.6 * s * sass - 1.5
    else:
        pa = {'armR': -64 + 2.5 * nz(t, seed + 1, .9), 'armL': 64 + 2.5 * nz(t, seed + 2, .8), 'legL': 0, 'legR': 0}
        b = 0; r = .6 * nz(t, seed, .5); sy = sy * breathe(t, seed); sx = sx * (2 - breathe(t, seed)) ** .5
    if arms: pa.update(arms)
    if legs: pa.update(legs)
    if eyes is None: eyes = E(micro_look(t, seed + .3), 0)
    c = GP.render(part_ang=pa, eyes=eyes, mouth=mouth)
    place(fr, c, GP.feet, (x, y - b), h / 800, rot + r, sx, sy, shadow=(h * .55, .9) if shadow else None)

def doll(fr, P, x, y, h, t=0, head=0.0, arms=None, eyes=None, mouth=('orig', 1), rot=0.0, sx=1.0, sy=1.0, shadow=True):
    c = P.render(part_ang=arms, head=head, eyes=eyes, mouth=mouth)
    place(fr, c, P.feet, (x, y), h / 1024, rot, sx, sy, shadow=(h * .3, .8) if shadow else None)

_JPS = rgba('cut/ref_jp.png')
_gb = (slice(108, 182), slice(360, 568))
_reg = _JPS[_gb].copy(); _lum = _reg[..., :3].astype(np.float32).mean(-1)
_gm = ((_lum < 75) & (_reg[..., 3] > 0)).astype(np.uint8); _gm[:15] = 0
_gm = cv2.morphologyEx(_gm, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
GLS = _reg.copy(); GLS[..., 3] = (cv2.GaussianBlur(_gm.astype(np.float32), (0, 0), 1.0) * 255).astype(np.uint8)
_ng = _JPS[..., :3].copy(); _mfull = np.zeros(_JPS.shape[:2], np.uint8); _mfull[_gb] = cv2.dilate(_gm, np.ones((7, 7), np.uint8)) * 255
NOGL = cv2.inpaint(_ng, _mfull, 9, cv2.INPAINT_TELEA)
def jp(fr, x, y, h, head=0.0, rot=0.0, sx=1.0, sy=1.0, glasses=0.0, wink=0.0, smile=0.0, shadow=False):
    def extra(core):
        if glasses > 0.01:
            core[_gb][..., :3] = np.where((_mfull[_gb] > 0)[..., None], NOGL[_gb], core[_gb][..., :3])
            for (ex, ey, rx, ry, w) in ((403, 147, 15, 8, 0.0), (472, 142, 17, 9, wink)):
                op = 1 - w
                if op > .15:
                    cv2.ellipse(core, (ex, ey), (rx, max(2, int(ry * op))), -4, 0, 360, (242, 236, 230, 255), -1, cv2.LINE_AA)
                    cv2.circle(core, (ex - 2, ey), int(6.5 * min(1, op + .3)), (92, 52, 26, 255), -1, cv2.LINE_AA)
                    cv2.circle(core, (ex - 2, ey), 3, (12, 6, 4, 255), -1, cv2.LINE_AA)
                    cv2.circle(core, (ex - 4, ey - 2), 1, (255, 255, 255, 255), -1, cv2.LINE_AA)
                    cv2.ellipse(core, (ex, ey + 1), (rx + 2, max(3, int((ry + 1) * op))), -4, 185, 355, (30, 18, 12, 255), 3, cv2.LINE_AA)
                else:
                    cv2.ellipse(core, (ex, ey - 2), (rx + 1, 5), -4, 10, 170, (30, 18, 12, 255), 3, cv2.LINE_AA)
            d = int(24 * glasses); dst = core[108 + d:182 + d, 360:568]; a = GLS[..., 3:4].astype(np.float32) / 255
            dst[..., :3] = (GLS[..., :3] * a + dst[..., :3] * (1 - a)).astype(np.uint8)
        if smile > 0.01:
            pts = np.int32([(392, 211 - 5 * smile), (405, 217), (425, 221), (445, 217), (458, 206 - 6 * smile)])
            cv2.polylines(core, [pts], False, (70, 25, 22, 255), 3, cv2.LINE_AA)
    c = JPp.render(head=head, extra=extra if (glasses > .01 or smile > .01) else None)
    place(fr, c, JPp.feet, (x, y), h / 978, rot, sx, sy, shadow=(h * .35, .8) if shadow else None)

def local_bend(fr, pivot, radius, ang, dy=0.0):
    x0, y0 = int(max(0, pivot[0] - radius)), int(max(0, pivot[1] - radius)); x1, y1 = int(min(W, pivot[0] + radius)), int(min(H, pivot[1] + radius))
    sub = fr[y0:y1, x0:x1]; gy, gx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    w = np.exp(-(((gx - pivot[0]) ** 2 + (gy - pivot[1]) ** 2) / (radius * .55) ** 2)); th = -math.radians(ang) * w
    dx, dyy = gx - pivot[0], gy - pivot[1] + dy * w
    mx = (pivot[0] + np.cos(th) * dx - np.sin(th) * dyy - x0).astype(np.float32); my = (pivot[1] + np.sin(th) * dx + np.cos(th) * dyy - y0).astype(np.float32)
    fr[y0:y1, x0:x1] = cv2.remap(sub, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


def camera(fr, z=1.0, dx=0.0, dy=0.0, shake=0.0, t=0.0, drift=1.0):
    dx += drift * 5 * nz(t, 11, .35); dy += drift * 3.5 * nz(t, 13, .3)
    z *= 1 + drift * .004 * nz(t, 17, .25)
    w, h = W / z, H / z; x = (W - w) / 2 + dx + shake * nz(t, 3, 30); y = (H - h) / 2 + dy + shake * nz(t, 5, 26)
    x = max(0, min(W - w, x)); y = max(0, min(H - h, y))
    M = np.float32([[z, 0, -x * z], [0, z, -y * z]]); return cv2.warpAffine(fr, M, (W, H), flags=cv2.INTER_LINEAR)

def sparkle(fr, x, y, size, a):
    if a <= .02: return
    s = int(size); L = np.zeros((2 * s, 2 * s), np.float32); c = s
    cv2.fillPoly(L, [np.int32([(c, 0), (c + s * .12, c - s * .12), (2 * c, c), (c + s * .12, c + s * .12), (c, 2 * c), (c - s * .12, c + s * .12), (0, c), (c - s * .12, c - s * .12)])], 1.0)
    L = np.maximum(L, cv2.GaussianBlur(L, (0, 0), s * .18) * 1.5).clip(0, 1) * a
    x0, y0 = int(x - c), int(y - c)
    if x0 < 0 or y0 < 0 or x0 + 2 * s > W or y0 + 2 * s > H: return
    sub = fr[y0:y0 + 2 * s, x0:x0 + 2 * s]; sub[...] = sub * (1 - L[..., None]) + np.array([255, 250, 225], np.float32) * L[..., None]

class Confetti:
    COLS = [(255, 80, 170), (90, 200, 255), (255, 210, 60), (180, 120, 255), (120, 230, 150), (255, 255, 255)]
    def __init__(s, n=260, seed=3):
        r = random.Random(seed)
        s.p = [[r.uniform(0, W), r.uniform(-H, H), r.uniform(-40, 40), r.uniform(140, 320), r.uniform(0, 6.3), r.uniform(3, 9), r.choice(s.COLS), r.uniform(9, 20)] for _ in range(n)]
    def draw(s, fr, t):
        for x, y, vx, vy, a, va, col, sz in s.p:
            yy = (y + vy * t) % (H + 200) - 100; xx = x + vx * t + 25 * math.sin(t * 2 + a); ang = a + va * t
            w2 = sz * abs(math.cos(ang)) / 2 + 1; h2 = sz * .35; ca, sa = math.cos(a), math.sin(a)
            pts = np.int32([(xx + ca * px - sa * py, yy + sa * px + ca * py) for px, py in ((-w2, -h2), (w2, -h2), (w2, h2), (-w2, h2))])
            cv2.fillConvexPoly(fr, pts, col, cv2.LINE_AA)

def tint(fr, col, a): fr[...] = fr * (1 - a) + np.array(col, np.float32) * a

# ---------------- backgrounds
B = {}
def getb(k, fn):
    if k not in B: B[k] = fn()
    return B[k]

# ---------------- shots

def lerp(a, b, u): return a + (b - a) * u
def s1(t):
    fr = getb('stage', lambda: bg(R + 'stage_bg.png')).copy()
    op = sm(1.85, 2.3, t); lid = 1 - op + .12 * pulse(t, 2.5, .05)      # slow, sleepy opening + a settle blink
    look = (0, .05) if t < 2.2 else addv((.0, -.1 * sm(2.2, 2.8, t)), micro_look(t, 1))
    pop = act(t, 2.1, 2.5, 1.6) * (1 - sm(2.5, 3.2, t)) * .02
    gift(fr, 960, 930, 600, t, eyes=E(look, lid), sy=1 + pop, sx=1 - pop * .6, seed=1)
    sparkle(fr, 1080, 330, 46, .8 * pulse(t, 2.25, .18))
    return camera(fr, 1.0 + ease(t / 3.5) * .035, t=t)
def s2(t):
    fr = getb('stage', lambda: bg(R + 'stage_bg.png')).copy()
    if t < 1.6:
        up = act(t, .05, .55, .8) * (1 - sm(1.15, 1.6, t))
        pat = 3 * math.sin((t - .55) * 11) * sm(.55, .7, t) * (1 - sm(1.0, 1.15, t))
        gift(fr, 960, 930, 600, t, arms={'armR': -64 + 168 * up + pat}, eyes=E((.35 * up, .45 * up), .2 * up + blinks(t, [1.3])),
             rot=-2 * up, mouth=('orig', 1), seed=2)
        sparkle(fr, 1050, 330, 40, .7 * pulse(t, 1.0, .18))
    else:
        u = t - 1.6; v = 420 * (u - .25 * (1 - math.exp(-u / .25)))      # eases into the walk
        gift(fr, 960 + v, 930, 600, u, walk=.95, eyes=E((.55, 0), .32), sass=1.3, seed=2)
    return camera(fr, 1.035 + ease(t / 3.5) * .02, dx=ease(max(0, t - 1.6) / 1.9) * 60, t=t)
def s3(t):
    big = getb('plaza_big', lambda: bigbg(R + 'plaza.png', zoom=1.25, blur=2, extra=1.4))
    camx = 60 + t * 110; fr = slice_(big, camx, int(big.shape[0] * .45))
    gift(fr, 440 + t * 300, 1010, 460, t, walk=1.45, eyes=E(addv((.45, 0), micro_look(t, 3)), .18 + blinks(t, [1.9])), sass=1.2, seed=3)
    return camera(fr, t=t)
def s4(t):
    fr = getb('yoga', lambda: bg(R + 'yoga_bg.png')).copy()
    local_bend(fr, (900, 700), 520, 1.3 * nz(t, 4, 6) + .6 * math.sin(t * 2.2), dy=2.5 * nz(t, 5, 4))
    x = 1406 + t * 150; step = (t * 2.6) % 1; bob = math.sin(step * math.pi) * 7
    place(fr, TE.copy(), (TE.shape[1] / 2, TE.shape[0] - 2), (x, 810 - bob), 1.1638, rot=-1.2 + .8 * math.sin(t * 2.6 * math.pi), shadow=(160, .6))
    return camera(fr, 1.02 + ease(t / 3.5) * .02, t=t)
def s5(t):
    fr = getb('plaza5', lambda: bg(R + 'plaza.png', blur=3, zoom=1.35, cx=.5, cy=.65)).copy()
    gx = 960 + (t - 1.2) * 1000; place(fr, GR, (GR.shape[1] / 2, GR.shape[0] - 5), (gx, 690 + 1.5 * nz(t, 6, 25)), .55, rot=-1 + .4 * nz(t, 7, 3), shadow=(220, .7))
    lx = -.85 * sm(.35, .55, t) + 1.55 * sm(.95, 1.25, t) - .7 * sm(2.5, 2.75, t)   # quick saccades following the granny
    lid = .4 * sm(.35, .6, t) + blinks(t, [2.2])
    gift(fr, 760, 1110, 820, t, eyes=E((lx, 0), lid), mouth=('flat', .7) if t > .6 else ('orig', 1), rot=-1.5 * sm(1, 1.6, t), seed=5)
    return camera(fr, 1.0 + ease(t / 3.5) * .03, t=t)
def s6(t):
    fr = getb('plaza6', lambda: bg(R + 'plaza.png', blur=7, zoom=1.5, cx=.45, cy=.7)).copy()
    rec = act(t, .3, .6, 1.4) * .7 + .3 * sm(.3, 1.2, t)
    place(fr, FL, (FL.shape[1] / 2, FL.shape[0]), (760 + 3 * nz(t, 8, 18), 760 + 5 * nz(t, 9, 4)), 480 / FL.shape[0], rot=1.5 * nz(t, 10, 2))
    gift(fr, 1430, 1170 - rec * 14, 900, t, eyes=E(addv((-.5, .05), micro_look(t, 6) if t > 1.2 else (0, 0)), -.0 + blinks(t, [2.6])),
         mouth=('open', .35 + .45 * sm(.3, .7, t)), arms={'armR': -64 + 30 * rec, 'armL': 64 - 30 * rec}, sy=1 + rec * .02, shadow=False, seed=6)
    return camera(fr, 1 + ease(t / 3.5) * .04, t=t)
def s7(t):
    fr = getb('plaza7', lambda: bg(R + 'plaza.png', blur=7, zoom=1.6, cx=.5, cy=.7)).copy()
    stop = sm(0, .5, t); tilt = -5 * act(t, .95, 1.35, 1.3) * (1 - sm(2.7, 3.2, t))
    place(fr, FLf, (FLf.shape[1] / 2, FLf.shape[0]), (720 + (1 - stop) * 3 * nz(t, 12, 18), 740 + 2 * nz(t, 13, 2)), 460 / FLf.shape[0], rot=tilt)
    gift(fr, 1450, 1190, 950, t, eyes=E((-.55, .02), .1 + blinks(t, [1.6, 1.95])), mouth=('flat', .8), rot=2.5 * sm(.5, 1.4, t), shadow=False, seed=7)
    return camera(fr, 1.03 - ease(t / 3.5) * .015, t=t)
def s8(t):
    big = getb('fun', lambda: bigbg(R + 'funeral.png', extra=1.15))
    fr = slice_(big, 40 + t * 45)
    ys = np.arange(H, dtype=np.float32); xs = np.arange(W, dtype=np.float32)
    band = np.clip((ys - 380) / 160, 0, 1)[:, None]; off = 3.2 * np.sin(t * 2 * math.pi * .9 + xs[None, :] * .011) * band
    my = (ys[:, None] + off).astype(np.float32); mx = np.repeat(xs[None, :], H, 0)
    fr = cv2.remap(fr, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    return camera(fr, t=t)
def s9(t):
    fr = getb('selfie', lambda: bg(R + 'selfie.png')).copy()
    sel = act(t, .3, .85, .9) * (1 - sm(2.3, 2.9, t))
    local_bend(fr, (1150, 520), 430, -5 * sel + .8 * nz(t, 14, 1.2), dy=-6 * sel)
    gift(fr, 1250 + t * 210, 1110, 380, t, walk=1.5, eyes=E((-.8, .15), .38), mouth=('flat', .8), seed=9)
    f = pulse(t, 1.4, .05) * .7 + pulse(t, 1.47, .08) * .25
    if f > .02: tint(fr, (255, 252, 245), f)
    return camera(fr, 1.02 + ease(t / 3.5) * .025, t=t)
def s10(t):
    fr = getb('cottage', lambda: bg(R + 'cottage.png', zoom=1.1, cy=.9)).copy()
    T = 2.2; u = t if t < T else T + .25 * (1 - math.exp(-(t - T) / .25)) * 0   # stop
    walk = t < T; up = sm(2.35, 2.75, t)
    gift(fr, 330 + min(t, T) * 190, 1060 - min(t, T) * 18, 340 - min(t, T) * 14, t, walk=1.5 if walk else 0,
         eyes=E((.35 * (1 - up), .85 * up), .1 + blinks(t, [2.95])), rot=-2.5 * up, seed=10)
    return camera(fr, 1 + ease(t / 3.5) * .05, dy=-ease(t / 3.5) * 30, t=t)
def s11(t):
    fr = getb('steps', lambda: bg(R + 'steps.png', zoom=1.15, cy=.4)).copy()
    hops = [.4, 1.4, 2.4]; k = sum(1 for c in hops if t >= c - .25); k = max(0, k - 1)
    c = hops[k]; u = t - (c - .25)            # each hop: .12s crouch, .25s air, landing at c, settle
    crouch = pulse(u, .08, .06) * .05 if u < .2 else 0
    air = max(0, min(1, (u - .1) / .25)) if u > .1 else 0
    if t < hops[0] - .25: air = 0; k = 0
    hop = math.sin(air * math.pi) * 42 if 0 < air < 1 else 0; land = pulse(t, c, .06) * .045 if u > 0 else 0
    lvl = k + (ease(air) if air > 0 else 0)
    y = 1110 - lvl * 95 - hop; h = 620 - lvl * 70
    sw = math.sin(air * math.pi) if 0 < air < 1 else 0
    gift(fr, 960, y, h, t, arms={'armR': -64 + 32 * sw, 'armL': 64 - 32 * sw}, legs={'legL': 12 * sw, 'legR': -12 * sw},
         eyes=E((0, .75), .15 + blinks(t, [1.85])), mouth=('flat', .8), sy=1 - crouch - land, sx=1 + (crouch + land) * .7, seed=11)
    return camera(fr, 1 + ease(t / 3.5) * .03, dy=-ease(t / 3.5) * 45, t=t)
def s12(t, ring=False):
    fr = getb('door', lambda: bg(R + 'cottage.png', zoom=2.2, cx=.66, cy=.62)).copy()
    if not ring:
        doll(fr, D1, 520, 1050, 900, head=1.2 * nz(t, 15, .6), eyes=E(addv((0, -.2), micro_look(t, 15)), .35 + blinks(t, [1.6])), sy=breathe(t, 0), rot=.4 * nz(t, 16, .4))
        doll(fr, D2, 1400, 1050, 900, head=-1.2 * nz(t, 17, .6), eyes=E(addv((0, -.2), micro_look(t, 18)), .35 + blinks(t, [2.05])), sy=breathe(t, 1.3), rot=.4 * nz(t, 19, .4))
        gift(fr, 960, 1075, 300, t, eyes=E((0, .8), blinks(t, [2.8])), mouth=('flat', .8), seed=12)
        return camera(fr, 1.06 - ease(t / 3.5) * .03, dy=60 - ease(t / 3.5) * 60, t=t)
    for P, x, sd, d0 in ((D1, 520, 1, 0), (D2, 1400, -1, .12)):        # staggered: second doll follows slightly later
        tt = t - d0; roll = sm(.2, .75, tt) * (1 - sm(1.25, 1.75, tt))
        ang = roll * math.pi
        doll(fr, P, x, 1050, 900, head=sd * 4.5 * act(tt, .2, .8, 1.2) * (1 - sm(1.3, 1.8, tt)),
             eyes=E((-.35 * sd * math.sin(ang), lerp(-.2, 1.05, math.sin(ang / 2) ** 2)), lerp(.35, .5, roll)),
             mouth=('flat', .8) if roll > .3 else ('orig', 1), sy=breathe(t, d0 * 9), rot=.4 * nz(t, 20 + sd, .4))
    gul = pulse(t, 1.65, .09); air = max(0, min(1, (t - 2.35) / .4)); jump = math.sin(air * math.pi) if 0 < air < 1 else 0
    reach = act(t, 2.2, 2.55, 1.2) * (1 - sm(3.0, 3.45, t)); fid = 1.2 * nz(t, 21, 9) * (t < 2.2)
    gift(fr, 960 + fid, 1075 - 55 * jump, 300, t, arms={'armR': -64 + 165 * reach}, eyes=E((.3 * reach, .6), blinks(t, [1.75])),
         mouth=('open', .35 + .5 * gul), sy=1 - gul * .05 + jump * .02, sx=1 + gul * .035, seed=13)
    return camera(fr, 1.02, shake=1.5 if 2.6 < t < 2.85 else 0, t=t)
def s14(t):
    base = getb('doorway', lambda: bg(R + 'doorway.png', zoom=1.3, cx=.62, cy=.6))
    fr = base.copy(); jp(fr, 960, 1180, 1150, head=.9 * nz(t, 22, .6), rot=.3 * nz(t, 23, .4), sy=breathe(t, .5, .005))
    M = getb('spot14', lambda: cv2.GaussianBlur(cv2.ellipse(np.zeros((H, W), np.float32), (960, 560), (330, 260), 0, 0, 360, 1.0, -1), (0, 0), 150))
    on = sm(.25, .55, t) * (1 - .55 * pulse(t, .7, .04) - .35 * pulse(t, .88, .03))   # warm-up with two soft dips
    lit = fr * (.18 + .82 * M[..., None]); fr = fr * .15 * (1 - on) + lit * on
    sparkle(fr, 948, 640, 52, .85 * pulse(t, 2.0, .25))
    return camera(fr, 1 + ease(t / 3.5) * .06, dy=-ease(t / 3.5) * 20, t=t)
def s15(t):
    base = getb('door15', lambda: bg(R + 'doorway.png', blur=10, zoom=1.5, cx=.62))
    fr = base.copy()
    jp(fr, 1000, 2400, 2550, head=-2.5 + 4 * ease(t / 2.4) + .5 * nz(t, 24, .7), rot=-1.2 * ease(t / 2.8), sy=breathe(t, 1, .004))
    M = getb('spot15', lambda: cv2.GaussianBlur(cv2.ellipse(np.zeros((H, W), np.float32), (1000, 420), (560, 470), 0, 0, 360, 1.0, -1), (0, 0), 200))
    fr = fr * (.25 + .75 * M[..., None])
    sparkle(fr, 760 + (t - 1.2) * 420, 225, 60, .85 * math.sin((t - 1.2) * 3.5) if 1.2 < t < 2.1 else 0); sparkle(fr, 1150, 220, 40, .8 * pulse(t, 2.6, .14))
    return camera(fr, 1 + ease(t / 3.5) * .05, t=t)
CF = Confetti(220); CF2 = Confetti(140, 5)
def groove(t, bpm=118, ph=0.0):
    b = t * bpm / 60 * 2 * math.pi + ph; return math.sin(b), (1 - math.cos(b)) * .5     # sway, bounce(0..1)
def s16(t):
    fr = getb('party', lambda: bg(R + 'party.png', zoom=1.05)).copy()
    s1_, b1 = groove(t, ph=0); s2_, b2 = groove(t, ph=.7); s3_, b3 = groove(t, ph=.35); s4_, b4 = groove(t, ph=1.1)
    hs1, _ = groove(t - .08, ph=0); hs2, _ = groove(t - .08, ph=.7); hs3, _ = groove(t - .08, ph=.35)    # heads lag the body
    up = 150 + 10 * s1_
    doll(fr, D1, 330, 1060 - 9 * b1, 820, head=3 * hs1, arms={'armL': -up, 'armR': up}, rot=1.6 * s1_, eyes=E((0, 0), .3 + blinks(t, [1.3])), mouth=('open', .35))
    doll(fr, D2, 1600, 1060 - 9 * b2, 820, head=-3 * hs2, rot=-1.6 * s2_, eyes=E((0, 0), .3 + blinks(t, [2.4])))
    jp(fr, 960, 1100 - 7 * b3, 1000, head=2.5 * hs3, rot=1.1 * s3_, sy=1 + .006 * b3, shadow=True)
    gift(fr, 990 + 6 * s4_, 980 - 16 * b4, 420, t, arms={'armR': 52 + 12 * s4_, 'armL': -52 + 12 * s4_},
         legs={'legL': 7 * s4_, 'legR': -7 * s4_}, eyes=E((0, 0), .42 + blinks(t, [1.9])), rot=2.2 * s4_, sy=1 - .02 * (1 - b4), seed=16)
    CF.draw(fr, t * .8)
    hue = t * .9; col = (230 + 25 * math.sin(hue), 130 + 60 * math.sin(hue + 2.1), 200 + 50 * math.sin(hue + 4.2))
    tint(fr, col, .05)
    return camera(fr, 1.03 + .006 * math.sin(t * 1.1), dx=18 * math.sin(t * .6), t=t)
def s17(t):
    base = getb('bokeh', lambda: bigbg(R + 'bokeh.png', blur=3, extra=1.05)); fr = slice_(base, t * 12)
    sw = math.sin(t * 1.35); swl = math.sin((t - .12) * 1.35)
    jp(fr, 820 + 6 * sw, 2350, 2300, head=-4 + 1.6 * swl, rot=.9 * sw, sy=breathe(t, 0, .004))
    gift(fr, 1300 + 6 * sw, 1150 - 3 * abs(swl), 760, t, eyes=E((-.45, .08), .45 * sm(1.4, 1.8, t) + blinks(t, [.9])), rot=5 + 1.8 * swl, shadow=False,
         arms={'armL': -40 + 4 * sw, 'armR': 80}, seed=17)
    CF2.draw(fr, t * .35)
    return camera(fr, 1 + ease(t / 3.5) * .03, t=t)

SHOTS = [s1, s2, s3, s4, s5, s6, s7, s8, s9, s10, s11, lambda t: s12(t), lambda t: s12(t, True), s14, s15, s16, s17]

def render(i):
    out = f'build/f3_{i:02d}.mp4'
    p = subprocess.Popen(f'ffmpeg -v error -y -f rawvideo -pix_fmt rgb24 -s {W}x{H} -r {FPS} -i - -c:v libx264 -preset fast -crf 17 -pix_fmt yuv420p {out}', shell=True, stdin=subprocess.PIPE)
    for n in range(NF): p.stdin.write(np.clip(SHOTS[i - 1](n / FPS), 0, 255).astype(np.uint8).tobytes())
    p.stdin.close(); p.wait(); print('ok', out, flush=True)

if __name__ == '__main__':
    if sys.argv[1:2] == ['still']:
        for tt in sys.argv[2:]:
            T = float(tt); i = min(16, int(T // D)); f = SHOTS[i](T - i * D)
            Image.fromarray(np.clip(f, 0, 255).astype(np.uint8)).save(f'build/still_{tt}.png')
        sys.exit()
    for i in [int(a) for a in sys.argv[1:]] or range(1, 18): render(i)
    with open('build/f3_list.txt', 'w') as f:
        for i in range(1, 18): f.write(f"file '{os.path.abspath(f'build/f3_{i:02d}.mp4')}'\n")
    subprocess.run('ffmpeg -v error -y -f concat -safe 0 -i build/f3_list.txt -c copy build/film3_base.mp4', shell=True, check=True); print('base ok')
