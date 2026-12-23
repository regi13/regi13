"""v4: V2 artwork + real puppet animation. Renders build/film2_base.mp4 (59.5 s, 1920x1080, 24 fps).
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

def lidblink(t, times, w=.07): return max([pulse(t, c, w) for c in times] + [0])
def E(look=(0, 0), lid=0.0): return [dict(look=look, lid=lid), dict(look=look, lid=lid)]

def gift(fr, x, y, h, t=0, walk=0.0, arms=None, legs=None, eyes=None, mouth=('orig', 1), rot=0.0, sx=1.0, sy=1.0, shadow=True, sass=1.0):
    ph = t * walk * 2 * math.pi; s = math.sin(ph)
    pa = {'armR': -62 + (14 * s if walk else 3 * math.sin(t * 2)), 'armL': 62 + (14 * s if walk else -3 * math.sin(t * 2.2)),
          'legL': 24 * s if walk else 0, 'legR': -24 * s if walk else 0}
    if arms: pa.update(arms)
    if legs: pa.update(legs)
    b = abs(math.cos(ph)) * h * .035 if walk else 0
    c = GP.render(part_ang=pa, eyes=eyes, mouth=mouth)
    place(fr, c, GP.feet, (x, y - b), h / 800, rot + (5 * s * sass if walk else 0), sx, sy, shadow=(h * .55, .9) if shadow else None)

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

def camera(fr, z=1.0, dx=0.0, dy=0.0, shake=0.0, t=0.0):
    if z == 1 and not dx and not dy and not shake: return fr
    w, h = W / z, H / z; x = (W - w) / 2 + dx + shake * math.sin(t * 53); y = (H - h) / 2 + dy + shake * math.cos(t * 41)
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
def s1(t):
    fr = getb('stage', lambda: bg(R + 'stage_bg.png')).copy()
    lid = 1 - sm(1.9, 2.15, t); br = 1 + .012 * math.sin(t * 2.2); pop = pulse(t, 2.25, .1)
    gift(fr, 960, 930, 600, t, eyes=E((0, .1 * (t > 2)), lid), sy=br + pop * .06, sx=1 - pop * .04)
    sparkle(fr, 1080, 330, 55, pulse(t, 2.15, .15))
    return camera(fr, 1.0 + t * .015)
def s2(t):
    fr = getb('stage', lambda: bg(R + 'stage_bg.png')).copy()
    if t < 1.45:
        u = sm(0, .45, t) * (1 - sm(1.1, 1.45, t))
        gift(fr, 960, 930, 600, t, arms={'armR': -62 + 175 * u + 8 * math.sin(t * 14) * u}, eyes=E((.5 * u, .7 * u), .25 * u), rot=-3 * u)
        sparkle(fr, 1050, 330, 45, pulse(t, 1.0, .15))
    else:
        u = t - 1.45
        gift(fr, 960 + u * 380, 930, 600, u, walk=.75, eyes=E((.8, 0), .35), sass=1.8)
    return camera(fr, 1.0 + t * .01)
def s3(t):
    big = getb('plaza_big', lambda: bigbg(R + 'plaza.png', zoom=1.25, blur=2, extra=1.4))
    camx = 60 + t * 120; fr = slice_(big, camx, int(big.shape[0] * .45))
    gift(fr, 420 + t * 330, 1010, 460, t, walk=1.6, eyes=E((.6, 0), .15), sass=1.3)
    return fr
def s4(t):
    fr = getb('yoga', lambda: bg(R + 'yoga_bg.png')).copy()
    local_bend(fr, (900, 700), 520, 3.5 * math.sin(t * 9) * (.6 + .4 * math.sin(t * 2.1)), dy=6 * math.sin(t * 7))
    u = t; x = 1406 + u * 170; bob = abs(math.sin(u * 7)) * 18
    c = TE.copy(); place(fr, c, (c.shape[1] / 2, c.shape[0] - 2), (x, 810 - bob), 1.1638, rot=-3 * math.sin(u * 7), shadow=(160, .6))
    return camera(fr, 1.02 + t * .01)
def s5(t):
    fr = getb('plaza5', lambda: bg(R + 'plaza.png', blur=3, zoom=1.35, cx=.5, cy=.65)).copy()
    gx = 960 + (t - 1.2) * 1100; place(fr, GR, (GR.shape[1] / 2, GR.shape[0] - 5), (gx, 690 + 4 * math.sin(t * 30)), .55, rot=-2, shadow=(220, .7))
    look = -.95 * sm(.4, .8, t) + .9 * sm(1.0, 1.6, t) * 0
    gift(fr, 760, 1110, 820, t, eyes=E((lerp_look(t), 0), .45 * sm(.4, .8, t)), mouth=('flat', 1) if t > .6 else ('orig', 1))
    return fr
def lerp_look(t): return -.95 * sm(.4, .8, t) + 1.6 * sm(.9, 1.5, t) * (1 - sm(2.4, 3.0, t))
def s6(t):
    fr = getb('plaza6', lambda: bg(R + 'plaza.png', blur=7, zoom=1.5, cx=.45, cy=.7)).copy()
    rec = pulse(t, .45, .12)
    place(fr, FL, (FL.shape[1] / 2, FL.shape[0]), (760 + 7 * math.sin(t * 61), 760 + 10 * math.sin(t * 9)), 480 / FL.shape[0], rot=5 * math.sin(t * 5), sx=1 + .02 * math.sin(t * 40))
    gift(fr, 1430 + (3 * math.sin(t * 70) if t > .6 else 0), 1170 - rec * 40, 900, t, eyes=E((-.55, .05), 0), mouth=('open', .7 + .3 * sm(.2, .6, t)),
         arms={'armR': -20 + 30 * rec, 'armL': 20 - 30 * rec}, sy=1 + rec * .06, shadow=False)
    return camera(fr, 1 + t * .02)
def s7(t):
    fr = getb('plaza7', lambda: bg(R + 'plaza.png', blur=7, zoom=1.6, cx=.5, cy=.7)).copy()
    stop = sm(0, .6, t); tilt = -8 * sm(1, 1.4, t) * (1 - sm(2.6, 3.2, t))
    place(fr, FLf, (FLf.shape[1] / 2, FLf.shape[0]), (720 + (1 - stop) * 6 * math.sin(t * 61), 740 + 3 * math.sin(t * 3)), 460 / FLf.shape[0], rot=tilt)
    gift(fr, 1450, 1190, 950, t, eyes=E((-.6, 0), lidblink(t, [1.6, 1.85])), mouth=('flat', 1), rot=4 * sm(.5, 1.2, t), shadow=False)
    return camera(fr, 1.03 - t * .008)
def s8(t):
    big = getb('fun', lambda: bigbg(R + 'funeral.png', extra=1.15))
    fr = slice_(big, 40 + t * 55)
    ys = np.arange(H, dtype=np.float32); xs = np.arange(W, dtype=np.float32)
    band = np.clip((ys - 380) / 120, 0, 1)[:, None]; off = 7 * np.sin(t * 2 * math.pi * 1.1 + xs[None, :] * .012) * band
    my = (ys[:, None] + off).astype(np.float32); mx = np.repeat(xs[None, :], H, 0)
    fr = cv2.remap(fr, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    return fr
def s9(t):
    fr = getb('selfie', lambda: bg(R + 'selfie.png')).copy()
    sel = sm(.3, .8, t) * (1 - sm(2.4, 2.9, t))
    local_bend(fr, (1150, 520), 430, -7 * sel + 2 * math.sin(t * 3), dy=-10 * sel)
    gift(fr, 1250 + t * 240, 1110, 380, t, walk=1.8, eyes=E((-.9, .2), .4), mouth=('flat', 1))
    f = pulse(t, 1.4, .06)
    if f > .02: tint(fr, (255, 255, 255), f * .85)
    return camera(fr, 1.02 + t * .015)
def s10(t):
    fr = getb('cottage', lambda: bg(R + 'cottage.png', zoom=1.1, cy=.9)).copy()
    u = min(t, 2.2); walk = t < 2.2
    gift(fr, 330 + u * 200, 1060 - u * 20, 340 - u * 15, t, walk=1.7 if walk else 0, eyes=E((.5 if walk else 0, .9 * sm(2.3, 2.8, t)), .1), rot=-4 * sm(2.3, 2.8, t))
    return camera(fr, 1 + t * .02, dy=-t * 10)
def s11(t):
    fr = getb('steps', lambda: bg(R + 'steps.png', zoom=1.15, cy=.4)).copy()
    k = min(2, int(max(0, t - .1) // 1.0)); u = (t - .1) - k
    if t < .1: k, u = 0, 1
    base_y, base_h = 1110 - k * 95, 620 - k * 70
    f = min(1, u / .3); hop = math.sin(f * math.pi) * 90 if u < .3 else 0; land = pulse(u, .3, .08) * .12
    y = base_y - 95 * f - hop; h = base_h - 70 * f
    tuck = 30 * math.sin(f * math.pi) if u < .3 else 0
    gift(fr, 960, y, h, t, arms={'armR': -62 + 90 * math.sin(f * math.pi) * (u < .3), 'armL': 62 - 90 * math.sin(f * math.pi) * (u < .3)},
         legs={'legL': tuck, 'legR': -tuck}, eyes=E((0, .8), .15), mouth=('flat', 1), sy=1 - land, sx=1 + land)
    return camera(fr, 1 + t * .015, dy=-t * 18)
def s12(t, ring=False):
    fr = getb('door', lambda: bg(R + 'cottage.png', zoom=2.2, cx=.66, cy=.62)).copy()
    if not ring:
        bre = .01 * math.sin(t * 2.2)
        doll(fr, D1, 520, 1050, 900, head=2 * math.sin(t * 1.3), eyes=E((0, -.2), .35 + .65 * lidblink(t, [1.6])), sy=1 + bre)
        doll(fr, D2, 1400, 1050, 900, head=-2 * math.sin(t * 1.3 + .5), eyes=E((0, -.2), .35 + .65 * lidblink(t, [1.9])), sy=1 - bre)
        gift(fr, 960, 1075, 300, t, eyes=E((0, .8), 0), mouth=('flat', 1))
        return camera(fr, 1.06 - t * .015, dy=60 - t * 40)
    roll = sm(.25, .6, t) * (1 - sm(1.2, 1.5, t))
    for P, x, sd in ((D1, 520, 1), (D2, 1400, -1)):
        doll(fr, P, x, 1050, 900, head=sd * 9 * roll, eyes=E((-.3 * sd * math.sin(roll * math.pi), lerp(-.2, 1.1, roll)), lerp(.35, .5, roll)),
             mouth=('flat', 1) if roll > .3 else ('orig', 1))
    gul = pulse(t, 1.6, .1); jump = math.sin(max(0, min(1, (t - 2.3) / .45)) * math.pi); reach = sm(2.2, 2.55, t) * (1 - sm(3.0, 3.4, t))
    gift(fr, 960 + 3 * math.sin(t * 60) * (t < 2.2), 1075 - 120 * jump, 300, t, arms={'armR': -62 + 170 * reach}, eyes=E((.4 * reach, .6), 0),
         mouth=('open', .6 + gul), sy=1 - gul * .12, sx=1 + gul * .08)
    return camera(fr, 1.02, shake=4 if 2.55 < t < 2.9 else 0, t=t)
def lerp(a, b, u): return a + (b - a) * u
def s14(t):
    base = getb('doorway', lambda: bg(R + 'doorway.png', zoom=1.3, cx=.62, cy=.6))
    fr = base.copy(); jp(fr, 960, 1180 + 4 * math.sin(t * 2), 1150, head=1.5 * math.sin(t * 1.1), sy=1 + .006 * math.sin(t * 2))
    M = getb('spot14', lambda: cv2.GaussianBlur(cv2.ellipse(np.zeros((H, W), np.float32), (960, 560), (330, 260), 0, 0, 360, 1.0, -1), (0, 0), 150))
    on = 0 if t < .3 else (.3 + .7 * (math.sin(t * 90) > 0) if t < .9 else 1)
    lit = fr * (.18 + .82 * M[..., None]); fr = fr * .15 * (1 - on) + lit * on
    sparkle(fr, 948, 640, 60, math.sin((t - 1.6) * 4) if 1.6 < t < 2.4 else 0)
    return camera(fr, 1 + t * .025, dy=-t * 8)
def s15(t):
    base = getb('door15', lambda: bg(R + 'doorway.png', blur=10, zoom=1.5, cx=.62))
    fr = base.copy(); g = sm(.6, 1.4, t)
    jp(fr, 1000, 2400, 2550, head=5 * ease(t / 2) - 3, rot=-1.5 * ease(t / 2.5))
    M = getb('spot15', lambda: cv2.GaussianBlur(cv2.ellipse(np.zeros((H, W), np.float32), (1000, 420), (560, 470), 0, 0, 360, 1.0, -1), (0, 0), 200))
    fr = fr * (.25 + .75 * M[..., None])
    sparkle(fr, 760 + (t - 1.2) * 420, 225, 70, math.sin((t - 1.2) * 3.5) if 1.2 < t < 2.1 else 0); sparkle(fr, 1150, 220, 45, pulse(t, 2.6, .12))
    return camera(fr, 1 + t * .03)
CF = Confetti(240); CF2 = Confetti(160, 5)
def s16(t):
    fr = getb('party', lambda: bg(R + 'party.png', zoom=1.05)).copy(); bt = t * 2 * math.pi * 2.0
    up = 150 + 25 * math.sin(bt)
    doll(fr, D1, 330, 1060 - 22 * abs(math.sin(bt / 2)), 820, head=6 * math.sin(bt / 2), arms={'armL': -up, 'armR': up}, rot=4 * math.sin(bt / 2), eyes=E((0, 0), .3), mouth=('open', .5))
    doll(fr, D2, 1600, 1060 - 22 * abs(math.cos(bt / 2)), 820, head=-7 * math.sin(bt / 2), rot=-5 * math.sin(bt / 2), eyes=E((0, 0), .3))
    jp(fr, 960, 1100 - 16 * abs(math.sin(bt / 2)), 1000, head=6 * math.sin(bt / 2), rot=2.5 * math.sin(bt / 2), sy=1 + .012 * math.sin(bt), shadow=True)
    gift(fr, 990 + 20 * math.sin(bt / 4), 980 - 50 * abs(math.sin(bt / 2)), 420, t, arms={'armR': 60 + 25 * math.sin(bt), 'armL': -60 - 25 * math.sin(bt)},
         legs={'legL': 20 * math.sin(bt), 'legR': -20 * math.sin(bt)}, eyes=E((0, 0), .45), rot=8 * math.sin(bt / 2))
    CF.draw(fr, t)
    cols = [(255, 90, 190), (80, 170, 255), (255, 200, 80)]; c = cols[int(t * 4) % 3]
    tint(fr, c, .06 + .05 * abs(math.sin(bt)))
    return camera(fr, 1.03 + .01 * math.sin(t * 1.5), dx=40 * math.sin(t * .9))
def s17(t):
    base = getb('bokeh', lambda: bigbg(R + 'bokeh.png', blur=3, extra=1.05)); fr = slice_(base, t * 15)
    sw = math.sin(t * 2.4)
    jp(fr, 820 + 10 * sw, 2350 + 8 * abs(math.sin(t * 5)), 2300, head=-5 + 3 * sw, rot=2 * sw)
    gift(fr, 1300 + 10 * sw, 1150 - 18 * abs(math.sin(t * 5)), 760, t, eyes=E((-.5, .1), .5 * sm(1.5, 1.7, t)), rot=6 + 4 * sw, shadow=False,
         arms={'armL': -40 + 10 * sw, 'armR': 80})
    CF2.draw(fr, t * .45)
    return camera(fr, 1 + t * .02)

SHOTS = [s1, s2, s3, s4, s5, s6, s7, s8, s9, s10, s11, lambda t: s12(t), lambda t: s12(t, True), s14, s15, s16, s17]

def render(i):
    out = f'build/f2_{i:02d}.mp4'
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
    with open('build/f2_list.txt', 'w') as f:
        for i in range(1, 18): f.write(f"file '{os.path.abspath(f'build/f2_{i:02d}.mp4')}'\n")
    subprocess.run('ffmpeg -v error -y -f concat -safe 0 -i build/f2_list.txt -c copy build/film2_base.mp4', shell=True, check=True); print('base ok')
