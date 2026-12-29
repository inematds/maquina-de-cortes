"""Entrega o corte ao publicador (yt-pub-x3) pelo comando dele. Desligada, só mostra o que faria."""
import json
import os
import re
import subprocess
import time

import yaml

from . import config, db, live, regra


def aceita_corte():
    """O x3 precisa do --corte: sem ele o corte entraria como vídeo novo e passaria na frente da fila."""
    cmd = os.path.join(config.x3(), 'yt-pub-x3')
    return os.path.exists(cmd) and '--corte' in live.rodar([cmd, 'enviar-arquivo', '--help'], 60).stdout


def x3_ainda_corta(canal):
    """Só um sistema corta por vez: dois cortes do mesmo trecho têm arquivos diferentes e sairiam os dois."""
    return bool((_ficha(canal).get('cortes') or {}).get('ligado'))


def redes(canal):
    """Redes para onde o publicador também manda o vídeo vertical deste canal."""
    rs = _ficha(canal).get('rs') or {}
    return list(rs.get('redes') or []) if rs.get('ligado') and rs.get('provedor') else []


def _ficha(canal):
    pasta = os.path.expanduser(os.environ.get('X3_CANAIS') or os.path.join(config.x3(), 'canais'))
    try:
        with open(os.path.join(pasta, canal + '.yaml'), encoding='utf-8') as f:
            return yaml.safe_load(f) or {}
    except FileNotFoundError:
        raise live.ErroLive(f'o publicador não tem o canal {canal}') from None


def _x3(*args):
    r = live.rodar([os.path.join(config.x3(), 'yt-pub-x3'), *args], 120)
    if r.returncode:
        raise live.ErroLive(f'o publicador recusou: {(r.stderr or r.stdout).strip()[-200:]}')
    return r.stdout


def assumir(canal):
    """O publicador para de cortar este canal. Devolve {feitas, pendentes}: o que ele já processou e o que faltava."""
    return json.loads(_x3('passar-cortes', canal))


def devolver(canal):
    _x3('passar-cortes', canal, '--voltar')


_guardado = {}


def situacao(con, m, agora=time.monotonic):
    """O que o publicador fez com cada corte entregue, por 20 s. Ele fora do ar: devolve {} e o painel diz que não sabe."""
    itens = [r[0] for r in con.execute("""SELECT e.ref FROM entregas e JOIN cortes c ON c.id=e.corte_id
        WHERE c.maquina=? AND e.status='entregue' AND e.ref!=''""", (m['id'],))]
    chave = (config.x3(), m['id'], tuple(itens))
    if chave in _guardado and agora() - _guardado[chave][0] < 20:
        return _guardado[chave][1]
    try:
        r = json.loads(_x3('situacao-cortes', m['entrada']['canal'], *itens))
    except (live.ErroLive, OSError, ValueError, subprocess.SubprocessError):
        r = {}
    _guardado.clear()
    _guardado[chave] = (agora(), r)
    return r


_listas = {}


def video_ok(p):
    """O caminho vem do publicador e pode ser um atalho para outro disco: vale o arquivo de verdade. Devolve ele, ou ''."""
    p = os.path.realpath(p)
    return p if p.lower().endswith('.mp4') and os.path.isfile(p) else ''


def do_publicador(m, agora=time.monotonic):
    """Todos os cortes de live que estão no publicador deste canal, por 20 s. {} = ele não respondeu."""
    canal, chave = m['entrada']['canal'], (config.x3(), m['entrada']['canal'])
    if chave not in _listas or agora() - _listas[chave][0] >= 20:
        try:
            r = json.loads(_x3('listar-cortes', canal))
            for c in r['cortes']:
                c['tem_video'] = bool(video_ok(c['arquivo']))
        except (live.ErroLive, OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError):
            r = {}
        _listas[chave] = (agora(), r)
    return _listas[chave][1]


def avisar_live(m, vid, cortes=None, transcricao=''):
    """O publicador usa a transcrição para dar título, descrição e capa à live, e a lista de lives alimenta o catálogo."""
    _x3('registrar-live', m['entrada']['canal'], vid, '--titulo', m.get('_titulo') or '', '--data', m.get('_data') or '',
        *([] if cortes is None else ['--cortes', str(cortes)]), *(['--transcricao', transcricao] if transcricao else []))


def plano(con, m):
    """[(corte, canal)] que ainda não saiu, da maior nota para a menor; sem nota, por ordem de chegada."""
    out = []
    for c in con.execute("SELECT * FROM cortes WHERE maquina=? AND status='pronto' ORDER BY nota IS NULL, nota DESC, id", (m['id'],)).fetchall():
        if con.execute('SELECT 1 FROM entregas WHERE corte_id=?', (c['id'],)).fetchone():
            continue                # já saiu num canal: mudar os destinos não repete o vídeo em outro
        if regra.espera_assunto(m['saida'], m['entrada']['canal'], c['combina']):
            continue
        k = regra.destino(m['saida'], m['entrada']['canal'], json.loads(c['combina'] or '[]'), c['id'])
        if k:
            out.append((c, k))
    return out


def _enviar(c, canal):
    with_tags = ','.join(json.loads(c['tags']))
    r = live.rodar([os.path.join(config.x3(), 'yt-pub-x3'), 'enviar-arquivo', c['arquivo'], '--canal', canal, '--corte', '--titulo', c['titulo'],
                    '--descricao', c['descricao'] or c['titulo'], '--tags', with_tags, '--origem', f"live:{c['video_id']}"], 900)
    if r.returncode == 0:
        n = re.search(r'item (\d+)', r.stdout)
        return 'entregue', n[1] if n else '', ''
    if r.returncode == 2:           # recusa definitiva (ex.: arquivo repetido neste canal)
        return 'recusada', '', r.stderr.strip()[-200:]
    raise live.ErroLive(f'o publicador não recebeu: {(r.stderr or r.stdout).strip()[-200:]}')


def entregar(con, m, log=print, enviar=None):
    fila = plano(con, m)
    if not m['entregar']:
        for c, k in fila:
            log(f"[simulado] {k} ← {c['titulo'][:70]}")
        return 0
    if enviar is None:
        from . import liberacao
        if not liberacao.quando(m['id']):
            raise live.ErroLive('parada: falta liberar no painel; nada foi entregue')
        if not aceita_corte():
            raise live.ErroLive('o yt-pub-x3 instalado ainda não aceita --corte; nada foi entregue')
        if x3_ainda_corta(m['entrada']['canal']):
            raise live.ErroLive(f"o yt-pub-x3 ainda corta as lives do {m['entrada']['canal']}; desligue lá antes de entregar por aqui")
        enviar = _enviar
    n, hoje, erros = 0, db.agora()[:10], []
    # O limite vale por tipo: o viral, que tem nota, não pode tomar todo dia a vaga do corte por assunto.
    por_canal = {(r[0], r[1]): r[2] for r in con.execute("""SELECT e.canal, c.tipo, COUNT(*) FROM entregas e JOIN cortes c ON c.id=e.corte_id
        WHERE c.maquina=? AND e.status='entregue' AND e.em LIKE ? GROUP BY 1,2""", (m['id'], hoje + '%'))}
    for c, k in fila:
        if por_canal.get((k, c['tipo']), 0) >= m['saida']['max_por_canal_dia']:
            continue                # o resto espera aqui; amanhã sai o de maior nota
        if not os.path.isfile(c['arquivo']):
            log(f"{k} ← {c['titulo'][:70]}: o arquivo do corte sumiu; corte a live de novo")
            continue                # não vira recusa: se o arquivo voltar, ele sai
        try:
            status, ref, motivo = enviar(c, k)
        except (live.ErroLive, OSError, subprocess.SubprocessError) as e:
            erros.append(f'{k}: {e}')
            log(f"{k} ← {c['titulo'][:70]}: não entregue, tento na próxima: {e}")
            if len(erros) >= 3:
                break               # três falhas: o problema é do publicador, não do corte
            continue
        con.execute('INSERT INTO entregas(corte_id,canal,status,ref,motivo,em) VALUES(?,?,?,?,?,?)', (c['id'], k, status, ref, motivo, db.agora()))
        log(f"{k} ← {c['titulo'][:70]}: {status} {ref or motivo}")
        if status == 'entregue':
            por_canal[k, c['tipo']] = por_canal.get((k, c['tipo']), 0) + 1
            n += 1
    if erros and not n:
        raise live.ErroLive(erros[0])
    return n
