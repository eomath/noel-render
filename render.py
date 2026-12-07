"""Monta o vídeo final da Carta Mágica do Noel.

Entrada: vídeo base (fixo), áudio do nome (ElevenLabs), foto opcional, nome/idade/cidade.
Saída: MP4 com o áudio do nome encaixado, nome escrito no livro (animado), cidade,
selo "Lista dos Bem-Comportados" e foto da criança no livro.

Os tempos e posições ficam em config.json, para ajustar quando o vídeo base definitivo
do Flow ficar pronto, sem mexer no código.
"""
import json, os, subprocess, tempfile, shutil, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(HERE, "config.json"), encoding="utf-8"))
FONTS = os.environ.get("FONTS_DIR", os.path.join(HERE, "fonts"))


def baixar(url, destino):
    req = urllib.request.Request(url, headers={"User-Agent": "carta-magica-render"})
    with urllib.request.urlopen(req, timeout=120) as r, open(destino, "wb") as f:
        shutil.copyfileobj(r, f)
    return destino


def duracao(path):
    out = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                   "-of", "default=nw=1:nk=1", path])
    return float(out)


def ts(t):
    h, r = divmod(t, 3600); m, s = divmod(r, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def ass_livro(nome, cidade, cfg):
    """Legenda ASS com o nome escrito aos poucos, a cidade e o selo."""
    b = cfg["livro"]
    W, H = CFG["largura"], CFG["altura"]
    t0, t1 = b["inicio"], b["fim"]
    nx, ny = b["nome_xy"]; cx, cy = b["cidade_xy"]; sx, sy = b["selo_xy"]
    escrita = b.get("tempo_escrita", 1.6)
    linhas = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Livro,Lora,{b['tam_nome']},&H00202080,&H00202080,&H00F0F8FF,&H00000000,1,1,0,0,100,100,0,0,1,0,0,5,0,0,0,1",
        f"Style: Cidade,Lora,{b['tam_cidade']},&H00303050,&H00303050,&H00F0F8FF,&H00000000,0,1,0,0,100,100,0,0,1,0,0,5,0,0,0,1",
        "Style: Selo,Poppins,30,&H00FFFFFF,&H00FFFFFF,&H002030C0,&H002030C0,1,0,0,0,100,100,0,0,3,8,0,5,0,0,0,1",
        "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    largura_nome = int(b["tam_nome"] * 0.62 * max(len(nome), 3))
    x_ini = nx - largura_nome // 2
    ms = int(escrita * 1000)
    linhas.append(f"Dialogue: 1,{ts(t0)},{ts(t1)},Livro,,0,0,0,,{{\\pos({nx},{ny})\\clip({x_ini},{ny-120},{x_ini},{ny+120})\\t(0,{ms},\\clip({x_ini},{ny-120},{x_ini+largura_nome+40},{ny+120}))}}{nome}")
    if cidade:
        tc = t0 + escrita + 0.3
        linhas.append(f"Dialogue: 1,{ts(tc)},{ts(t1)},Cidade,,0,0,0,,{{\\pos({cx},{cy})\\fad(400,0)}}{cidade}")
    tsel = t0 + escrita + 1.2
    linhas.append(f"Dialogue: 2,{ts(tsel)},{ts(t1)},Selo,,0,0,0,,{{\\pos({sx},{sy})\\fscx220\\fscy220\\alpha&HFF&\\t(0,250,\\fscx100\\fscy100\\alpha&H00&)\\frz-8}}✓ Lista dos\\NBem-Comportados")
    return "\n".join(linhas) + "\n"


def montar(job, saida):
    """job: dict com nome, idade, cidade, name_audio (path), photo (path|None), base (path)."""
    tmp = tempfile.mkdtemp(prefix="noel_")
    try:
        base = job["base"]
        nome = job["nome"].strip()[:24]
        cidade = (job.get("cidade") or "").strip()[:28]
        ass = os.path.join(tmp, "livro.ass")
        open(ass, "w", encoding="utf-8").write(ass_livro(nome, cidade, CFG))

        inputs = ["-i", base, "-i", job["name_audio"]]
        filtros = []
        # áudio: base + nome encaixado no segundo configurado (com leve ducking do fundo)
        na = CFG["nome_audio_em"]
        dur_nome = duracao(job["name_audio"])
        filtros.append(f"[1:a]adelay={int(na*1000)}|{int(na*1000)},volume=1.6[nm]")
        filtros.append(f"[0:a]volume='if(between(t,{na},{na+dur_nome}),0.35,1)':eval=frame[bg]")
        filtros.append("[bg][nm]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-16:TP=-1.5[aout]")

        v = "[0:v]"
        if job.get("photo"):
            inputs += ["-loop", "1", "-i", job["photo"]]
            p = CFG["foto"]
            t0, t1 = CFG["livro"]["inicio"], CFG["livro"]["fim"]
            filtros.append(f"[2:v]scale={p['tam']}:{p['tam']}:force_original_aspect_ratio=increase,crop={p['tam']}:{p['tam']},"
                           f"format=rgba,rotate={p.get('angulo',0)}*PI/180:c=none:ow=rotw(iw):oh=roth(ih),"
                           f"fade=in:st={t0}:d=0.6:alpha=1[ft]")
            filtros.append(f"{v}[ft]overlay={p['xy'][0]}-overlay_w/2:{p['xy'][1]}-overlay_h/2:enable='between(t,{t0},{t1})':shortest=1[vf]")
            v = "[vf]"
        fontsdir = FONTS.replace(":", "\\:")
        assp = ass.replace(":", "\\:")
        filtros.append(f"{v}ass='{assp}':fontsdir='{fontsdir}'[vout]")

        cmd = ["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", ";".join(filtros),
               "-map", "[vout]", "-map", "[aout]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "24",
               "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart",
               "-t", str(duracao(base)), saida]
        subprocess.run(cmd, check=True, timeout=300)
        return saida
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
