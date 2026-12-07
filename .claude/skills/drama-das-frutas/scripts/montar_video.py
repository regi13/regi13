#!/usr/bin/env python3
"""Monta o vídeo final do Drama das Frutas a partir de montagem.json.

Uso: python3 montar_video.py producoes/<episodio>/montagem.json

- Normaliza cada clipe (vídeo ou imagem) para 1080x1920, 30 fps.
- Imagens com "zoom": true ganham zoom lento (Ken Burns).
- Concatena, mistura narração + música (música abaixada) e queima as
  legendas no estilo da série (branco, contorno preto, palavra-chave amarela).
"""
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

W, H, FPS = 1080, 1920, 30
AMARELO_ASS = "&H0000D4FF&"  # #FFD400 em BGR
IMG_EXT = {".png", ".jpg", ".jpeg", ".webp"}
# movimentos de câmera alternados quando a cena não define "mov"
MOVS = ["push_in", "pan_esq", "orbita", "pan_dir", "sobe", "push_in", "drama"]


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"ffmpeg falhou:\n{' '.join(map(str, cmd))}\n{r.stderr[-2000:]}")


def duracao(arquivo):
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", str(arquivo)],
        capture_output=True, text=True)
    return float(r.stdout.strip() or 0)


def fonte():
    for nome in ("Anton", "Bebas Neue", "Impact", "Montserrat Black", "DejaVu Sans"):
        r = subprocess.run(["fc-list", nome], capture_output=True, text=True)
        if r.stdout.strip():
            return nome
    return "Sans"


def normalizar(clipe, base, saida):
    arq = base / clipe["arquivo"]
    if not arq.exists():
        sys.exit(f"Clipe não encontrado: {arq}")
    dur = float(clipe.get("duracao") or duracao(arq) or 5)
    enquadra = (f"scale={W}:{H}:force_original_aspect_ratio=increase,"
                f"crop={W}:{H},setsar=1,fps={FPS},format=yuv420p")
    if arq.suffix.lower() in IMG_EXT:
        frames = int(dur * FPS)
        if clipe.get("zoom", True):
            vf = (f"scale={W*2}:{H*2}:force_original_aspect_ratio=increase,crop={W*2}:{H*2},"
                  f"zoompan=z='min(zoom+0.0008,1.12)':d={frames}"
                  f":x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={W}x{H}:fps={FPS},"
                  "setsar=1,format=yuv420p")
        else:
            vf = enquadra
        cmd = ["ffmpeg", "-y", "-loop", "1", "-i", arq, "-t", f"{dur}", "-vf", vf]
    else:
        cmd = ["ffmpeg", "-y", "-stream_loop", "-1", "-i", arq, "-t", f"{dur}",
               "-vf", enquadra]
    run(cmd + ["-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", saida])
    return dur


def srt_para_ass(srt, ass, nome_fonte):
    txt = Path(srt).read_text(encoding="utf-8-sig")
    eventos = []
    for bloco in re.split(r"\n\s*\n", txt.strip()):
        linhas = bloco.strip().splitlines()
        tempo = next((l for l in linhas if "-->" in l), None)
        if not tempo:
            continue
        ini, fim = [t.strip() for t in tempo.split("-->")]
        texto = " ".join(linhas[linhas.index(tempo) + 1:]).upper()
        texto = re.sub(r'<FONT COLOR="?#?FFD400"?>(.*?)</FONT>',
                       lambda m: "{\\c" + AMARELO_ASS + "}" + m.group(1) + "{\\c&H00FFFFFF&}",
                       texto, flags=re.I)
        texto = re.sub(r"\*(.+?)\*",
                       lambda m: "{\\c" + AMARELO_ASS + "}" + m.group(1) + "{\\c&H00FFFFFF&}",
                       texto)
        texto = re.sub(r"<[^>]+>", "", texto)

        def conv(t):
            h, m, rest = t.replace(",", ".").split(":")
            s = float(rest)
            return f"{int(h)}:{int(m):02d}:{s:05.2f}"

        # pop-in: começa em 80% e cresce para 100%
        eventos.append(
            f"Dialogue: 0,{conv(ini)},{conv(fim)},Drama,,0,0,0,,"
            "{\\fscx80\\fscy80\\t(0,90,\\fscx100\\fscy100)}" + texto)
    cabecalho = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Drama,{nome_fonte},92,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,1,0,1,7,3,2,80,80,620,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    Path(ass).write_text(cabecalho + "\n".join(eventos) + "\n", encoding="utf-8")


def fmt_srt(t):
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


_WHISPER = None


def _norm(w):
    return re.sub(r"[^\w]", "", w.lower())


def palavras_whisper(arquivo):
    """Tempos de cada palavra falada (Whisper, CPU). None se indisponível."""
    global _WHISPER
    try:
        import numpy as np
        os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
        from faster_whisper import WhisperModel
    except ImportError:
        return None
    if _WHISPER is None:
        _WHISPER = WhisperModel("small", device="cpu", compute_type="int8")
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(arquivo), "-f", "f32le",
                          "-ac", "1", "-ar", "16000", "-"], capture_output=True).stdout
    segs, _ = _WHISPER.transcribe(np.frombuffer(raw, np.float32), language="pt",
                                  word_timestamps=True)
    return [(w.start, w.end, _norm(w.word)) for sg in segs for w in sg.words]


def alinhar(palavras, falado, inicio, fim):
    """Dá (início, fim) a cada palavra da legenda usando os tempos do Whisper.
    Palavras não reconhecidas são interpoladas entre as vizinhas."""
    n = len(palavras)
    tempos = [None] * n
    if falado:
        sm = difflib.SequenceMatcher(a=[_norm(p) for p in palavras], b=[w[2] for w in falado],
                                     autojunk=False)
        for blk in sm.get_matching_blocks():
            for k in range(blk.size):
                ws = falado[blk.b + k]
                tempos[blk.a + k] = (ws[0], ws[1])
    # interpola lacunas
    i = 0
    while i < n:
        if tempos[i] is None:
            j = i
            while j < n and tempos[j] is None:
                j += 1
            ini = tempos[i - 1][1] if i > 0 else inicio
            fi = tempos[j][0] if j < n else fim
            passo = max(fi - ini, 0.01) / (j - i)
            for k in range(i, j):
                tempos[k] = (ini + passo * (k - i), ini + passo * (k - i + 1))
            i = j
        else:
            i += 1
    return tempos


def blocos_legenda(palavras, tempos, desloc):
    """Agrupa em blocos de até 3 palavras; quebra também em pausas longas."""
    out, atual = [], []
    for k, (p, (a, b)) in enumerate(zip(palavras, tempos)):
        if atual and (len(atual) == 3 or a - tempos[k - 1][1] > 0.45):
            out.append(atual)
            atual = []
        atual.append((p, a, b))
    if atual:
        out.append(atual)
    res = []
    for i, bl in enumerate(out):
        ini = bl[0][1] + desloc
        fim = (out[i + 1][0][1] if i + 1 < len(out) and out[i + 1][0][1] - bl[-1][2] < 0.6
               else bl[-1][2] + 0.25) + desloc
        res.append((ini, fim, " ".join(x[0] for x in bl)))
    return res


def preparar_cenas(cfg, base, tmp):
    """Modo automático: cada cena = visual + narração + texto da legenda.

    Com áudio, o Whisper acha o tempo real de cada palavra: a legenda acompanha
    a voz e, no arquivo único, cada cena começa quando a fala dela começa.
    Sem áudio (prévia), o tempo é estimado em ~2,5 palavras/s.
    Palavras entre *asteriscos* ficam amarelas.
    """
    respiro = float(cfg.get("respiro", 0.35))
    vel = float(cfg.get("palavras_por_segundo", 2.5))
    cenas = cfg["cenas"]
    textos = [re.sub(r"[\[(][^\])]*[\])]", "", c.get("legenda") or "").split() for c in cenas]
    completa = cfg.get("narracao_completa")
    srt, durs = [], []

    if completa:
        total = duracao(base / completa)
        todas = [p for t_ in textos for p in t_]
        tempos = alinhar(todas, palavras_whisper(base / completa), 0.0, total)
        # início de cada cena = início da primeira palavra dela
        inicios, k = [], 0
        for t_ in textos:
            inicios.append(tempos[k][0] if t_ and k < len(tempos) else (inicios[-1] if inicios else 0))
            k += len(t_)
        inicios[0] = 0.0
        for i in range(len(cenas)):
            fim = inicios[i + 1] if i + 1 < len(cenas) else total
            durs.append(max(fim - inicios[i], 0.8))
        k = 0
        for t_ in textos:  # blocos nunca atravessam a troca de cena
            if t_:
                srt += blocos_legenda(t_, tempos[k:k + len(t_)], 0.0)
            k += len(t_)
    else:
        t = 0.0
        for c, t_ in zip(cenas, textos):
            if c.get("audio"):
                fala = duracao(base / c["audio"])
                tempos = alinhar(t_, palavras_whisper(base / c["audio"]), 0.0, fala) if t_ else []
            else:
                fala = max(len(t_), 1) / vel
                tempos = alinhar(t_, None, 0.0, fala) if t_ else []
            dur = float(c.get("duracao") or (fala + respiro))
            if t_:
                srt += blocos_legenda(t_, tempos, t)
            durs.append(dur)
            t += dur

    srt.sort()
    srt = [(a, min(b, srt[i + 1][0]) if i + 1 < len(srt) else b, txt)
           for i, (a, b, txt) in enumerate(srt)]

    clipes, audios = [], []
    for i, cena in enumerate(cenas):
        dur = durs[i]
        visual = cena["visual"]
        if Path(visual).suffix.lower() in IMG_EXT and cena.get("mov", "push_in") != "zoom":
            # imagem estática -> parallax 2.5D (profundidade por IA, gratuito)
            animado = tmp / f"px{i:03d}.mp4"
            cmd = [sys.executable, str(Path(__file__).with_name("animar_parallax.py")),
                   str(base / visual), str(animado), "--mov", cena.get("mov", MOVS[i % len(MOVS)]),
                   "--dur", f"{dur}"]
            if cena.get("tremor"):
                cmd.append("--tremor")
            if cena.get("flicker"):
                cmd.append("--flicker")
            run(cmd)
            visual = str(animado)
        clipes.append({"arquivo": visual, "duracao": dur, "zoom": cena.get("zoom", True)})
        if not completa:
            a = tmp / f"a{i:03d}.wav"
            if cena.get("audio"):
                run(["ffmpeg", "-y", "-i", base / cena["audio"], "-af", f"apad=whole_dur={dur}",
                     "-t", f"{dur}", "-ar", "48000", "-ac", "2", a])
            else:
                run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
                     "-t", f"{dur}", a])
            audios.append(a)

    t = sum(durs)
    narr = tmp / "narracao.wav"
    if completa:
        run(["ffmpeg", "-y", "-i", base / completa, "-af", f"apad=whole_dur={t}", "-t", f"{t}",
             "-ar", "48000", "-ac", "2", narr])
    else:
        lista = tmp / "audios.txt"
        lista.write_text("".join(f"file '{a}'\n" for a in audios))
        run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", lista, "-c", "copy", narr])
    srt_path = tmp / "auto.srt"
    srt_path.write_text("\n".join(
        f"{n}\n{fmt_srt(a)} --> {fmt_srt(b)}\n{txt}\n" for n, (a, b, txt) in enumerate(srt, 1)),
        encoding="utf-8")
    (base / "legendas.srt").write_text(srt_path.read_text(encoding="utf-8"), encoding="utf-8")
    return dict(cfg, clipes=clipes, narracao=str(narr), legendas=str(srt_path) if srt else None)


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    cfg_path = Path(sys.argv[1]).resolve()
    base = cfg_path.parent
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    if not shutil.which("ffmpeg"):
        sys.exit("ffmpeg não encontrado.")

    tmp = Path(tempfile.mkdtemp(prefix="montagem-"))
    if cfg.get("cenas"):
        cfg = preparar_cenas(cfg, base, tmp)
    partes, total = [], 0.0
    for i, clipe in enumerate(cfg["clipes"]):
        p = tmp / f"p{i:03d}.mp4"
        total += normalizar(clipe, base, p)
        partes.append(p)
        print(f"clipe {i+1}/{len(cfg['clipes'])} ok")

    lista = tmp / "lista.txt"
    lista.write_text("".join(f"file '{p}'\n" for p in partes))
    video = tmp / "video.mp4"
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", lista, "-c", "copy", video])

    entradas = ["-i", video]
    filtros, mix = [], []
    idx = 1
    if cfg.get("narracao"):
        entradas += ["-i", base / cfg["narracao"]]
        filtros.append(f"[{idx}:a]aresample=48000,volume=1.0[narr]")
        mix.append("[narr]")
        idx += 1
    if cfg.get("musica"):
        vol = cfg.get("volume_musica", 0.15)
        entradas += ["-stream_loop", "-1", "-i", base / cfg["musica"]]
        filtros.append(f"[{idx}:a]aresample=48000,volume={vol},"
                       f"afade=t=out:st={max(total-1.5,0)}:d=1.5[mus]")
        mix.append("[mus]")
        idx += 1

    vf = "null"
    if cfg.get("legendas"):
        ass = tmp / "legendas.ass"
        srt_para_ass(base / cfg["legendas"], ass, fonte())
        vf = f"ass={ass}"
    filtros.insert(0, f"[0:v]{vf}[v]")

    mapa = ["-map", "[v]"]
    if mix:
        filtros.append(f"{''.join(mix)}amix=inputs={len(mix)}:duration=longest:normalize=0,"
                       "alimiter=limit=0.95[a]")
        mapa += ["-map", "[a]", "-c:a", "aac", "-b:a", "192k"]

    saida = base / cfg.get("saida", "final.mp4")
    run(["ffmpeg", "-y", *entradas, "-filter_complex", ";".join(filtros), *mapa,
         "-t", f"{total}", "-c:v", "libx264", "-preset", "medium", "-crf", "20",
         "-pix_fmt", "yuv420p", "-movflags", "+faststart", saida])
    shutil.rmtree(tmp, ignore_errors=True)
    print(f"Pronto: {saida} ({total:.1f}s)")


if __name__ == "__main__":
    main()
