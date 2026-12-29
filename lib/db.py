"""Banco próprio da máquina. O x3.db nunca é aberto daqui."""
import fcntl
import json
import os
import sqlite3
from datetime import datetime

from . import config

ESQUEMA = """
CREATE TABLE IF NOT EXISTS lives(maquina TEXT, video_id TEXT, titulo TEXT DEFAULT '', data_live TEXT DEFAULT '', status TEXT DEFAULT 'pendente',
  tentativas INTEGER DEFAULT 0, erro TEXT DEFAULT '', em TEXT DEFAULT '', PRIMARY KEY(maquina, video_id));
CREATE TABLE IF NOT EXISTS cortes(id INTEGER PRIMARY KEY, maquina TEXT, video_id TEXT, tipo TEXT, ini REAL, fim REAL, arquivo TEXT, titulo TEXT, descricao TEXT,
  tags TEXT DEFAULT '[]', nota INTEGER, notas TEXT DEFAULT '{}', motivo TEXT DEFAULT '', combina TEXT DEFAULT '', status TEXT DEFAULT 'pronto', em TEXT,
  UNIQUE(maquina, video_id, tipo, ini, fim));
CREATE TABLE IF NOT EXISTS entregas(corte_id INTEGER, canal TEXT, status TEXT, ref TEXT DEFAULT '', motivo TEXT DEFAULT '', em TEXT, PRIMARY KEY(corte_id, canal));
"""


def agora():
    return f'{datetime.now():%Y-%m-%d %H:%M:%S}'


def connect():
    os.makedirs(os.path.dirname(config.banco()), exist_ok=True)
    con = sqlite3.connect(config.banco(), timeout=30, isolation_level=None)
    con.row_factory = sqlite3.Row
    con.execute('PRAGMA journal_mode=WAL')
    con.executescript(ESQUEMA)
    return con


def travar():
    """Um corte por vez. Vale até fechar o arquivo devolvido. Ocupada: BlockingIOError."""
    os.makedirs(os.path.dirname(config.banco()), exist_ok=True)
    f = open(config.banco() + '.trava', 'w')
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        raise
    return f


def ja_saiu(con, maquina, vid, tipo, c):
    """Outro corte entregue pega mais da metade deste trecho? (live cortada de novo, com outra escolha da IA)"""
    for r in con.execute("""SELECT ini,fim FROM cortes WHERE maquina=? AND video_id=? AND tipo=? AND NOT (ini=? AND fim=?)
            AND EXISTS (SELECT 1 FROM entregas WHERE corte_id=cortes.id AND status='entregue')""", (maquina, vid, tipo, c['ini'], c['fim'])):
        if min(r['fim'], c['fim']) - max(r['ini'], c['ini']) > (c['fim'] - c['ini']) / 2:
            return True
    return False


def substituir(con, maquina, vid, tipo, novos):
    """Cortar a live de novo troca a escolha anterior; o que já foi entregue fica."""
    marcas = ','.join('?' * len(novos))
    return con.execute(f"""UPDATE cortes SET status='substituido' WHERE maquina=? AND video_id=? AND tipo=? AND status IN ('pronto','reprovado')
        AND id NOT IN ({marcas}) AND NOT EXISTS (SELECT 1 FROM entregas WHERE corte_id=cortes.id AND status='entregue')""", (maquina, vid, tipo, *novos)).rowcount


def descartar(con, ident, sim):
    """Tira (ou devolve) um corte que ainda não saiu. O arquivo fica no disco."""
    de, para = ('pronto', 'descartado') if sim else ('descartado', 'pronto')
    return con.execute("""UPDATE cortes SET status=? WHERE id=? AND status=? AND NOT EXISTS
        (SELECT 1 FROM entregas WHERE corte_id=cortes.id AND status='entregue')""", (para, ident, de)).rowcount == 1


def add_corte(con, maquina, video_id, tipo, c):
    con.execute("""INSERT INTO cortes(maquina,video_id,tipo,ini,fim,arquivo,titulo,descricao,tags,nota,notas,motivo,status,combina,em) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,'',?)
      ON CONFLICT(maquina,video_id,tipo,ini,fim) DO UPDATE SET arquivo=excluded.arquivo,titulo=excluded.titulo,descricao=excluded.descricao,tags=excluded.tags,
      nota=excluded.nota,notas=excluded.notas,motivo=excluded.motivo,status=CASE WHEN cortes.status='descartado' THEN 'descartado' ELSE excluded.status END""",
                (maquina, video_id, tipo, c['ini'], c['fim'], c.get('arquivo', ''), c['titulo'], c['descricao'], json.dumps(c.get('tags') or [], ensure_ascii=False),
                 c.get('nota'), json.dumps(c.get('notas') or {}, ensure_ascii=False), c.get('motivo', ''), c.get('status', 'pronto'), agora()))
    return con.execute('SELECT id FROM cortes WHERE maquina=? AND video_id=? AND tipo=? AND ini=? AND fim=?', (maquina, video_id, tipo, c['ini'], c['fim'])).fetchone()[0]
