"""Corte viral bem curto: a IA escolhe pelo gancho; o podcast-em-shorts monta em 9:16 com manchete e legenda palavra por palavra."""
import json
import os
import re
import shutil
import subprocess
import sys

from . import config, ia, live
from .config import RAIZ

MIN, MAX = 15, 59
PESOS = {'gancho': 40, 'fluxo': 20, 'valor': 25, 'interesse': 15}
FOLGA = 2.0        # segundos a mais em cada ponta, para o corte cair na palavra certa
PAUSA = 2.0        # silêncio entre trechos no áudio único que vai ao Whisper


def nota(n):
    return round(sum(n[k] * p for k, p in PESOS.items()) / 100)


def validar(virais, segs, minima=0, quantos=99):
    """Confere índices, duração, textos e sobreposição; ordena pela nota. Devolve (bons, descartes)."""
    bons, fora = [], []
    for v in virais if isinstance(virais, list) else []:
        try:
            de, ate = int(v['de']), int(v['ate'])
            notas = {k: max(0, min(100, int(v[k]))) for k in PESOS}
            tela, titulo = ' '.join(str(v['tela']).split()), ' '.join(str(v['titulo']).split())
            if not 0 <= de <= ate < len(segs):
                raise ValueError(f'linhas {de} a {ate} não existem')
        except (KeyError, TypeError, ValueError) as e:
            fora.append(f'trecho inválido: {type(e).__name__} {e}')
            continue
        i, f = segs[de]['ini'], segs[ate]['fim']
        motivo = ('sem título ou manchete' if not tela or not titulo else f'{f - i:.0f} s, fora de {MIN} a {MAX}' if not MIN <= f - i <= MAX
                  else f'nota {nota(notas)}, abaixo de {minima}' if nota(notas) < minima else '')
        if motivo:
            fora.append(f'{tela or "?"}: {motivo}')
            continue
        bons.append({'ini': round(i, 2), 'fim': round(f, 2), 'tela': tela, 'titulo': titulo[:100], 'descricao': str(v.get('descricao') or '').strip(), 'notas': notas, 'nota': nota(notas),
                     'tags': [str(x) for x in v.get('tags') or []][:10], 'motivo': str(v.get('motivo') or '').strip()})
    out = []
    for b in sorted(bons, key=lambda b: -b['nota']):
        if any(b['ini'] < o['fim'] and o['ini'] < b['fim'] for o in out):
            fora.append(f"{b['tela']}: em cima de um trecho com nota maior")
        elif len(out) < quantos:
            out.append(b)
    return out, fora


def escolher(p, segs, nivel, quantos, minima, log=print):
    arq = os.path.join(p, f'virais-{nivel}.json')
    if os.path.exists(arq):
        with open(arq, encoding='utf-8') as f:
            d = json.load(f)
    else:
        with open(os.path.join(RAIZ, 'prompts/viral.txt'), encoding='utf-8') as f:
            pedido = f.read()
        # Pede o dobro: parte cai na nota, no tamanho ou na checagem do vídeo.
        for k, v in (('quantos', quantos * 2), ('minimo', MIN + 3), ('maximo', MAX - 4)):
            pedido = pedido.replace('{' + k + '}', str(v))
        d = ia.pedir(f'viral_{nivel}', pedido + '\n'.join(f"{n}|{s['ini']:.0f}|{s['fim']:.0f}|{s['texto']}" for n, s in enumerate(segs)), p)
        if not isinstance(d.get('virais'), list):
            raise ia.ErroIA('a análise veio sem a lista virais')
        with open(arq, 'w', encoding='utf-8') as f:
            json.dump(d, f, ensure_ascii=False, indent=2)
    bons, fora = validar(d['virais'], segs, minima, quantos)
    for x in fora:
        log(f'descartado: {x}')
    return bons


def trocas():
    """Nomes que o Whisper costuma errar. marca/trocas.json: {"errado": "certo"}."""
    try:
        with open(os.path.join(RAIZ, 'marca/trocas.json'), encoding='utf-8') as f:
            return {k.casefold(): v for k, v in json.load(f).items()}
    except OSError:
        return {}


def corrigir(palavras, mapa):
    out = []
    for w in palavras:
        if out and re.match(r'-\w', w['word']):       # "sexta" + "-feira" é uma palavra só
            out[-1] = {**out[-1], 'word': out[-1]['word'] + w['word'], 'end': w['end']}
            continue
        m = re.fullmatch(r'(\W*)(.*?)(\W*)', w['word'])
        out.append({**w, 'word': m[1] + mapa.get(m[2].casefold(), m[2]) + m[3]})
    return out


def limites(palavras, ini, fim):
    """Índices da primeira e da última palavra do trecho. Se a frase não fechou, aceita as palavras da folga até fechá-la."""
    a = next((i for i, w in enumerate(palavras) if w['start'] >= ini - .35), None)
    b = max((i for i, w in enumerate(palavras) if w['end'] <= fim + .35), default=None)
    if a is None or b is None or b <= a:
        raise ValueError('sem palavras no trecho')
    # A frase pode começar um pouco antes do tempo anotado ("Não" adianta…): volta até a fronteira, no máximo 4 palavras.
    for i in range(a, max(-1, a - 5), -1):
        if i == 0 or re.search(r'[.?!]$', palavras[i - 1]['word']) or palavras[i]['start'] - palavras[i - 1]['end'] > .8:
            a = i
            break
    for j in range(b, len(palavras)):
        if re.search(r'[.?!]$', palavras[j]['word']):
            return a, j
    return a, b


def _recortar(fonte, p, cortes):
    """Um arquivo pequeno por trecho: a live tem horas e está em AV1, lenta para abrir em cada quadro."""
    os.makedirs(p, exist_ok=True)
    for n, c in enumerate(cortes, 1):
        c['_ini'] = max(0, c['ini'] - FOLGA)
        c['_mp4'] = os.path.join(p, f'trecho-{n:02d}.mp4')
        r = live.rodar(['ffmpeg', '-v', 'error', '-nostdin', '-y', '-ss', c['_ini'], '-i', fonte, '-t', c['fim'] + FOLGA - c['_ini'], '-r', 30, '-c:v', 'libx264',
                        '-preset', 'veryfast', '-crf', 18, '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '192k', c['_mp4']], 900)
        if r.returncode:
            c['_erro'] = f'não recortei: {r.stderr.strip()[-200:]}'      # os outros seguem; este volta na próxima rodada


def _palavras(p, cortes):
    """Junta os trechos num áudio só: uma vez na GPU em vez de uma por corte."""
    lista, t = [], 0.0
    for c in cortes:
        dur = float(live.rodar(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', c['_mp4']], 60).stdout)
        c['_t'], c['_dur'] = t, dur
        t += dur + PAUSA
        lista += ['-i', c['_mp4']]
    filtro = ';'.join(f"[{i}:a:0]aresample=16000,aformat=channel_layouts=mono,apad=whole_dur={c['_dur'] + PAUSA:.3f},atrim=0:{c['_dur'] + PAUSA:.3f}[a{i}]" for i, c in enumerate(cortes))
    filtro += ';' + ''.join(f'[a{i}]' for i in range(len(cortes))) + f'concat=n={len(cortes)}:v=0:a=1[o]'
    wav = os.path.join(p, 'trechos.wav')
    r = live.rodar(['ffmpeg', '-v', 'error', '-nostdin', '-y', *lista, '-filter_complex', filtro, '-map', '[o]', wav], 600)
    if r.returncode:
        raise live.ErroLive(f'não juntei o áudio dos trechos: {r.stderr[-200:]}')
    saida = live.whisper(wav, os.path.join(p, 'palavras'), palavras=True, timeout=2 * 3600)
    with open(os.path.join(saida, 'words.json'), encoding='utf-8') as f:
        todas = corrigir(json.load(f), trocas())
    for c in cortes:
        c['_w'] = [{**w, 'start': round(max(0, w['start'] - c['_t']), 3), 'end': round(w['end'] - c['_t'], 3)} for w in todas
                   if c['_t'] <= (w['start'] + w['end']) / 2 < c['_t'] + c['_dur']]


def _pes(raiz, *args, timeout=600):
    return live.rodar([sys.executable, os.path.join(config.pes(), 'pes.py'), args[0], '--raiz', raiz, *args[1:]], timeout)


def _porque(r):
    """Só as linhas que falharam, sem os avisos do OpenCV nem a lista do que passou."""
    linhas = [l.strip() for l in (r.stdout + '\n' + r.stderr).splitlines() if 'falhou' in l.casefold() and 'setPreferable' not in l]
    linhas = [l for l in linhas if not l.startswith('QUADROS FALHOU')] or linhas
    return ' · '.join(linhas)[:200] or (r.stderr.strip() or r.stdout.strip() or 'a checagem falhou sem explicar')[-200:]


class NaoMontou(RuntimeError):
    """O vídeo não chegou a existir; diferente de reprovado, que foi visto e não passou."""


def _montar(raiz, ep, c):
    """Um trecho = um episódio do podcast-em-shorts. Devolve o motivo da reprovação, ou ''."""
    pasta = os.path.join(raiz, 'episodios', ep)
    shutil.rmtree(pasta, ignore_errors=True)
    pj = os.path.join(raiz, ep + '-palavras.json')
    with open(pj, 'w', encoding='utf-8') as f:
        json.dump([{'words': c['_w']}], f, ensure_ascii=False)
    for args in (('novo', ep, '--video', c['_mp4']), ('transcrever', ep, '--de-json', pj)):
        r = _pes(raiz, *args)
        if r.returncode:
            raise NaoMontou(f'{args[0]}: {r.stderr.strip()[-200:]}')
    with open(os.path.join(pasta, 'work/palavras.json'), encoding='utf-8') as f:
        w = json.load(f)
    a, b = limites([{'word': x['w'], 'start': x['s'], 'end': x['e']} for x in w], c['ini'] - c['_ini'], c['fim'] - c['_ini'])
    with open(os.path.join(pasta, 'clips.json'), 'w', encoding='utf-8') as f:
        json.dump({'clips': [{'id': 's1', 'de': 'c01', 'ini': a, 'fim': b, 's': w[a]['s'], 'e': w[b]['e'], 'titulo': c['tela']}]}, f, ensure_ascii=False)
    c['fala'] = ' '.join(x['w'] for x in w[a:b + 1])
    r = _pes(raiz, 'layout', ep)
    if not r.returncode:
        r = _pes(raiz, 'render', ep, 's1')
        if r.returncode:            # câmera apertada para a manchete: a tela inteira sempre cabe
            c['aviso'] = r.stderr.strip()[-160:]
            r = _pes(raiz, 'layout', ep, '--forcar', 'tela')
            r = r if r.returncode else _pes(raiz, 'render', ep, 's1')
    if r.returncode:
        raise NaoMontou(f'montagem: {r.stderr.strip()[-200:]}')
    mp4 = os.path.join(pasta, 'clips/s1.mp4')
    c['arquivo'] = mp4
    q = _pes(raiz, 'checar-quadros', mp4, '--legendas', mp4[:-4] + '.legendas.json')
    t = _pes(raiz, 'checar-conteudo', ep, 's1')
    return '; '.join(_porque(x) for x in (q, t) if x.returncode)


def montar(p, fonte, cortes, log=print):
    raiz = os.path.join(p, 'virais')
    os.makedirs(raiz, exist_ok=True)
    shutil.copytree(os.path.join(config.pes(), 'marca'), os.path.join(raiz, 'marca'), dirs_exist_ok=True)
    m = os.path.join(raiz, 'marca/marca.json')
    with open(m, encoding='utf-8') as f:
        d = json.load(f)
    d['duracao'] = {'min': MIN, 'max': MAX}
    with open(m, 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
    if not cortes:
        return []
    _recortar(fonte, raiz, cortes)
    inteiros = [c for c in cortes if not c.get('_erro')]
    if not inteiros:
        raise live.ErroLive(cortes[0]['_erro'])
    _palavras(raiz, inteiros)
    out = []
    for n, c in enumerate(cortes, 1):
        try:
            if c.get('_erro'):
                raise NaoMontou(c['_erro'])
            motivo, estado = _montar(raiz, f"v{int(c['ini'])}-{int(c['fim'])}", c), 'reprovado'
        except NaoMontou as e:
            motivo, estado = str(e), 'falhou'       # volta na próxima rodada
        except (ValueError, KeyError, OSError, subprocess.SubprocessError) as e:
            motivo, estado = f'{type(e).__name__}: {e}', 'falhou'
        if motivo:
            log(f"{estado}: {c['tela']}: {motivo}")
        c = {k: v for k, v in c.items() if not k.startswith('_')}
        out.append({**c, 'status': estado if motivo else 'pronto', 'motivo': (c['motivo'] + (f' | Reprovado: {motivo}' if motivo else '')).strip()})
    return out
