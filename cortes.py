#!/usr/bin/env python3
"""Máquina de cortes: corta a live por assunto (longo, 16:9) ou em virais bem curtos (9:16) e diz para qual canal vai cada corte."""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import VERSION, config, db, entrega, ia, liberacao, live, regra, trabalho  # noqa: E402


def maquina(nome, a=None):
    ms = config.carregar()
    if nome not in ms:
        sys.exit(f"máquina {nome} não existe. Tenho: {', '.join(ms) or 'nenhuma (copie maquinas/_exemplo.yaml)'}")
    m = ms[nome]
    for k in ('tipo', 'ia'):
        if a is not None and getattr(a, k, None):
            m['corte'][k] = getattr(a, k)
    return m


def travar():
    try:
        return db.travar()
    except BlockingIOError:
        sys.exit('já existe um corte em andamento')


def status(con):
    for i, m in config.carregar().items():
        n = {r[0]: r[1] for r in con.execute('SELECT status, COUNT(*) FROM lives WHERE maquina=? GROUP BY 1', (i,))}
        c = {r[0]: r[1] for r in con.execute('SELECT status, COUNT(*) FROM cortes WHERE maquina=? GROUP BY 1', (i,))}
        print(f"{i} · {m['nome']} · origem {m['entrada']['canal']} · corte {m['corte']['tipo']} · IA {m['corte']['ia']} · entrega {'desligada: só ensaio à mão' if not m['entregar'] else 'ligada desde ' + liberacao.quando(i) if liberacao.quando(i) else 'ligada, PARADA até liberar no painel'}")
        print(f"  {regra.explica(m['saida'], m['entrada']['canal'])}")
        print(f"  lives {n or '-'} · cortes {c or '-'} · a entregar {len(entrega.plano(con, m))}")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('status', help='situação de cada máquina')
    sub.add_parser('ia', help='mostra o modelo que cada etapa usa agora')
    for nome, ajuda in (('sincronizar', 'procura lives novas'), ('comecar', 'marca as lives que já existem como vistas'), ('combinar', 'refaz a escolha de canal que falhou'),
                        ('plano', 'mostra para onde iria cada corte, sem entregar'), ('entregar', 'entrega ao publicador (se a ficha permitir)'), ('rodar', 'a rodada completa, para o timer')):
        sub.add_parser(nome, help=ajuda).add_argument('maquina')
    c = sub.add_parser('cortar', help='corta uma live agora; não entrega')
    c.add_argument('maquina')
    c.add_argument('live', help='código do vídeo no YouTube')
    c.add_argument('--tipo', choices=config.TIPOS)
    c.add_argument('--ia', choices=config.IAS)
    p = sub.add_parser('painel', help='abre o painel neste computador')
    p.add_argument('--porta', type=int, default=8241)
    a = ap.parse_args()
    if a.cmd == 'ia':
        for e in ('assunto_normal', 'assunto_melhor', 'viral_normal', 'viral_melhor', 'canal'):
            x = ia.etapa(e)
            print(f"{e}: {x['motor']} · {x['modelo']} · esforço {x['esforco'] or 'padrão'}")
        return 0
    if a.cmd == 'painel':
        from painel import server
        return server.abrir(a.porta)
    con = db.connect()
    if a.cmd == 'status':
        return status(con)
    m = maquina(a.maquina, a)
    if a.cmd == 'plano':
        for x, k in entrega.plano(con, m):
            print(f"{k} ← {x['titulo']}" + (f" (nota {x['nota']})" if x['nota'] is not None else ''))
        return 0
    trava = travar()  # noqa: F841 — vale até o processo terminar
    if a.cmd == 'sincronizar':
        print(trabalho.sincronizar(con, m), 'live(s) nova(s)')
    elif a.cmd == 'comecar':
        print(trabalho.comecar_de_agora(con, m), 'live(s) marcadas como vistas')
    elif a.cmd == 'combinar':
        print(trabalho.combinar(con, m), 'corte(s) combinados')
    elif a.cmd == 'entregar':
        print(entrega.entregar(con, m), 'entregue(s)')
    elif a.cmd == 'cortar':
        b, r = trabalho.cortar(con, m, a.live, lambda t: print(t, flush=True))
        print(f'{b} pronto(s), {r} reprovado(s)')
    elif a.cmd == 'rodar':
        return 1 if trabalho.rodar(con, m, lambda t: print(t, flush=True)) else 0
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (config.FichaInvalida, ia.ErroIA, live.ErroLive) as e:
        sys.exit(f'erro: {e}')
