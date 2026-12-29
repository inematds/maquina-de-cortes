"""Corte por assunto: longo, 16:9, sem recodificar a imagem."""
import json
import os
import re

from . import ia, live
from .config import RAIZ

MIN, MAX = 120, 900


def segundos(t):
    p = [int(x) for x in str(t).split(':')]
    if len(p) not in (2, 3) or min(p) < 0:
        raise ValueError(f'tempo inválido: {t}')
    return sum(x * 60 ** i for i, x in enumerate(reversed(p)))


def validar(topicos, duracao):
    """Descarta tópico sem título, fora da live, fora do tamanho ou em cima do anterior. Devolve (bons, descartes)."""
    bons, fora = [], []
    for t in topicos if isinstance(topicos, list) else []:
        try:
            i, f, titulo = segundos(t['start']), segundos(t['end']), str(t['title']).strip()
        except (KeyError, TypeError, ValueError) as e:
            fora.append(f'tópico inválido: {e}')
            continue
        f = min(f, int(duracao))
        motivo = ('sem título' if not titulo else f'{f - i} s, fora de {MIN} a {MAX}' if not MIN <= f - i <= MAX
                  else 'em cima de outro corte' if any(i < b['fim'] and b['ini'] < f for b in bons) else '')
        if motivo:
            fora.append(f'{titulo or "?"}: {motivo}')
        else:
            bons.append({'ini': i, 'fim': f, 'titulo': titulo[:100], 'descricao': str(t.get('description') or '').strip(), 'tags': [str(x) for x in t.get('tags') or []][:10]})
    return bons, fora


def escolher(p, segs, nivel, log=print):
    arq = os.path.join(p, f'topics-{nivel}.json')
    if os.path.exists(arq):
        with open(arq, encoding='utf-8') as f:
            d = json.load(f)
    else:
        with open(os.path.join(RAIZ, 'prompts/assunto.txt'), encoding='utf-8') as f:
            pedido = f.read() + '\n'.join(live.condensar(segs))
        d = ia.pedir(f'assunto_{nivel}', pedido, p)
        if not isinstance(d.get('topics'), list):
            raise ia.ErroIA('a análise veio sem a lista topics')
        with open(arq, 'w', encoding='utf-8') as f:
            json.dump(d, f, ensure_ascii=False, indent=2)
    with open(os.path.join(p, 'topics.json'), 'w', encoding='utf-8') as f:      # nome que o x3 espera
        json.dump(d, f, ensure_ascii=False, indent=2)
    bons, fora = validar(d['topics'], segs[-1]['fim'] + 5)
    for x in fora:
        log(f'descartado: {x}')
    return bons


def cortar(p, fonte, cortes, log=print):
    pasta = os.path.join(p, 'clips')
    os.makedirs(pasta, exist_ok=True)
    out, falhou = [], []
    for c in cortes:
        nome = re.sub(r'[^\w -]', '', c['titulo'])[:50].strip() or 'corte'
        arq = os.path.join(pasta, f"clip_{c['ini']}-{c['fim']}_{nome}.mp4")
        if not (os.path.exists(arq) and os.path.getsize(arq)):
            tmp = arq[:-4] + '.tmp.mp4'
            # Áudio sempre em AAC: o do YouTube é Opus, e MP4 com Opus é recusado pelo TikTok.
            r = live.rodar(['ffmpeg', '-v', 'error', '-nostdin', '-y', '-ss', c['ini'], '-i', fonte, '-t', c['fim'] - c['ini'], '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k',
                            '-movflags', '+faststart', '-avoid_negative_ts', 'make_zero', tmp], 1800)
            if r.returncode or not os.path.exists(tmp) or not os.path.getsize(tmp):
                log(f"não cortei {c['titulo']}: {r.stderr[-200:]}")
                falhou.append({**c, 'status': 'falhou'})
                continue
            os.replace(tmp, arq)
        out.append({**c, 'arquivo': arq})
    with open(os.path.join(p, 'clips_manifest.json'), 'w', encoding='utf-8') as f:   # mesmo formato que o x3 lê
        json.dump([{'index': i, 'file': c['arquivo'], 'filename': os.path.basename(c['arquivo']), 'title': c['titulo'], 'description': c['descricao'],
                    'tags': c['tags'], 'duration': c['fim'] - c['ini']} for i, c in enumerate(out, 1)], f, ensure_ascii=False, indent=2)
    if cortes and not out:
        raise live.ErroLive('nenhum corte saiu do ffmpeg')
    return out + falhou
