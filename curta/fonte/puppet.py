"""2D cut-out puppet engine on top of the V2 character art.
Puppet = base image (limbs removed) + limb sprites rotating about joints + face edits (blink, look, mouth)
+ head bend at the neck + whole-body transform. Everything rendered with numpy/cv2."""
import math
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFilter

def rgba(path): return np.array(Image.open(path).convert('RGBA'))

def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1); return t * t * (3 - 2 * t)

def ellipse_mask(shape, c, ax, feather=2):
    m = np.zeros(shape[:2], np.uint8); cv2.ellipse(m, (int(c[0]), int(c[1])), (int(ax[0]), int(ax[1])), 0, 0, 360, 255, -1)
    if feather: m = cv2.GaussianBlur(m, (0, 0), feather)
    return m.astype(np.float32) / 255

def blend(img, color_img, m):
    """img RGBA uint8, color_img RGB/RGBA same size, m float mask -> in-place blend of rgb"""
    a = m[..., None]; img[..., :3] = (img[..., :3] * (1 - a) + color_img[..., :3] * a).astype(np.uint8)

class Eye:
    """eye drawn over the original art: look (iris shift), blink/lid, squint, roll-up"""
    def __init__(s, img, c, ax, iris_c, iris_r, skin, white, lash=(25, 10, 20), lash_w=6, flick=True, side=1):
        s.c, s.ax, s.ic, s.ir, s.skin, s.white, s.lash, s.lw, s.flick, s.side = c, ax, iris_c, iris_r, skin, white, lash, lash_w, flick, side
        x0, y0 = int(iris_c[0] - iris_r - 2), int(iris_c[1] - iris_r - 2); n = 2 * iris_r + 4
        s.iris = img[y0:y0 + n, x0:x0 + n].copy(); s.iris_off = (x0 - iris_c[0], y0 - iris_c[1])
        im = np.zeros((n, n), np.uint8); cv2.circle(im, (n // 2, n // 2), iris_r, 255, -1); s.iris_m = cv2.GaussianBlur(im, (0, 0), 1.2).astype(np.float32) / 255
    def draw(s, img, look=(0, 0), lid=0.0, lower=0.0):
        cx, cy = s.c; ax, ay = s.ax; x0 = max(0, int(cx - ax * 2)); y0 = max(0, int(cy - ay * 2)); x1 = int(cx + ax * 2); y1 = int(cy + ay * 2)
        sub = img[y0:y1, x0:x1]; o = (s.c, s.ic); s.c = (cx - x0, cy - y0); s.ic = (s.ic[0] - x0, s.ic[1] - y0)
        try: s._draw(sub, look, lid, lower)
        finally: s.c, s.ic = o
    def _draw(s, img, look, lid, lower):
        h, w = img.shape[:2]; cx, cy = s.c; ax, ay = s.ax
        em = ellipse_mask(img.shape, s.c, s.ax, 1.5)
        if look != (0, 0):
            layer = np.zeros_like(img); layer[..., :3] = s.white
            ix, iy = s.ic[0] + look[0] * ax * .55, s.ic[1] - look[1] * ay * .6
            x0, y0 = int(ix + s.iris_off[0]), int(iy + s.iris_off[1]); n = s.iris.shape[0]
            if 0 <= x0 and 0 <= y0 and x0 + n < w and y0 + n < h:
                sub = layer[y0:y0 + n, x0:x0 + n]; a = s.iris_m[..., None]
                sub[..., :3] = (sub[..., :3] * (1 - a) + s.iris[..., :3] * a).astype(np.uint8)
            shade = np.clip((np.arange(h)[:, None] - (cy - ay)) / (ay * .9), 0, 1)  # top shadow
            layer[..., :3] = (layer[..., :3] * (0.82 + .18 * shade[..., None])).astype(np.uint8)
            blend(img, layer, em)
        if lid > 0.01 or lower > 0.01:   # upper lid comes down to y_edge (skin colour), lash line on the edge
            y_edge = cy - ay * 1.05 + lid * ay * 2.0
            yy = np.arange(h)[:, None].astype(np.float32)
            lm = ellipse_mask(img.shape, s.c, (ax * 1.08, ay * 1.08), 1.5) * (yy < y_edge)
            if lower > .01: lm = np.maximum(lm, ellipse_mask(img.shape, s.c, (ax * 1.08, ay * 1.08), 1.5) * (yy > cy + ay * (1.05 - lower * 1.2)))
            skin = np.zeros_like(img); skin[..., :3] = s.skin; blend(img, skin, lm)
            if lid > 0.01:
                pts = []
                for k in range(41):
                    xx = cx - ax * 1.02 + k * ax * 2.04 / 40; dx = (xx - cx) / (ax * 1.02)
                    yb = math.sqrt(max(0, 1 - dx * dx)) * ay
                    yv = min(y_edge, cy + yb) if lid < .95 else cy + ay * .35 * math.sqrt(max(0, 1 - dx * dx))
                    yv = max(yv, cy - yb)
                    pts.append((xx, yv))
                arr = np.array(pts, np.int32); cv2.polylines(img, [arr], False, (*s.lash, 255), s.lw, cv2.LINE_AA)
                if s.flick and lid > .6:
                    ox, oy = pts[-1] if s.side > 0 else pts[0]
                    for k in range(3):
                        cv2.line(img, (int(ox), int(oy)), (int(ox + s.side * ax * (.25 + .1 * k)), int(oy - ay * (.05 + .22 * k))), (*s.lash, 255), max(2, s.lw - 2), cv2.LINE_AA)

class Mouth:
    def __init__(s, c, size, skin, inside=(90, 10, 35), lip=(200, 30, 80)):
        s.c, s.size, s.skin, s.inside, s.lip = c, size, skin, inside, lip
    def draw(s, img, mode='orig', amt=1.0):
        if mode == 'orig': return
        cx, cy = s.c; w, h = s.size; x0 = max(0, int(cx - w)); y0 = max(0, int(cy - h * 2.5)); sub = img[y0:int(cy + h * 2.5), x0:int(cx + w)]
        o = s.c; s.c = (cx - x0, cy - y0)
        try: s._draw(sub, mode, amt)
        finally: s.c = o
    def _draw(s, img, mode, amt):
        cx, cy = s.c; w, h = s.size
        cov = np.zeros_like(img); cov[..., :3] = s.skin; blend(img, cov, ellipse_mask(img.shape, (cx, cy), (w * .62, h * .9), 3))
        if mode == 'open':
            cv2.ellipse(img, (int(cx), int(cy + h * .1)), (int(w * .22 * (.6 + .4 * amt)), int(h * .55 * amt + 2)), 0, 0, 360, (*s.inside, 255), -1, cv2.LINE_AA)
            cv2.ellipse(img, (int(cx), int(cy + h * .1)), (int(w * .22 * (.6 + .4 * amt)), int(h * .55 * amt + 2)), 0, 0, 360, (*s.lip, 255), max(2, int(h * .12)), cv2.LINE_AA)
        if mode == 'flat':
            cv2.line(img, (int(cx - w * .25), int(cy)), (int(cx + w * .25), int(cy + h * .05)), (*s.lip, 255), max(2, int(h * .15)), cv2.LINE_AA)
        if mode == 'grin':
            cv2.ellipse(img, (int(cx), int(cy - h * .1)), (int(w * .4), int(h * .7)), 0, 10, 170, (*s.inside, 255), -1, cv2.LINE_AA)
            cv2.ellipse(img, (int(cx), int(cy - h * .1)), (int(w * .4), int(h * .7)), 0, 10, 170, (*s.lip, 255), max(2, int(h * .12)), cv2.LINE_AA)

class Part:
    def __init__(s, img, pivot, attach, z='back', flip=False):
        if flip:
            img = img[:, ::-1].copy(); pivot = (img.shape[1] - 1 - pivot[0], pivot[1])
        s.img, s.pivot, s.attach, s.z = img, pivot, attach, z

class Puppet:
    def __init__(s, base, feet, parts=(), neck=None, neck_band=(25, 45), eyes=(), mouth=None, pad=260):
        p = pad; s.pad = p
        s.base = cv2.copyMakeBorder(base, p, p, p, p, cv2.BORDER_CONSTANT, value=(0, 0, 0, 0))
        s.feet = (feet[0] + p, feet[1] + p); s.parts = parts; s.neck = (neck[0] + p, neck[1] + p) if neck else None
        s.nb = neck_band; s.eyes = eyes; s.mouth = mouth
        h, w = s.base.shape[:2]; s.gx, s.gy = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
    def _shift(s, pt): return (pt[0] + s.pad, pt[1] + s.pad)
    def render(s, part_ang=None, head=0.0, head_dy=0.0, eyes=None, mouth=('orig', 1), extra=None):
        """returns RGBA canvas; part_ang: {name: degrees}; eyes: list of dicts for Eye.draw"""
        img = s.base.copy(); p = s.pad
        if eyes or mouth[0] != 'orig' or extra:
            core = img[p:-p, p:-p]
            for e, kw in zip(s.eyes, eyes or []): e.draw(core, **kw)
            if s.mouth: s.mouth.draw(core, *mouth)
            if extra: extra(core)
        if s.neck and (abs(head) > .01 or abs(head_dy) > .01):
            nx, ny = s.neck; wgt = smooth(ny + s.nb[0], ny - s.nb[1], s.gy)
            th = -math.radians(head) * wgt; c, sn = np.cos(th), np.sin(th)
            dx, dy = s.gx - nx, s.gy - ny + head_dy * wgt
            mx = (nx + c * dx - sn * dy).astype(np.float32); my = (ny + sn * dx + c * dy).astype(np.float32)
            img = cv2.remap(img, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
        back = np.zeros_like(img); front = np.zeros_like(img)
        for name, pt in (s.parts.items() if isinstance(s.parts, dict) else []):
            ang = (part_ang or {}).get(name, 0.0)
            ax, ay = s._shift(pt.attach); h, w = img.shape[:2]
            M = cv2.getRotationMatrix2D((float(pt.pivot[0]), float(pt.pivot[1])), ang, 1.0)
            M[0, 2] += ax - pt.pivot[0]; M[1, 2] += ay - pt.pivot[1]
            spr = cv2.warpAffine(pt.img, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
            tgt = back if pt.z == 'back' else front
            a = spr[..., 3:4].astype(np.float32) / 255; tgt[...] = (spr * a + tgt * (1 - a)).astype(np.uint8)
        out = over(back, img); out = over(img_if(front), out) if front.any() else out
        return out

def img_if(x): return x
def over(top, bottom):
    a = top[..., 3:4].astype(np.float32) / 255; b = bottom[..., 3:4].astype(np.float32) / 255
    oa = a + b * (1 - a); rgb = (top[..., :3] * a + bottom[..., :3] * b * (1 - a)) / np.maximum(oa, 1e-6)
    return np.dstack([rgb, oa * 255]).astype(np.uint8)

def place(frame, canvas, anchor, target, scale, rot=0.0, sx=1.0, sy=1.0, shadow=None):
    """composite RGBA canvas into frame (RGB float32 HxWx3) with anchor->target, scale, rotation (deg, ccw), squash"""
    H, W = frame.shape[:2]
    if shadow:
        sw, a = shadow; m = np.zeros((H, W), np.uint8)
        cv2.ellipse(m, (int(target[0]), int(target[1])), (int(sw / 2), int(sw * .1)), 0, 0, 360, 255, -1)
        m = cv2.GaussianBlur(m, (0, 0), sw * .05).astype(np.float32) / 255 * a
        frame *= (1 - m[..., None] * .55)
    M = cv2.getRotationMatrix2D((float(anchor[0]), float(anchor[1])), rot, 1.0)
    S = np.array([[scale * sx, 0], [0, scale * sy]], np.float32)
    A = S @ M[:, :2]; t = S @ M[:, 2] + np.array(target) - S @ np.array(anchor, np.float32)
    A = np.hstack([A, t[:, None]]).astype(np.float32)
    spr = cv2.warpAffine(canvas, A, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
    a = spr[..., 3:4].astype(np.float32) / 255
    frame[...] = spr[..., :3] * a + frame * (1 - a)
    return frame

def sample(img, x, y, r=4):
    return tuple(int(v) for v in img[y - r:y + r, x - r:x + r, :3].reshape(-1, 3).mean(0))

# ---------------- character builders (coordinates measured on the V2 cutouts)
def build_gift(path='cut/ref_presente.png'):
    src = rgba(path); base = src.copy()
    arm = src[462:548, 1036:1170].copy()
    legL = src[676:798, 680:792].copy(); legR = src[676:798, 850:972].copy()
    base[440:665, :602, 3] = 0; base[440:565, 1040:, 3] = 0; base[678:, :, 3] = 0
    face = sample(src, 822, 585); white = sample(src, 705, 470, 3)
    parts = {'legL': Part(legL, (55, 4), (736, 676), 'back'), 'legR': Part(legR, (55, 4), (905, 676), 'back'),
             'armR': Part(arm, (6, 43), (1040, 505), 'back'), 'armL': Part(arm, (6, 43), (600, 505), 'back', flip=True)}
    eyes = [Eye(src, (737, 441), (64, 62), (758, 440), 47, face, white, side=-1), Eye(src, (906, 441), (64, 62), (898, 440), 47, face, white, side=1)]
    mouth = Mouth((823, 523), (110, 34), face, lip=(205, 25, 85))
    return Puppet(base, (820, 792), parts, eyes=eyes, mouth=mouth)

def build_doll(path, neck, eyes, mouth, skin_hint, arm=None):
    src = rgba(path); base = src.copy(); parts = {}
    if arm:   # extract hanging arms by skin colour inside boxes -> rotatable sprites
        hsv = cv2.cvtColor(src[..., :3], cv2.COLOR_RGB2HSV).astype(np.float32)
        for name, (x0, y0, x1, y1), piv, rng in arm:
            box = np.zeros(src.shape[:2], bool); box[y0:y1, x0:x1] = True
            hh = hsv[..., 0] * 2; m = box & (src[..., 3] > 100) & (hh > rng[0]) & (hh < rng[1]) & (hsv[..., 1] > 60)
            m = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8)).astype(bool)
            spr = np.zeros_like(src); spr[m] = src[m]
            parts[name] = Part(spr, piv, piv, 'front')
            hole = cv2.dilate(m.astype(np.uint8), np.ones((5, 5), np.uint8))
            base[hole > 0, 3] = 0
        a = cv2.morphologyEx(base[..., 3], cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
        filled = (a > 0) & (base[..., 3] == 0)
        rgb = cv2.inpaint(base[..., :3], filled.astype(np.uint8) * 255, 5, cv2.INPAINT_TELEA)
        base[..., :3] = np.where(filled[..., None], rgb, base[..., :3]); base[..., 3] = a
    skin = sample(src, *skin_hint)
    E = [Eye(src, c, ax, ic, ir, skin, sample(src, wx, wy, 2), lash=(20, 10, 20), lash_w=3, side=sd) for (c, ax, ic, ir, (wx, wy), sd) in eyes]
    M = Mouth(mouth[0], mouth[1], skin, lip=mouth[2]) if mouth else None
    h = src.shape[0]
    return Puppet(base, (src.shape[1] // 2, h - 4), parts, neck=neck, eyes=E, mouth=M)

def build_doll1():
    return build_doll('cut/doll1.png', (187, 318),
        [((141, 219), (27, 20), (141, 222), 14, (124, 222), -1), ((230, 222), (27, 20), (229, 224), 14, (246, 224), 1)],
        ((185, 285), (40, 14), (110, 30, 60)), (186, 262),
        arm=[('armL', (0, 455, 100, 760), (88, 470), (250, 330)), ('armR', (285, 455, 374, 760), (290, 470), (250, 330))])

def build_doll2():
    return build_doll('cut/doll2.png', (186, 300),
        [((137, 199), (25, 19), (138, 200), 14, (121, 201), -1), ((225, 192), (25, 19), (226, 193), 14, (243, 195), 1)],
        ((183, 262), (36, 13), (60, 30, 90)), (183, 240))

def build_jp(path='cut/ref_jp.png'):
    src = rgba(path)
    return Puppet(src, (500, src.shape[0] - 4), {}, neck=(480, 300), neck_band=(30, 60))
