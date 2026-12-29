"""A live: listar, transcrever e baixar. Tudo que já existe na pasta é aproveitado."""
import json
import os
import re
import shutil
import subprocess

from . import config

YT = ['yt-dlp', '--remote-components', 'ejs:github']


class ErroLive(RuntimeError):
    pass


def rodar(cmd, timeout, **kw):
    return subprocess.run([str(c) for c in cmd], capture_output=True, text=True, timeout=timeout, **kw)


def listar(youtube_id, maximo=20):
    """Lives encerradas do canal, da mais nova para a mais antiga (sem chave de API)."""
    r = rodar([*YT, '--flat-playlist', '--extractor-args', 'youtubetab:approximate_date', '--playlist-end', maximo, '-J',
               f'https://www.youtube.com/channel/{youtube_id}/streams'], 180)
    if r.returncode:
        raise ErroLive(f'não consegui listar as lives: {r.stderr[-200:]}')
    out = []
    for e in json.loads(r.stdout).get('entries') or []:
        if e and e.get('live_status') in (None, 'was_live') and e.get('duration'):
            d = e.get('upload_date') or ''
            out.append({'video_id': e['id'], 'titulo': e.get('title') or '', 'data_live': f'{d[:4]}-{d[4:6]}-{d[6:]}' if len(d) == 8 else ''})
    return out


def pasta(maquina, vid):
    if not re.fullmatch(r'[\w-]{6,20}', vid):
        raise ErroLive(f'código de vídeo inválido: {vid}')
    p = os.path.join(maquina['entrada']['pasta'], vid)
    os.makedirs(p, exist_ok=True)
    return p


def video_ok(p):
    return os.path.isfile(p) and 'video' in rodar(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=codec_type', '-of', 'csv=p=0', p], 60).stdout


def _yt(args, url, timeout):
    """Com o login do navegador primeiro; sem ele, tenta de novo."""
    for extra in (['--cookies-from-browser', 'firefox'], []):
        if rodar([*YT, *extra, *args, url], timeout).returncode == 0:
            return True
    return False


def gpu(quem, cmd, timeout, **kw):
    """Trabalho de GPU sempre pela fila da máquina, quando ela existe."""
    fila = os.path.join(config.PROJETOS, 'wifi', 'scripts', 'gpu-fila')
    return rodar([fila, quem, '--', *cmd] if os.path.exists(fila) else cmd, timeout, **kw)


def whisper(entrada, saida, palavras=False, timeout=6 * 3600):
    """Whisper local do inemavox. Devolve a pasta com transcript.json (e words.json)."""
    iv = config.inemavox()
    os.makedirs(saida, exist_ok=True)
    cmd = [os.path.join(iv, 'venv/bin/python'), 'transcrever_v1.py', '--in', entrada, '--outdir', saida, '--whisper-model', 'large-v3', '--src', 'pt']
    r = gpu('maquina-de-cortes', cmd + (['--words'] if palavras else []), timeout, cwd=iv)
    if r.returncode or not os.path.exists(os.path.join(saida, 'words.json' if palavras else 'transcript.json')):
        raise ErroLive(f'a transcrição falhou (código {r.returncode}): {(r.stdout + r.stderr)[-300:]}')
    return saida


def transcrever(p, vid):
    """Garante transcript_raw.json3 (legenda do YouTube ou Whisper) e condensed.txt. Devolve os segmentos."""
    bruto = os.path.join(p, 'transcript_raw.json3')
    if not os.path.exists(bruto):
        url = f'https://www.youtube.com/watch?v={vid}'
        _yt(['--write-auto-sub', '--sub-lang', 'pt', '--skip-download', '--sub-format', 'json3', '-o', os.path.join(p, '%(id)s')], url, 300)
        leg = os.path.join(p, f'{vid}.pt.json3')
        if os.path.exists(leg):
            os.replace(leg, bruto)
        else:
            w = whisper(url, os.path.join(p, 'whisper'))
            with open(os.path.join(w, 'transcript.json'), encoding='utf-8') as f:
                ev = [{'tStartMs': int(s['start'] * 1000), 'dDurationMs': int((s['end'] - s['start']) * 1000), 'segs': [{'utf8': s['text'].strip()}]}
                      for s in json.load(f) if s.get('text', '').strip()]
            if not ev:
                raise ErroLive('a live não tem fala transcrita')
            with open(bruto, 'w', encoding='utf-8') as f:
                json.dump({'events': ev, 'fonte': 'whisper-inemavox'}, f, ensure_ascii=False)
            shutil.rmtree(w, ignore_errors=True)
    segs = segmentos(bruto)
    cond = os.path.join(p, 'condensed.txt')
    if not os.path.exists(cond):
        with open(cond, 'w', encoding='utf-8') as f:
            f.write('\n'.join(condensar(segs)))
    return segs


def segmentos(bruto):
    with open(bruto, encoding='utf-8') as f:
        ev = json.load(f).get('events', [])
    out = []
    for e in ev:
        t = ''.join(s.get('utf8', '') for s in e.get('segs') or []).replace('\n', ' ').strip()
        if t:
            i = e.get('tStartMs', 0) / 1000
            if out and out[-1]['fim'] > i:      # a legenda do YouTube sobrepõe linhas
                out[-1]['fim'] = max(out[-1]['ini'], i)
            out.append({'ini': i, 'fim': i + e.get('dDurationMs', 0) / 1000, 'texto': t})
    if not out:
        raise ErroLive('transcrição vazia')
    return out


def mmss(s):
    return f'{int(s // 60):02d}:{int(s % 60):02d}'


def condensar(segs, bloco=30):
    out, ini, txt = [], None, []
    for s in segs:
        ini = s['ini'] if ini is None else ini
        txt.append(s['texto'])
        if s['fim'] - ini > bloco:
            out.append(f"[{mmss(ini)}-{mmss(s['fim'])}] {' '.join(txt)}")
            ini, txt = None, []
    if txt:
        out.append(f"[{mmss(ini)}-{mmss(segs[-1]['fim'])}] {' '.join(txt)}")
    return out


def baixar(p, vid):
    v = os.path.join(p, 'source.mp4')
    if video_ok(v):
        return v
    if os.path.exists(v):
        os.remove(v)
    fmt = 'bestvideo[height<=1080]+bestaudio[ext=m4a]/bestvideo[height<=1080]+bestaudio/best[height<=1080]'
    _yt(['-f', fmt, '--merge-output-format', 'mp4', '-o', v], f'https://www.youtube.com/watch?v={vid}', 3 * 3600)
    if not video_ok(v):
        raise ErroLive('não consegui baixar a live')
    return v
