#!/usr/bin/env python3
"""Montagem vertical dos virais da X4V. Veio do podcast-em-shorts (MIT, mesmo autor), com a manchete de revista daqui."""
import argparse
import importlib
import sys
from pathlib import Path


def parser():
    p = argparse.ArgumentParser(description='Montagem dos cortes virais da X4V.')
    p.add_argument('--raiz', default=str(Path(__file__).resolve().parent))
    subs = p.add_subparsers(dest='comando', required=True)
    modulos = {'checar-quadros': 'quadros', 'checar-conteudo': 'conteudo'}
    for nome in ('novo', 'transcrever', 'layout', 'render', 'checar-quadros', 'checar-conteudo'):
        s = subs.add_parser(nome)
        s.add_argument('--raiz', default=argparse.SUPPRESS)
        s.set_defaults(modulo=modulos.get(nome, nome))
        if nome != 'checar-quadros':
            s.add_argument('ep')
        if nome == 'novo':
            s.add_argument('--video', required=True)
            s.add_argument('--forcar', action='store_true')
        if nome == 'transcrever':
            s.add_argument('--de-json')
            s.add_argument('--modelo', default='large-v3')
            s.add_argument('--idioma', default='pt')
        if nome == 'layout':
            s.add_argument('--forcar', choices=['tela+camera', 'camera', 'tela'])
        if nome == 'render':
            s.add_argument('ids', nargs='*')
            s.add_argument('--todos', action='store_true')
        if nome == 'checar-quadros':
            s.add_argument('mp4')
            s.add_argument('--legendas')
            s.add_argument('--fps', type=float, default=2)
            s.add_argument('--salvar', metavar='ARQUIVO')
        if nome == 'checar-conteudo':
            s.add_argument('id')
        if nome in ('layout', 'checar-quadros', 'checar-conteudo'):
            s.add_argument('--json', action='store_true')
    return p


def main():
    a = parser().parse_args()
    try:
        return importlib.import_module('pes.' + a.modulo).rodar(a) or 0
    except (ValueError, OSError, KeyError, ImportError, RuntimeError) as exc:
        print('ERRO:', exc, file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
