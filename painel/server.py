"""Painel só deste computador (127.0.0.1). Troca a regra e o tipo de corte; não reescreve a ficha nem roda corte; o botão Liberar solta a rodada da madrugada."""
import json
import mimetypes
import os
import re
import sqlite3
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from lib import VERSION, config, db, entrega, liberacao, live, regra

HTML = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'index.html')


def _x3_corta(m):
    try:
        return entrega.x3_ainda_corta(m['entrada']['canal'])
    except live.ErroLive:
        return False


def _redes(m):
    try:
        return entrega.redes(m['entrada']['canal'])
    except live.ErroLive:
        return []


def liberar(ident):
    """O clique do dono. Devolve (código, corpo)."""
    m = config.carregar().get(ident)
    if not m:
        return 404, {'erro': 'máquina não existe'}
    try:
        trava = db.travar()
    except BlockingIOError:
        return 409, {'erro': 'há um corte em andamento; tente quando ele acabar'}
    con = db.connect()
    try:
        return 200, {'ok': True, 'repetidos': liberacao.liberar(con, m)}
    except (live.ErroLive, OSError, ValueError, subprocess.SubprocessError, sqlite3.Error) as e:
        return 409, {'erro': f'continua parada: {e}'}
    finally:
        con.close()
        trava.close()


def numeros(con, m, sit):
    """O topo do painel: o que já foi feito, o que tem agora e o que já está publicado."""
    lives = dict(con.execute("SELECT status,COUNT(*) FROM lives WHERE maquina=? GROUP BY 1", (m['id'],)).fetchall())
    # O clique em Liberar marca as lives do ensaio como 'anterior'; elas foram cortadas aqui do mesmo jeito.
    cortadas = con.execute("""SELECT COUNT(*) FROM (SELECT video_id FROM lives WHERE maquina=? AND status IN ('cortada','sem_cortes')
        UNION SELECT video_id FROM cortes WHERE maquina=? AND status!='substituido')""", (m['id'], m['id'])).fetchone()[0]
    cortes = dict(con.execute("""SELECT CASE WHEN EXISTS (SELECT 1 FROM entregas WHERE corte_id=cortes.id AND status='entregue') THEN 'entregue' ELSE status END, COUNT(*)
        FROM cortes WHERE maquina=? AND status!='substituido' GROUP BY 1""", (m['id'],)).fetchall())
    yt = [i.get('youtube', {}).get('status') for i in (sit.get('itens') or {}).values()]
    return {'lives_cortadas': cortadas, 'lives_esperando': lives.get('pendente', 0) + lives.get('cortando', 0), 'lives_erro': lives.get('erro', 0),
            'cortes_feitos': sum(cortes.values()), 'prontos': cortes.get('pronto', 0), 'descartados': cortes.get('descartado', 0), 'reprovados': cortes.get('reprovado', 0),
            'entregues': cortes.get('entregue', 0), 'publicados': yt.count('feito') if sit else None, 'na_fila': sum(yt.count(s) for s in ('aguardando', 'enviando', 'pausado')) if sit else None, 'x3': sit.get('canal')}


def estado(con):
    out = []
    for i, m in config.carregar().items():
        cortes, sit = [], entrega.situacao(con, m)
        for c in con.execute("SELECT * FROM cortes WHERE maquina=? AND status!='substituido' ORDER BY video_id DESC, nota IS NULL, nota DESC, id LIMIT 2000", (i,)):
            comb = json.loads(c['combina'] or '[]')
            cortes.append({**{k: c[k] for k in ('id', 'video_id', 'tipo', 'ini', 'fim', 'titulo', 'descricao', 'nota', 'motivo', 'status')},
                           'notas': json.loads(c['notas']), 'combina': comb, 'espera': regra.espera_assunto(m['saida'], m['entrada']['canal'], c['combina']),
                           'destino': regra.destino(m['saida'], m['entrada']['canal'], comb, c['id']),
                           'entregas': [{**dict(e), 'x3': (sit.get('itens') or {}).get(e['ref'])} for e in con.execute('SELECT canal,status,motivo,ref FROM entregas WHERE corte_id=?', (c['id'],))]})
        lives = [dict(l) for l in con.execute("SELECT video_id,titulo,data_live,status,erro FROM lives WHERE maquina=? AND status!='anterior' ORDER BY em DESC LIMIT 30", (i,))]
        out.append({**m, 'numeros': numeros(con, m, sit), 'liberada': liberacao.quando(i), 'x3_corta': _x3_corta(m), 'redes': _redes(m), 'frase': regra.explica(m['saida'], m['entrada']['canal']), 'cortes': cortes, 'lives': lives, 'a_entregar': len(entrega.plano(con, m))})
    return {'versao': VERSION, 'agora': db.agora(), 'maquinas': out}


def lista(con, m):
    """Os cortes que o publicador já tinha, para a lista. O caminho do arquivo não sai daqui: o vídeo é pedido pelo número."""
    r = entrega.do_publicador(m)
    nomes = {l['video_id']: {'titulo': l['titulo'], 'data': l['data_live']} for l in con.execute("SELECT video_id,titulo,data_live FROM lives WHERE maquina=? AND titulo!=''", (m['id'],))}
    lives = {v: {'titulo': l['titulo'] if len(l['titulo']) > 8 else nomes.get(v, {}).get('titulo', ''), 'data': l['data']} for v, l in r.get('lives', {}).items()}
    return {'respondeu': bool(r), 'cortes': [{k: v for k, v in c.items() if k != 'arquivo'} for c in r.get('cortes', [])], 'lives': {**nomes, **lives}}


class Painel(BaseHTTPRequestHandler):
    server_version = 'cortes'

    def log_message(self, *a):
        pass

    def _cab(self, codigo, tipo, tam, **extra):
        self.send_response(codigo)
        for k, v in {'Content-Type': tipo, 'Content-Length': str(tam), 'X-Content-Type-Options': 'nosniff', **extra}.items():
            self.send_header(k, v)
        self.end_headers()

    def _json(self, codigo, d):
        b = json.dumps(d, ensure_ascii=False).encode()
        self._cab(codigo, 'application/json; charset=utf-8', len(b), **{'Cache-Control': 'no-store'})
        self.wfile.write(b)

    def _host(self):
        return (self.headers.get('Host') or '').split(':')[0] in ('127.0.0.1', 'localhost')

    def _arquivo(self, p):
        """Vídeo com suporte a pedaços, para o navegador poder avançar."""
        tam = os.path.getsize(p)
        m = re.fullmatch(r'bytes=(\d*)-(\d*)', self.headers.get('Range') or '')
        a, b = 0, tam - 1
        if m and (m[1] or m[2]):
            a, b = (int(m[1]), min(int(m[2] or tam - 1), tam - 1)) if m[1] else (max(0, tam - int(m[2])), tam - 1)
            if a > b:
                return self._cab(416, 'text/plain', 0, **{'Content-Range': f'bytes */{tam}'})
        self._cab(206 if m else 200, mimetypes.guess_type(p)[0] or 'video/mp4', b - a + 1, **{'Accept-Ranges': 'bytes', **({'Content-Range': f'bytes {a}-{b}/{tam}'} if m else {})})
        with open(p, 'rb') as f:
            f.seek(a)
            falta = b - a + 1
            while falta > 0:
                x = f.read(min(262144, falta))
                if not x:
                    break
                try:
                    self.wfile.write(x)
                except (BrokenPipeError, ConnectionResetError):
                    return
                falta -= len(x)

    def do_GET(self):
        if not self._host():
            return self._json(403, {'erro': 'só neste computador'})
        if self.path in ('/', '/index.html'):
            with open(HTML, 'rb') as f:
                b = f.read()
            self._cab(200, 'text/html; charset=utf-8', len(b), **{'Content-Security-Policy': "default-src 'self' 'unsafe-inline'"})
            return self.wfile.write(b)
        if self.path == '/api/icone':       # sob /api/ para passar também quando o painel é aberto por outro endereço
            return self._arquivo(os.path.join(os.path.dirname(HTML), 'icone.png'))
        con = db.connect()
        try:
            if self.path == '/api/estado':
                return self._json(200, estado(con))
            p = re.fullmatch(r'/api/publicador/([a-z0-9-]+)(?:/(\d{1,9}))?', self.path)
            if p:
                m = config.carregar().get(p[1])
                if m and not p[2]:
                    return self._json(200, lista(con, m))
                c = next((c for c in entrega.do_publicador(m).get('cortes', []) if c['item'] == int(p[2])), None) if m else None     # só arquivo que está na lista dele
                v = entrega.video_ok(c['arquivo']) if c else ''
                return self._arquivo(v) if v else self._json(404, {'erro': 'não achei'})
            m = re.fullmatch(r'/api/video/(\d{1,9})', self.path)
            if m:
                r = con.execute('SELECT arquivo FROM cortes WHERE id=?', (int(m[1]),)).fetchone()     # o caminho vem só do banco
                if r and r[0] and os.path.isfile(r[0]):
                    return self._arquivo(r[0])
            return self._json(404, {'erro': 'não achei'})
        except config.FichaInvalida as e:
            return self._json(500, {'erro': str(e)})
        finally:
            con.close()

    def do_POST(self):
        # O cabeçalho próprio impede que outra página aberta no navegador mude a regra.
        if not self._host() or self.headers.get('X-Cortes') != '1':
            return self._json(403, {'erro': 'pedido recusado'})
        lib = re.fullmatch(r'/api/maquina/([a-z0-9-]+)/liberar', self.path)
        if lib:
            return self._json(*liberar(lib[1]))
        c = re.fullmatch(r'/api/corte/(\d{1,9})/(descartar|voltar)', self.path)
        if c:
            con = db.connect()
            try:
                ok = db.descartar(con, int(c[1]), c[2] == 'descartar')
            finally:
                con.close()
            return self._json(200 if ok else 409, {'ok': True} if ok else {'erro': 'esse corte já mudou ou já saiu'})
        m = re.fullmatch(r'/api/maquina/([a-z0-9-]+)', self.path)
        try:
            tam = int(self.headers.get('Content-Length') or 0)
            if not m or m[1] not in config.carregar() or tam > 20000:
                return self._json(404, {'erro': 'máquina não existe'})
            d = json.loads(self.rfile.read(tam))
            if not isinstance(d, dict) or set(d) - {'corte', 'saida'}:
                raise config.FichaInvalida('só dá para trocar o corte e a saída')
            config.mudar(m[1], d.get('corte'), d.get('saida'))
            return self._json(200, {'ok': True})
        except (config.FichaInvalida, ValueError, AttributeError, TypeError) as e:
            return self._json(400, {'erro': str(e)})


def abrir(porta):
    s = ThreadingHTTPServer(('127.0.0.1', porta), Painel)
    print(f'Painel em http://localhost:{porta}', flush=True)
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        return 0


if __name__ == '__main__':
    sys.exit('use: ./cortes.py painel')
