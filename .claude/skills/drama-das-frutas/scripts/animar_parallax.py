#!/usr/bin/env python3
"""Anima uma imagem estática com parallax 2.5D (gratuito, roda em CPU).

Estima a profundidade da imagem (Depth Anything V2 Small, ONNX), separa o
personagem do fundo e move uma câmera virtual: o primeiro plano se desloca
mais que o fundo, dando sensação de 3D. Inclui efeitos cinematográficos
opcionais (respiração, tremor, grão, vinheta, oscilação de luz).

Uso:
  python3 animar_parallax.py entrada.png saida.mp4 [--mov push_in] [--dur 5]
        [--intensidade 1.0] [--tremor] [--flicker] [--sem-grao]

Movimentos: push_in, pull_out, pan_esq, pan_dir, sobe, desce, orbita, drama
(drama = push_in rápido + leve tremor; bom para revelações).
"""
import argparse
import os
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

W, H, FPS = 1080, 1920, 30
MODELO = ("onnx-community/depth-anything-v2-small", "onnx/model.onnx")


def carregar_modelo():
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
    from huggingface_hub import hf_hub_download
    import onnxruntime as ort
    return ort.InferenceSession(hf_hub_download(*MODELO), providers=["CPUExecutionProvider"])


def profundidade(sess, img):
    """Retorna mapa 0..1 (1 = mais perto da câmera), suavizado nas bordas."""
    lado = 518
    h, w = img.shape[:2]
    esc = lado / max(h, w)
    nh, nw = int(round(h * esc / 14)) * 14, int(round(w * esc / 14)) * 14
    x = cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2RGB), (nw, nh)).astype(np.float32) / 255
    x = (x - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]
    x = x.transpose(2, 0, 1)[None].astype(np.float32)
    d = sess.run(None, {"pixel_values": x})[0][0]
    d = cv2.resize(d, (w, h), interpolation=cv2.INTER_CUBIC)
    d = (d - d.min()) / (d.max() - d.min() + 1e-6)
    # expande levemente o primeiro plano e suaviza para evitar rasgos na borda
    d = cv2.dilate(d, np.ones((9, 9), np.uint8))
    d = cv2.GaussianBlur(d, (0, 0), 6)
    return d.astype(np.float32)


def suave(t):
    return t * t * (3 - 2 * t)  # ease in-out


def trajetoria(mov, t, k):
    """(dx, dy, zoom) da câmera no instante t (0..1). dx/dy em fração da largura."""
    e = suave(t)
    tabela = {
        "push_in": (0, 0, 1 + 0.10 * k * e),
        "pull_out": (0, 0, 1 + 0.10 * k * (1 - e)),
        "pan_esq": (0.035 * k * (e - 0.5), 0, 1.03),
        "pan_dir": (-0.035 * k * (e - 0.5), 0, 1.03),
        "sobe": (0, 0.03 * k * (e - 0.5), 1.03),
        "desce": (0, -0.03 * k * (e - 0.5), 1.03),
        "orbita": (0.03 * k * np.sin(2 * np.pi * t * 0.5), 0.012 * k * np.cos(2 * np.pi * t * 0.5), 1.04 + 0.03 * k * e),
        "drama": (0, 0, 1 + 0.16 * k * suave(min(1, t * 1.6))),
    }
    if mov not in tabela:
        sys.exit(f"Movimento desconhecido: {mov}. Use: {', '.join(tabela)}")
    return tabela[mov]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("entrada")
    ap.add_argument("saida")
    ap.add_argument("--mov", default="push_in")
    ap.add_argument("--dur", type=float, default=5.0)
    ap.add_argument("--intensidade", type=float, default=1.0)
    ap.add_argument("--tremor", action="store_true")
    ap.add_argument("--flicker", action="store_true")
    ap.add_argument("--sem-grao", action="store_true")
    a = ap.parse_args()

    img = cv2.imread(a.entrada)
    if img is None:
        sys.exit(f"Não consegui abrir {a.entrada}")
    # enquadra em 9:16 com margem extra (overscan) para a câmera não mostrar borda
    over = 1.12
    ow, oh = int(W * over), int(H * over)
    s = max(ow / img.shape[1], oh / img.shape[0])
    img = cv2.resize(img, (int(img.shape[1] * s), int(img.shape[0] * s)), interpolation=cv2.INTER_LANCZOS4)
    y0, x0 = (img.shape[0] - oh) // 2, (img.shape[1] - ow) // 2
    img = img[y0:y0 + oh, x0:x0 + ow]

    d = profundidade(carregar_modelo(), img)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    cx, cy = ow / 2, oh / 2
    # quanto cada plano reage: fundo (d=0) reage 35%, frente (d=1) 100%
    peso = 0.35 + 0.65 * d

    n = int(a.dur * FPS)
    rng = np.random.default_rng(7)
    vinheta = None
    if not a.sem_grao:
        r = np.sqrt(((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2)
        vinheta = np.clip(1.0 - 0.28 * np.clip(r - 0.55, 0, None) ** 1.5, 0, 1)[..., None].astype(np.float32)

    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}",
         "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "18",
         "-pix_fmt", "yuv420p", a.saida], stdin=subprocess.PIPE)

    for i in range(n):
        t = i / max(n - 1, 1)
        dx, dy, z = trajetoria(a.mov, t, a.intensidade)
        z += 0.006 * np.sin(2 * np.pi * t * a.dur / 4.0)  # respiração sutil
        if a.tremor or a.mov == "drama":
            dx += 0.0025 * rng.standard_normal()
            dy += 0.0025 * rng.standard_normal()
        # coordenadas de destino -> origem, com deslocamento ponderado pela profundidade
        u = (xx - W / 2) / W
        v = (yy - H / 2) / H
        # amostra o peso na posição aproximada de origem
        px = np.clip(cx + u * ow / over, 0, ow - 1).astype(np.int32)
        py = np.clip(cy + v * oh / over, 0, oh - 1).astype(np.int32)
        p = peso[py, px]
        zz = 1 + (z - 1) * p
        mx = cx + (u * ow / over) / zz - dx * ow * p
        my = cy + (v * oh / over) / zz - dy * oh * p
        quadro = cv2.remap(img, mx.astype(np.float32), my.astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        if a.flicker:
            quadro = cv2.convertScaleAbs(quadro, alpha=1 + 0.04 * np.sin(i * 0.9) * rng.random(), beta=0)
        if vinheta is not None:
            f = quadro.astype(np.float32) * vinheta
            f += rng.normal(0, 3.0, f.shape[:2])[..., None]
            quadro = np.clip(f, 0, 255).astype(np.uint8)
        proc.stdin.write(quadro.tobytes())
    proc.stdin.close()
    proc.wait()
    print(f"Pronto: {a.saida} ({a.dur}s, {a.mov})")


if __name__ == "__main__":
    main()
