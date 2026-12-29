"""Caminhos (trocáveis por ambiente, para os testes) e a ficha de cada máquina."""
import fcntl
import glob
import json
import os
import re
import tempfile

import yaml

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJETOS = os.path.join(os.path.expanduser('~'), 'projetos')
TIPOS, IAS = ('assunto', 'viral', 'ambos'), ('normal', 'melhor')
PAINEL = {'corte': ('tipo', 'ia', 'virais_por_live', 'nota_minima'), 'saida': ('por_assunto', 'escolhidos')}


def _p(env, padrao):
    return os.path.expanduser(os.environ.get(env) or padrao)


def banco():
    return _p('CORTES_DB', os.path.join(RAIZ, 'dados', 'cortes.db'))


def maquinas_dir():
    return _p('CORTES_MAQUINAS', os.path.join(RAIZ, 'maquinas'))


def x3():
    return _p('CORTES_X3', os.path.join(PROJETOS, 'yt-pub-x3'))


def pes():
    return _p('CORTES_PES', os.path.join(PROJETOS, 'podcast-em-shorts'))


def inemavox():
    return _p('INEMAVOX_DIR', os.path.join(PROJETOS, 'inemavox'))


def login_dir(canal):
    return os.path.join(_p('X3_LOGIN_DIR', '~/.config/yt-pub-x3/youtube'), canal)


class FichaInvalida(ValueError):
    pass


def normaliza(ident, d):
    d = d or {}
    e, c, s = d.get('entrada') or {}, d.get('corte') or {}, d.get('saida') or {}
    m = {'id': ident, 'nome': str(d.get('nome') or ident),
         'entrada': {'canal': str(e.get('canal') or ''), 'youtube_id': str(e.get('youtube_id') or ''),
                     'pasta': os.path.expanduser(str(e.get('pasta') or ''))},
         'corte': {'tipo': c.get('tipo', 'assunto'), 'ia': c.get('ia', 'normal'), 'virais_por_live': c.get('virais_por_live', 6),
                   'nota_minima': c.get('nota_minima', 70)},
         'saida': {'por_assunto': s.get('por_assunto', False),
                   'escolhidos': s.get('escolhidos') or [], 'max_por_canal_dia': s.get('max_por_canal_dia', 1),
                   'canais': {str(k): str(v or '') for k, v in (s.get('canais') or {}).items()}},
         'entregar': d.get('entregar', False), 'max_por_dia': d.get('max_por_dia', 1)}
    if not re.fullmatch(r'[a-z0-9-]+', ident):
        raise FichaInvalida(f'nome de máquina inválido: {ident}')
    if not m['entrada']['canal'] or not m['entrada']['pasta']:
        raise FichaInvalida(f'{ident}: faltam entrada.canal e entrada.pasta')
    if m['corte']['tipo'] not in TIPOS or m['corte']['ia'] not in IAS:
        raise FichaInvalida(f'{ident}: tipo deve ser assunto, viral ou ambos; ia deve ser normal ou melhor')
    for k, v in (('por_assunto', m['saida']['por_assunto']), ('entregar', m['entregar'])):
        if not isinstance(v, bool):
            raise FichaInvalida(f'{ident}: {k} deve ser true ou false')
    fora = m['saida']['escolhidos']
    if not isinstance(fora, list) or not all(isinstance(x, str) and (x in m['saida']['canais'] or x == m['entrada']['canal']) for x in fora):
        raise FichaInvalida(f'{ident}: escolhidos só pode ter canais da lista')
    for k, v, lo, hi in (('virais_por_live', m['corte']['virais_por_live'], 1, 20), ('nota_minima', m['corte']['nota_minima'], 0, 100),
                         ('max_por_canal_dia', m['saida']['max_por_canal_dia'], 0, 50), ('max_por_dia', m['max_por_dia'], 0, 20)):
        if type(v) is not int or not lo <= v <= hi:
            raise FichaInvalida(f'{ident}: {k} deve ser um número de {lo} a {hi}')
    return m


def caminho(ident):
    return os.path.join(maquinas_dir(), ident + '.yaml')


def _escolhas(ident):
    return os.path.join(maquinas_dir(), ident + '.painel.json')


def _ler(ident):
    """Ficha + o que foi escolhido no painel. O painel só manda em corte e saída."""
    with open(caminho(ident), encoding='utf-8') as f:
        d = yaml.safe_load(f) or {}
    try:
        with open(_escolhas(ident), encoding='utf-8') as f:
            e = json.load(f)
    except FileNotFoundError:
        return d, {}
    for secao, pode in PAINEL.items():
        d[secao] = {**(d.get(secao) or {}), **{k: v for k, v in (e.get(secao) or {}).items() if k in pode}}
    # Canal que saiu da ficha não pode travar a máquina por estar escolhido no painel.
    s = d['saida']
    s['escolhidos'] = [c for c in s.get('escolhidos') or [] if c in (s.get('canais') or {}) or c == (d.get('entrada') or {}).get('canal')]
    return d, e


def carregar():
    out = {}
    for p in sorted(glob.glob(os.path.join(maquinas_dir(), '*.yaml'))):
        i = os.path.splitext(os.path.basename(p))[0]
        if not i.startswith('_'):
            out[i] = normaliza(i, _ler(i)[0])
    return out


def mudar(ident, corte=None, saida=None):
    """Guarda a escolha do painel num arquivo próprio. A ficha não é reescrita: o painel não tem como ligar a entrega."""
    with open(os.path.join(maquinas_dir(), '.trava'), 'w') as trava:
        fcntl.flock(trava, fcntl.LOCK_EX)       # dois cliques seguidos não apagam um ao outro
        d, e = _ler(ident)
        d['saida'] = d.get('saida') or {}
        for secao, novo in (('corte', corte), ('saida', saida)):
            for k, v in (novo or {}).items():
                if secao == 'saida' and k in ('marcar', 'desmarcar'):     # um canal por vez, sobre a lista de agora
                    lista = [c for c in d['saida'].get('escolhidos') or [] if c != v]
                    if k == 'desmarcar' and v not in (d['saida'].get('escolhidos') or []):
                        raise FichaInvalida(f'{v} não está escolhido')
                    k, v = 'escolhidos', lista + ([v] if k == 'marcar' else [])
                if k not in PAINEL[secao]:
                    raise FichaInvalida(f'campo não pode ser trocado aqui: {k}')
                d[secao] = {**(d.get(secao) or {}), k: v}
                e[secao] = {**(e.get(secao) or {}), k: v}
        m = normaliza(ident, d)
        fd, tmp = tempfile.mkstemp(dir=maquinas_dir(), prefix='.painel-')
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(e, f, ensure_ascii=False, indent=1)
        os.replace(tmp, _escolhas(ident))
    return m
