"""Sem IA, sem rede, sem GPU e sem publicar: tudo isso é trocado por dublê."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from unittest import mock

import yaml

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lib import assunto, canal, config, db, entrega, ia, liberacao, live, regra, trabalho, viral  # noqa: E402
from painel import server  # noqa: E402

CANAIS = {'a': 'gestor', 'b': 'robótica', 'c': 'família'}


class Regra(unittest.TestCase):
    """Nei, 29/12/2026: "destino tem ser os escolhidos, nao pode repetir o mesmo video em varios"."""
    def d(self, escolhidos, por_assunto=False, combina=(), n=0):
        return regra.destino({'escolhidos': escolhidos, 'por_assunto': por_assunto}, 'o', combina, n)

    def test_sem_escolha_sai_no_canal_da_live(self):
        self.assertEqual([self.d([]), self.d([], True, ['a']), self.d(['o'], True), regra.destino({}, 'o', ['a'])], ['o'] * 4)

    def test_reparte_entre_os_escolhidos(self):
        self.assertEqual([self.d(['a', 'c'], n=n) for n in (1, 2, 3, 4)], ['c', 'a', 'c', 'a'])
        self.assertEqual(self.d(['b'], n=7), 'b')

    def test_o_assunto_so_escolhe_entre_os_escolhidos(self):
        self.assertEqual(self.d(['a', 'c'], True, ['b', 'c', 'a']), 'c')
        self.assertEqual(self.d(['a', 'c'], True, ['b', 'o']), '')      # nenhum combina: espera, não cai em canal fora da escolha
        self.assertEqual(self.d(['a', 'o'], True, ['o']), 'o')


class Escolha(unittest.TestCase):
    segs = [{'ini': i * 10.0, 'fim': i * 10.0 + 9, 'texto': f'fala {i}'} for i in range(60)]

    def v(self, de, ate, n=80, **k):
        return {'de': de, 'ate': ate, 'tela': f't{de}', 'titulo': f'T{de}', 'descricao': 'd', 'tags': ['x'], 'gancho': n, 'fluxo': n, 'valor': n, 'interesse': n, 'motivo': 'm', **k}

    def test_viral_fica_curto_sem_sobrepor_e_pela_nota(self):
        bons, fora = viral.validar([self.v(0, 2, 72), self.v(2, 4, 90), self.v(10, 30, 99), self.v(40, 41, 60), self.v(50, 52, 75), self.v(58, 99), self.v(5, 7, tela=' ')], self.segs, 70)
        self.assertEqual([b['nota'] for b in bons], [90, 75])
        self.assertTrue(all(viral.MIN <= b['fim'] - b['ini'] <= viral.MAX for b in bons))
        self.assertEqual(len(fora), 5)
        self.assertEqual(len(viral.validar([self.v(i * 5, i * 5 + 2) for i in range(8)], self.segs, 0, 3)[0]), 3)
        self.assertEqual(viral.validar('lixo', self.segs), ([], []))

    def test_corte_fecha_a_frase(self):
        w = [{'word': p, 'start': i, 'end': i + .8} for i, p in enumerate('fim. Você perde dinheiro todo dia aqui. Outra coisa'.split())]
        self.assertEqual(viral.limites(w, 1.2, 4.5), (1, 6))
        self.assertEqual(viral.limites(w, 2.4, 4.5), (1, 6))        # o tempo caiu depois do começo da frase
        with self.assertRaises(ValueError):
            viral.limites(w, 50, 60)

    def test_nome_errado_do_whisper(self):
        w = viral.corrigir([{'word': 'Enema,', 'start': 0, 'end': 1}, {'word': 'cloud', 'start': 1, 'end': 2}], {'enema': 'INEMA'})
        self.assertEqual([x['word'] for x in w], ['INEMA,', 'cloud'])
        w = viral.corrigir([{'word': 'sexta', 'start': 0, 'end': 1}, {'word': '-feira,', 'start': 1, 'end': 2}], {})
        self.assertEqual([(x['word'], x['end']) for x in w], [('sexta-feira,', 2)])

    def test_assunto_passa_de_uma_hora_e_nao_sobrepoe(self):
        t = lambda i, f, n='T': {'start': i, 'end': f, 'title': n, 'description': 'd', 'tags': []}
        bons, fora = assunto.validar([t('66:20', '69:00'), t('1:10:00', '1:13:00'), t('67:00', '70:00'), t('01:00', '01:30'), t('02:00', '20:00'), {'start': 'x'}], 6000)
        self.assertEqual([(b['ini'], b['fim']) for b in bons], [(3980, 4140), (4200, 4380)])
        self.assertEqual(len(fora), 4)


class Base(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        d = self.t.name
        os.makedirs(d + '/maquinas')
        e = mock.patch.dict(os.environ, {'CORTES_DB': d + '/c.db', 'CORTES_MAQUINAS': d + '/maquinas', 'CORTES_X3': d + '/x3'})
        e.start(); self.addCleanup(e.stop)
        self.ficha = {'entrada': {'canal': 'o', 'youtube_id': 'UC1', 'pasta': d + '/lives'}, 'saida': {'canais': CANAIS}, 'entregar': False}
        self.gravar()
        self.con = db.connect(); self.addCleanup(self.con.close)

    def gravar(self, **k):
        self.ficha.update(k)
        with open(self.t.name + '/maquinas/m.yaml', 'w') as f:
            yaml.safe_dump(self.ficha, f)

    def m(self):
        return config.carregar()['m']

    def solta(self):
        with open(self.t.name + '/maquinas/m.liberada.json', 'w') as f:
            json.dump({'em': '2026-12-29 10:00:00'}, f)

    def x3(self, corta=True):
        """Publicador de mentira: aceita corte, passa e devolve o corte do canal e anota o que ouviu."""
        d = config.x3(); os.makedirs(d + '/canais', exist_ok=True)
        with open(d + '/canais/o.yaml', 'w') as f:
            yaml.safe_dump({'cortes': {'ligado': corta}}, f)
        with open(d + '/yt-pub-x3', 'w') as f:
            f.write(f"""#!/bin/sh
echo "$@" >> {d}/ouviu
case "$1 $3" in
"enviar-arquivo "*) echo "uso: --corte";;
"passar-cortes --voltar") echo 'cortes: {{ligado: true}}' > {d}/canais/o.yaml;;
"passar-cortes "*) [ -f {d}/ocupado ] && {{ echo ocupado >&2; exit 3; }}; echo 'cortes: {{ligado: false}}' > {d}/canais/o.yaml; [ -f {d}/morre ] && exit 9; echo '{{"pendentes": ["FALTAVA1"], "feitas": ["JACORTOU", "VIDEO01"]}}';;
esac
""")
        os.chmod(d + '/yt-pub-x3', 0o755)

    def ouviu(self):
        with open(config.x3() + '/ouviu') as f:
            return f.read()

    def corte(self, n, nota=None, combina=None, status='pronto'):
        i = db.add_corte(self.con, 'm', 'VIDEO01', 'viral', {'ini': n, 'fim': n + 30, 'arquivo': __file__, 'titulo': f'T{n}', 'descricao': 'd', 'nota': nota, 'status': status})
        self.con.execute('UPDATE cortes SET combina=? WHERE id=?', ('' if combina is None else json.dumps(combina), i))
        return i


class Ficha(Base):
    def test_nasce_no_padrao_e_desligada(self):
        self.gravar(saida=None)
        m = self.m()
        self.assertEqual((m['corte']['tipo'], m['corte']['ia'], m['saida']['escolhidos'], m['saida']['por_assunto'], m['entregar']), ('assunto', 'normal', [], False, False))
        with open(os.path.join(config.RAIZ, 'maquinas/_exemplo.yaml')) as f:
            ex = config.normaliza('exemplo', yaml.safe_load(f))
        self.assertEqual((ex['saida']['escolhidos'], ex['saida']['por_assunto'], ex['entregar'], ex['corte']['tipo']), ([], False, False, 'assunto'))

    def test_recusa_valor_errado(self):
        for k in ({'corte': {'tipo': 'x'}}, {'corte': {'ia': 'gpt'}}, {'entregar': 'sim'}, {'saida': {'por_assunto': 1}}, {'max_por_dia': 99}, {'saida': {'canais': {}, 'escolhidos': ['z']}}):
            with self.assertRaises(config.FichaInvalida):
                config.normaliza('m', {**self.ficha, **k})

    def test_painel_nao_liga_a_entrega(self):
        config.mudar('m', {'tipo': 'viral'}, {'por_assunto': True})
        self.assertEqual((self.m()['corte']['tipo'], self.m()['saida']['por_assunto'], self.m()['saida']['canais']), ('viral', True, CANAIS))
        for corpo in (({'entregar': True}, None), (None, {'entregar': True}), (None, {'canais': {}})):
            with self.assertRaises(config.FichaInvalida):
                config.mudar('m', *corpo)
        self.assertFalse(self.m()['entregar'])


class Entrega(Base):
    def test_desligada_so_mostra(self):
        self.corte(1); ditos = []
        self.assertEqual(entrega.entregar(self.con, self.m(), ditos.append, lambda *a: self.fail('entregou')), 0)
        self.assertIn('[simulado] o', ditos[0])
        self.assertEqual(self.con.execute('SELECT COUNT(*) FROM entregas').fetchone()[0], 0)

    def test_ligada_sai_o_melhor_uma_vez_e_respeita_o_limite(self):
        self.gravar(entregar=True, saida={'canais': CANAIS, 'max_por_canal_dia': 2})
        for n, nota in ((1, 70), (2, 95), (3, 80), (4, None)):
            self.corte(n, nota)
        self.corte(9, 99, status='reprovado')
        saiu = []
        fake = lambda c, k: (saiu.append((c['titulo'], k)), ('entregue', '7', ''))[1]
        self.assertEqual(entrega.entregar(self.con, self.m(), lambda t: None, fake), 2)
        self.assertEqual(saiu, [('T2', 'o'), ('T3', 'o')])
        self.assertEqual(entrega.entregar(self.con, self.m(), lambda t: None, fake), 0)
        self.assertEqual(len(entrega.plano(self.con, self.m())), 2)

    def test_mudar_a_regra_vale_para_o_que_nao_saiu(self):
        self.corte(1, 80, ['b'])
        self.assertEqual([k for _, k in entrega.plano(self.con, self.m())], ['o'])
        config.mudar('m', saida={'por_assunto': True, 'escolhidos': ['b', 'c']})
        self.assertEqual([k for _, k in entrega.plano(self.con, self.m())], ['b'])

    def test_mesmo_video_nunca_sai_em_dois_canais(self):
        self.gravar(entregar=True, saida={'canais': CANAIS, 'escolhidos': ['a', 'b', 'c'], 'max_por_canal_dia': 9})
        for n in range(6):
            self.corte(n, 80)
        saiu = []
        fake = lambda c, k: (saiu.append((c['id'], k)), ('entregue', '1', ''))[1]
        entrega.entregar(self.con, self.m(), lambda t: None, fake)
        self.assertEqual((len(saiu), sorted(k for _, k in saiu)), (6, ['a', 'a', 'b', 'b', 'c', 'c']))
        for novos in (['c'], ['o', 'b'], []):       # trocar os destinos não manda de novo
            config.mudar('m', saida={'escolhidos': novos})
            self.assertEqual(entrega.entregar(self.con, self.m(), lambda t: None, fake), 0)

    def test_publicador_sem_corte_nao_recebe_nada(self):
        self.gravar(entregar=True); self.corte(1); self.solta()
        os.makedirs(config.x3() + '/canais')
        with open(config.x3() + '/yt-pub-x3', 'w') as f:
            f.write('#!/bin/sh\necho "uso: enviar-arquivo --canal"\n')
        os.chmod(config.x3() + '/yt-pub-x3', 0o755)
        with self.assertRaises(live.ErroLive):
            entrega.entregar(self.con, self.m(), lambda t: None)
        self.assertEqual(self.con.execute('SELECT COUNT(*) FROM entregas').fetchone()[0], 0)


@unittest.skipUnless(os.environ.get('TESTE_X3'), 'TESTE_X3=<pasta de um yt-pub-x3 com --corte> liga a conferência com o publicador, em simulação e com banco vazio')
class ComPublicador(Base):
    def test_corte_chega_como_corte_no_canal_certo(self):
        d, x3 = self.t.name, os.environ['TESTE_X3']
        for n in ('entrada', 'acervo', 'recusados', 'canais'):
            os.makedirs(f'{d}/x3/{n}')
        for c in ('o', 'b'):
            with open(f'{d}/x3/canais/{c}.yaml', 'w') as f:
                yaml.safe_dump({'destino_nome': c, 'ativo': True, 'clipes': {'horarios': ['06:15'], 'so_cortes': ['06:15']}}, f)
        subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc=s=1920x1080:d=1', '-pix_fmt', 'yuv420p', d + '/v.mp4'], check=True, timeout=60)
        self.gravar(entregar=True, saida={'canais': CANAIS, 'por_assunto': True, 'escolhidos': ['b', 'c']}); self.solta()
        i = self.corte(1, 84, ['b']); self.con.execute('UPDATE cortes SET arquivo=? WHERE id=?', (d + '/v.mp4', i))
        with mock.patch.dict(os.environ, {'CORTES_X3': x3, 'X3_DB': d + '/x3/x3.db', 'X3_CANAIS': d + '/x3/canais', 'X3_ENTRADA': d + '/x3/entrada', 'X3_ACERVO': d + '/x3/acervo',
                                          'X3_RECUSADOS': d + '/x3/recusados', 'X3_HISTORICO_YTPUBX': d + '/x3/h.jsonl', 'X3_PUBLICAR': '0'}):
            self.assertEqual(entrega.entregar(self.con, self.m(), lambda t: None), 1)
            self.assertEqual(entrega.entregar(self.con, self.m(), lambda t: None), 0)
        import sqlite3
        x = sqlite3.connect(d + '/x3/x3.db')
        self.assertEqual(x.execute('SELECT canal,tipo,origem FROM itens').fetchall(), [('b', 'clip', 'live:VIDEO01')])
        self.assertEqual(x.execute("SELECT status FROM entregas WHERE destino='youtube'").fetchall(), [('aguardando',)])
        x.close()


    def test_a_troca_com_o_comando_de_verdade(self):
        d, x3 = self.t.name, os.environ['TESTE_X3']
        os.makedirs(d + '/x3/canais')
        with open(d + '/x3/canais/o.yaml', 'w') as f:
            yaml.safe_dump({'ativo': True, 'lives_dir': d + '/x3/lives', 'cortes': {'ligado': True, 'horarios': ['01:35']}}, f)
        self.gravar(entregar=True)
        with mock.patch.dict(os.environ, {'CORTES_X3': x3, 'X3_DB': d + '/x3/x3.db', 'X3_CANAIS': d + '/x3/canais', 'X3_ACERVO': d + '/x3/acervo', 'X3_PUBLICAR': '0'}):
            self.assertEqual(liberacao.liberar(self.con, self.m(), lambda _: []), 0)
            self.assertFalse(entrega.x3_ainda_corta('o'))
            with mock.patch.object(live, 'transcrever', lambda p, v: open(p + '/condensed.txt', 'w').write('oi')), mock.patch.object(assunto, 'escolher', lambda *a: []):
                trabalho.cortar(self.con, self.m(), 'NOVA0001', self.fail_se_falhou)
            entrega.devolver('o')
            self.assertTrue(entrega.x3_ainda_corta('o'))
        with open(d + '/x3/lives/NOVA0001/condensed.txt') as f:
            self.assertEqual(f.read(), 'oi')

    def fail_se_falhou(self, t):
        self.assertNotIn('não recebeu', t)


class Revisao(Base):
    """Um teste por defeito achado pelo revisor em 29/12/2026."""
    def test_painel_nao_reescreve_a_ficha(self):
        self.gravar(entregar=True)
        config.mudar('m', {'tipo': 'viral'})
        self.gravar(entregar=False)                 # o dono desligou na ficha
        config.mudar('m', None, {'por_assunto': True})
        self.assertEqual((self.m()['entregar'], self.m()['corte']['tipo'], self.m()['saida']['por_assunto']), (False, 'viral', True))

    def test_cliques_seguidos_nao_se_apagam(self):
        ts = [threading.Thread(target=config.mudar, args=('m', None, k)) for k in ({'marcar': 'a'}, {'por_assunto': True})] + [threading.Thread(target=config.mudar, args=('m', {'ia': 'melhor'}))]
        [t.start() for t in ts]; [t.join() for t in ts]
        m = self.m()
        self.assertEqual((m['saida']['escolhidos'], m['saida']['por_assunto'], m['corte']['ia']), (['a'], True, 'melhor'))

    def test_canal_tirado_da_ficha_nao_trava(self):
        config.mudar('m', None, {'escolhidos': ['b']})
        self.gravar(saida={'canais': {'a': 'x'}})
        self.assertEqual(self.m()['saida']['escolhidos'], [])

    def test_sem_classificar_espera_em_vez_de_cair_na_origem(self):
        self.gravar(saida={'canais': CANAIS, 'por_assunto': True, 'escolhidos': ['a', 'o']})
        self.corte(1); self.corte(2, None, ['b', 'o']); self.corte(3, None, [])      # 1 sem classificar; 3 não combina com nenhum
        self.assertEqual([(c['titulo'], k) for c, k in entrega.plano(self.con, self.m())], [('T2', 'o')])

    def test_nao_entrega_enquanto_o_x3_corta(self):
        self.gravar(entregar=True); self.corte(1); self.solta()
        os.makedirs(config.x3() + '/canais')
        with open(config.x3() + '/canais/o.yaml', 'w') as f:
            yaml.safe_dump({'cortes': {'ligado': True}}, f)
        with mock.patch.object(entrega, 'aceita_corte', lambda: True), mock.patch.object(entrega, '_enviar', lambda *a: self.fail('entregou')), self.assertRaises(live.ErroLive):
            entrega.entregar(self.con, self.m(), lambda t: None)

    def test_corte_com_problema_nao_segura_os_outros(self):
        self.gravar(entregar=True, saida={'canais': {}, 'max_por_canal_dia': 5})
        some, ruim, _ = self.corte(1, 99), self.corte(2, 90), self.corte(3, 80)
        self.con.execute("UPDATE cortes SET arquivo='/nao/existe' WHERE id=?", (some,))
        def enviar(c, k):
            if c['id'] == ruim:
                raise live.ErroLive('fora do ar')
            return 'entregue', '1', ''
        self.assertEqual(entrega.entregar(self.con, self.m(), lambda t: None, enviar), 1)
        self.assertEqual([tuple(r) for r in self.con.execute('SELECT corte_id,status FROM entregas ORDER BY 1')], [(3, 'entregue')])
        self.assertEqual([c['id'] for c, _ in entrega.plano(self.con, self.m())], [some, ruim])     # se o arquivo voltar, sai

    def test_rodada_nem_corta_se_o_x3_corta(self):
        self.gravar(entregar=True); self.solta()
        with mock.patch.object(entrega, 'x3_ainda_corta', lambda c: True), mock.patch.object(trabalho, 'sincronizar', lambda *a: self.fail('começou')):
            self.assertEqual(trabalho.rodar(self.con, self.m(), lambda t: None), 1)

    def test_canais_escolhidos_em_seguida(self):
        ts = [threading.Thread(target=config.mudar, args=('m', None, {'marcar': c})) for c in ('a', 'b', 'c')]
        [t.start() for t in ts]; [t.join() for t in ts]
        self.assertEqual(sorted(self.m()['saida']['escolhidos']), ['a', 'b', 'c'])
        config.mudar('m', None, {'desmarcar': 'b'})
        self.assertEqual(sorted(self.m()['saida']['escolhidos']), ['a', 'c'])
        with self.assertRaises(config.FichaInvalida):
            config.mudar('m', None, {'desmarcar': 'zzz'})

    def test_viral_que_nao_montou_nao_e_reprovado(self):
        d = self.t.name; os.makedirs(d + '/pes/marca')
        with open(d + '/pes/marca/marca.json', 'w') as f:
            f.write('{}')
        def monta(raiz, ep, c):
            if c['ini'] == 1:
                raise viral.NaoMontou('sem memória')
            return 'legenda no rosto' if c['ini'] == 2 else ''
        cs = [{'ini': n, 'fim': n + 20, 'tela': 't', 'motivo': 'm'} for n in (1, 2, 3)]
        with mock.patch.dict(os.environ, {'CORTES_PES': d + '/pes'}), mock.patch.object(viral, '_recortar', lambda *a: None), mock.patch.object(viral, '_palavras', lambda *a: None), mock.patch.object(viral, '_montar', monta):
            self.assertEqual([c['status'] for c in viral.montar(d, 'f', cs, lambda t: None)], ['falhou', 'reprovado', 'pronto'])

    def test_um_recorte_que_falha_nao_perde_os_outros(self):
        d = self.t.name; os.makedirs(d + '/pes/marca')
        with open(d + '/pes/marca/marca.json', 'w') as f:
            f.write('{}')
        rodar = lambda cmd, t: subprocess.CompletedProcess([], 1 if str(cmd[-1]).endswith('trecho-01.mp4') else 0, '', 'erro')
        cs, ouvidos = [{'ini': n * 50, 'fim': n * 50 + 20, 'tela': 't', 'motivo': 'm'} for n in (1, 2)], []
        with mock.patch.dict(os.environ, {'CORTES_PES': d + '/pes'}), mock.patch.object(live, 'rodar', rodar), mock.patch.object(viral, '_palavras', lambda p, c: ouvidos.extend(c)), mock.patch.object(viral, '_montar', lambda *a: ''):
            self.assertEqual([c['status'] for c in viral.montar(d, 'f', cs, lambda t: None)], ['falhou', 'pronto'])
        self.assertEqual(len(ouvidos), 1)

    def test_checagem_que_quebra_reprova(self):
        ok, mau = subprocess.CompletedProcess([], 0, '', ''), subprocess.CompletedProcess([], 1, '', '')
        ep = self.t.name + '/episodios/e/work'; os.makedirs(ep)
        with open(ep + '/palavras.json', 'w') as f:
            json.dump([{'w': f'p{i}.', 's': i, 'e': i + .9} for i in range(20)], f)
        with mock.patch.object(viral.shutil, 'rmtree', lambda *a, **k: None), mock.patch.object(viral, '_pes', lambda raiz, *a, **k: mau if a[0] == 'checar-conteudo' else ok):
            self.assertIn('checagem falhou', viral._montar(self.t.name, 'e', {'_w': [], '_mp4': 'x', 'ini': 1, 'fim': 18, '_ini': 0, 'tela': 't'}))

    def test_corte_que_falhou_no_ffmpeg_volta_na_proxima(self):
        cs = [{'ini': 1, 'fim': 200, 'titulo': 'A', 'descricao': '', 'tags': []}, {'ini': 300, 'fim': 500, 'titulo': 'B', 'descricao': '', 'tags': []}]
        def ffmpeg(cmd, t):
            if '300' in [str(x) for x in cmd]:
                return subprocess.CompletedProcess([], 1, '', 'erro')
            open(cmd[-1], 'w').write('x')
            return subprocess.CompletedProcess([], 0, '', '')
        with mock.patch.object(live, 'transcrever', lambda p, v: Escolha.segs), mock.patch.object(live, 'baixar', lambda p, v: 'f'), mock.patch.object(assunto, 'escolher', lambda *a: cs), \
                mock.patch.object(live, 'rodar', ffmpeg), mock.patch.object(canal, 'combinar', lambda *a: {}):
            self.assertEqual(trabalho.cortar(self.con, self.m(), 'VIDEO01', lambda t: None), (1, 0))
        self.assertEqual(tuple(self.con.execute('SELECT status,erro FROM lives').fetchone()), ('erro', '1 corte(s) não foram montados'))

    def test_melhor_nao_reaproveita_a_analise_normal(self):
        pedidos = []
        t = {'topics': [{'start': '00:00', 'end': '03:00', 'title': 'T'}]}
        with mock.patch.object(ia, 'pedir', lambda e, *a: (pedidos.append(e), t)[1]):
            for nivel in ('normal', 'melhor', 'melhor'):
                self.assertEqual(len(assunto.escolher(self.t.name, Escolha.segs, nivel)), 1)
        self.assertEqual(pedidos, ['assunto_normal', 'assunto_melhor'])


class Trabalho(Base):
    def dubles(self, troca=None):
        c = {'ini': 1, 'fim': 200, 'titulo': 'Robô', 'descricao': 'd', 'tags': [], 'arquivo': '/x'}
        base = {(live, 'transcrever'): lambda p, v: Escolha.segs, (live, 'baixar'): lambda p, v: 'f', (assunto, 'escolher'): lambda *a: [c],
                (assunto, 'cortar'): lambda p, f, cs, log: cs, (viral, 'escolher'): lambda *a: [{**c, 'nota': 88}, {**c, 'ini': 300, 'fim': 330, 'nota': 71}],
                (viral, 'montar'): lambda p, f, cs, log: [{**cs[0], 'status': 'pronto'}, {**cs[1], 'status': 'reprovado', 'motivo': 'tela preta'}],
                (canal, 'combinar'): lambda cs, ks, r=None: {x['id']: ['b'] for x in cs}, **(troca or {})}
        for (mod, nome), f in base.items():
            p = mock.patch.object(mod, nome, f); p.start(); self.addCleanup(p.stop)

    def test_corta_nos_dois_tipos(self):
        self.dubles()
        self.assertEqual(trabalho.cortar(self.con, self.m(), 'VIDEO01', lambda t: None), (1, 0))
        config.mudar('m', {'tipo': 'viral'}, {'por_assunto': True, 'escolhidos': ['b', 'c']})
        self.assertEqual(trabalho.cortar(self.con, self.m(), 'VIDEO01', lambda t: None), (1, 1))
        self.assertEqual([(c['tipo'], k) for c, k in entrega.plano(self.con, self.m())], [('viral', 'b'), ('assunto', 'b')])
        trabalho.cortar(self.con, self.m(), 'VIDEO01', lambda t: None)
        self.assertEqual(self.con.execute('SELECT COUNT(*) FROM cortes').fetchone()[0], 3)     # repetir não duplica

    def test_os_dois_tipos_na_mesma_live(self):
        self.dubles(); self.gravar(corte={'tipo': 'ambos'}, entregar=True); self.solta(); self.x3(False)
        self.assertEqual(trabalho.cortar(self.con, self.m(), 'VIDEO01', lambda t: None), (2, 1))
        self.assertEqual(self.con.execute("SELECT status FROM lives").fetchone()[0], 'cortada')
        self.con.execute('UPDATE cortes SET arquivo=?', (__file__,))
        saiu = []
        entrega.entregar(self.con, self.m(), lambda t: None, lambda c, k: (saiu.append(c['tipo']), ('entregue', '1', ''))[1])
        self.assertEqual(sorted(saiu), ['assunto', 'viral'])        # limite 1 por dia, de cada tipo

    def test_cortar_de_novo_troca_a_escolha(self):
        c = lambda i, f: {'ini': i, 'fim': f, 'titulo': f'T{i}', 'descricao': 'd', 'tags': [], 'arquivo': '/x', 'nota': 80, 'status': 'pronto', 'motivo': ''}
        config.mudar('m', {'tipo': 'viral'})
        self.dubles({(viral, 'montar'): lambda *a: [c(10, 40), c(100, 130)]})
        trabalho.cortar(self.con, self.m(), 'VIDEO01', lambda t: None)
        self.con.execute("INSERT INTO entregas(corte_id,canal,status) VALUES(1,'o','entregue')")
        with mock.patch.object(viral, 'montar', lambda *a: [c(12, 41), c(200, 230)]):
            self.assertEqual(trabalho.cortar(self.con, self.m(), 'VIDEO01', lambda t: None), (1, 1))
        self.assertEqual([tuple(r) for r in self.con.execute('SELECT ini,status FROM cortes ORDER BY id')], [(10, 'pronto'), (100, 'substituido'), (12, 'reprovado'), (200, 'pronto')])

    def test_falha_ao_combinar_nao_perde_o_corte(self):
        def quebra(*a, **k):
            raise ia.ErroIA('sem cota')
        self.dubles({(canal, 'combinar'): quebra})
        self.assertEqual(trabalho.cortar(self.con, self.m(), 'VIDEO01', lambda t: None), (1, 0))
        self.assertEqual(self.con.execute('SELECT status FROM lives').fetchone()[0], 'cortada')

    def test_rodada_ignora_live_antiga_e_limita_o_dia(self):
        self.solta()
        self.dubles()
        lista = [{'video_id': f'VIDEO0{n}', 'titulo': '', 'data_live': f'2026-01-0{n}'} for n in range(1, 4)]
        self.assertEqual(trabalho.comecar_de_agora(self.con, self.m(), lambda i: lista[:1]), 1)
        with mock.patch.object(trabalho, 'sincronizar', lambda con, m: [con.execute('INSERT OR IGNORE INTO lives(maquina,video_id,data_live) VALUES(?,?,?)', ('m', l['video_id'], l['data_live'])) for l in lista] and 2):
            self.assertEqual(trabalho.rodar(self.con, self.m(), lambda t: None), 0)
            trabalho.rodar(self.con, self.m(), lambda t: None)
        self.assertEqual([tuple(r) for r in self.con.execute('SELECT video_id,status FROM lives ORDER BY 1')], [('VIDEO01', 'anterior'), ('VIDEO02', 'cortada'), ('VIDEO03', 'pendente')])

    def test_erro_fica_registrado_e_para_na_terceira(self):
        self.solta()
        def quebra(p, v):
            raise live.ErroLive('sem fala')
        self.dubles({(live, 'transcrever'): quebra})
        self.con.execute("INSERT INTO lives(maquina,video_id) VALUES('m','VIDEO09')")
        with mock.patch.object(trabalho, 'sincronizar', lambda con, m: 0):
            self.assertEqual([trabalho.rodar(self.con, self.m(), lambda t: None) for _ in range(4)], [1, 1, 1, 0])
        self.assertIn('sem fala', self.con.execute('SELECT erro FROM lives').fetchone()[0])

    def test_codigo_de_video_nao_sai_da_pasta(self):
        with self.assertRaises(live.ErroLive):
            live.pasta(self.m(), '../../etc')


class SoDepoisDeOlhar(Base):
    """Nei, 29/12/2026: "ele não roda até olhar o painel"."""
    LIVES = staticmethod(lambda _: [{'video_id': 'JACORTOU', 'titulo': 'INEMA', 'data_live': '2026-12-28'}, {'video_id': 'FALTAVA1', 'titulo': 'INEMA', 'data_live': '2026-12-29'}, {'video_id': 'ACABOU01', 'titulo': 'INEMA', 'data_live': '2026-12-29'}])

    def setUp(self):
        super().setUp()
        self.gravar(entregar=True); self.x3()

    def foto(self):
        return [[tuple(r) for r in self.con.execute(f'SELECT * FROM {t}')] for t in ('lives', 'cortes', 'entregas')]

    def test_parada_nao_corta_nem_entrega(self):
        self.corte(1, 90); antes, ditos = self.foto(), []
        with mock.patch.object(trabalho, 'sincronizar', lambda *a: self.fail('começou')), mock.patch.object(trabalho, 'cortar', lambda *a: self.fail('cortou')):
            self.assertEqual(trabalho.rodar(self.con, self.m(), ditos.append), 0)
        self.assertIn('parada', ditos[0])
        self.gravar(entregar=False)                 # agendada com a entrega desligada também não corta
        with mock.patch.object(trabalho, 'cortar', lambda *a: self.fail('cortou')):
            self.assertEqual(trabalho.rodar(self.con, self.m(), ditos.append), 0)
        self.gravar(entregar=True)
        with self.assertRaisesRegex(live.ErroLive, 'falta liberar'):
            entrega.entregar(self.con, self.m(), lambda t: None)
        self.assertEqual(self.foto(), antes)
        self.assertFalse(os.path.exists(config.x3() + '/ouviu'))

    def test_marcador_estragado_deixa_parada(self):
        for t in ('', '{', '[]', '{"em": '):
            with open(self.t.name + '/maquinas/m.liberada.json', 'w') as f:
                f.write(t)
            self.assertEqual(liberacao.quando('m'), '')

    def test_liberar_passa_o_corte_e_nao_repete_o_ensaio(self):
        viral_ = self.corte(1, 84)
        rep = db.add_corte(self.con, 'm', 'JACORTOU', 'assunto', {'ini': 1, 'fim': 200, 'arquivo': __file__, 'titulo': 'A', 'descricao': 'd'})
        self.con.execute("INSERT INTO lives(maquina,video_id,status,tentativas) VALUES('m','VIDEO01','cortando',3)")
        self.assertEqual(liberacao.liberar(self.con, self.m(), self.LIVES), 1)
        self.assertFalse(entrega.x3_ainda_corta('o'))
        self.assertEqual([c['id'] for c, _ in entrega.plano(self.con, self.m())], [viral_])
        self.assertEqual(self.con.execute('SELECT status,motivo FROM cortes WHERE id=?', (rep,)).fetchone()[1], liberacao.REPETIDO)
        self.assertEqual({r[0]: r[1] for r in self.con.execute('SELECT video_id,status FROM lives')}, {'JACORTOU': 'anterior', 'FALTAVA1': 'pendente', 'ACABOU01': 'pendente', 'VIDEO01': 'anterior'})
        self.assertTrue(liberacao.quando('m'))
        self.assertEqual(liberacao.liberar(self.con, self.m(), lambda _: self.fail('de novo')), 0)

    def test_liberar_que_falha_deixa_tudo_como_estava(self):
        self.corte(1, 84)
        open(config.x3() + '/ocupado', 'w').close()
        with self.assertRaises(live.ErroLive):
            liberacao.liberar(self.con, self.m(), self.LIVES)
        self.assertEqual((liberacao.quando('m'), entrega.x3_ainda_corta('o')), ('', True))
        os.remove(config.x3() + '/ocupado')
        with mock.patch.object(liberacao.tempfile, 'mkstemp', side_effect=OSError('disco cheio')), self.assertRaises(OSError):
            liberacao.liberar(self.con, self.m(), self.LIVES)
        self.assertEqual((liberacao.quando('m'), entrega.x3_ainda_corta('o')), ('', True))
        self.assertEqual(len(entrega.plano(self.con, self.m())), 1)

    def test_troca_interrompida_e_refeita_no_proximo_clique(self):
        with mock.patch.object(liberacao, '_acertar', side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            liberacao.liberar(self.con, self.m(), self.LIVES)       # processo morto com o publicador já parado
        self.assertEqual((liberacao.quando('m'), entrega.x3_ainda_corta('o')), ('', False))
        liberacao.liberar(self.con, self.m(), self.LIVES)
        self.assertTrue(liberacao.quando('m'))
        self.assertEqual(self.con.execute("SELECT status FROM lives WHERE video_id='ACABOU01'").fetchone()[0], 'pendente')

    def test_troca_interrompida_a_madrugada_devolve_o_corte(self):
        with mock.patch.object(liberacao, '_acertar', side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            liberacao.liberar(self.con, self.m(), self.LIVES)
        with mock.patch.object(trabalho, 'cortar', lambda *a: self.fail('cortou')):
            self.assertEqual(trabalho.rodar(self.con, self.m(), lambda t: None), 0)
        self.assertEqual((liberacao.quando('m'), entrega.x3_ainda_corta('o'), liberacao._trocando('m')), ('', True, False))

    def test_publicador_que_para_e_nao_responde_volta_a_cortar(self):
        open(config.x3() + '/morre', 'w').close()
        with self.assertRaises(live.ErroLive):
            liberacao.liberar(self.con, self.m(), self.LIVES)
        self.assertEqual((liberacao.quando('m'), entrega.x3_ainda_corta('o')), ('', True))

    def test_publicador_que_nao_cortava_comeca_de_agora(self):
        self.x3(False)
        liberacao.liberar(self.con, self.m(), lambda _: [{'video_id': 'VELHA001', 'titulo': '', 'data_live': ''}])
        self.assertEqual(self.con.execute("SELECT status FROM lives WHERE video_id='VELHA001'").fetchone()[0], 'anterior')

    def test_publicador_desligado_antes_do_clique_nao_perde_live_nova(self):
        self.x3(False)
        lista = [{'video_id': v, 'titulo': '', 'data_live': ''} for v in ('NOVA0002', 'NOVA0001', 'JACORTOU', 'VELHA001')]
        liberacao.liberar(self.con, self.m(), lambda _: lista)
        self.assertEqual({r[0]: r[1] for r in self.con.execute("SELECT video_id,status FROM lives WHERE video_id!='FALTAVA1'")},
                         {'NOVA0002': 'pendente', 'NOVA0001': 'pendente', 'JACORTOU': 'anterior', 'VELHA001': 'anterior'})

    def test_ensaio_sem_corte_nao_gasta_a_live_que_faltava(self):
        self.con.execute("INSERT INTO lives(maquina,video_id,status) VALUES('m','FALTAVA1','erro')")
        db.add_corte(self.con, 'm', 'FALTAVA1', 'assunto', {'ini': 1, 'fim': 200, 'arquivo': __file__, 'titulo': 'A', 'descricao': 'd'})      # ensaio pela metade
        liberacao.liberar(self.con, self.m(), self.LIVES)
        self.assertEqual(self.con.execute("SELECT status FROM lives WHERE video_id='FALTAVA1'").fetchone()[0], 'pendente')
        self.assertEqual(entrega.plano(self.con, self.m()), [])

    def test_descartado_repetido_nao_volta(self):
        i = db.add_corte(self.con, 'm', 'JACORTOU', 'assunto', {'ini': 1, 'fim': 200, 'arquivo': __file__, 'titulo': 'A', 'descricao': 'd'})
        db.descartar(self.con, i, True)
        liberacao.liberar(self.con, self.m(), self.LIVES)
        self.assertFalse(db.descartar(self.con, i, False))
        self.assertEqual(entrega.plano(self.con, self.m()), [])

    def test_nem_a_mao_corta_antes_do_clique(self):
        with mock.patch.object(live, 'transcrever', lambda *a: self.fail('começou')):
            with self.assertRaisesRegex(live.ErroLive, 'falta liberar'):
                trabalho.cortar(self.con, self.m(), 'NOVA0001', lambda t: None)
            self.solta()
            with self.assertRaisesRegex(live.ErroLive, 'só um pode cortar'):
                trabalho.cortar(self.con, self.m(), 'NOVA0001', lambda t: None)
        self.assertEqual(self.con.execute('SELECT COUNT(*) FROM lives').fetchone()[0], 0)

    def test_live_cortada_avisa_o_publicador(self):
        def cortar():
            with mock.patch.object(live, 'transcrever', lambda p, v: []), mock.patch.object(assunto, 'escolher', lambda *a: []):
                trabalho.cortar(self.con, self.m(), 'NOVA0001', lambda t: None)
        self.solta(); self.x3(False); cortar()
        self.assertEqual(self.ouviu().count('--cortes'), 1)         # transcrita primeiro; cortada só no fim
        self.assertIn('registrar-live o NOVA0001', self.ouviu())
        self.assertIn('condensed.txt', self.ouviu())


class IA(unittest.TestCase):
    def test_melhor_usa_o_nivel_super_e_nunca_api(self):
        with tempfile.NamedTemporaryFile('w', suffix='.env') as f:
            f.write('INEMA_CLAUDE_SUPER=claude-forte\nINEMA_CLAUDE_SUPER_EFFORT=high\nINEMA_CODEX_EXECUTOR=gpt-dia\nINEMA_CODEX_MENOR=gpt-leve\n'); f.flush()
            with mock.patch.dict(os.environ, {'INEMA_MODELOS_ENV': f.name, 'ANTHROPIC_API_KEY': 'x', 'OPENAI_API_KEY': 'y'}):
                self.assertEqual(ia.etapa('viral_melhor')['modelo'], 'claude-forte')
                self.assertEqual(ia.etapa('viral_normal')['modelo'], 'gpt-dia')
                amb = ia._ambiente()
                self.assertFalse([k for k in amb if 'API_KEY' in k and k.startswith(('ANTHROPIC', 'OPENAI'))])
                r = subprocess.CompletedProcess([], 0, json.dumps({'result': '```json\n{"virais": []}\n```'}), '')
                with mock.patch.object(ia.subprocess, 'run', lambda *a, **k: r):
                    self.assertEqual(ia.pedir('viral_melhor', 'x'), {'virais': []})
                r = subprocess.CompletedProcess([], 1, '', 'limite')
                with mock.patch.object(ia.subprocess, 'run', lambda *a, **k: r), self.assertRaises(ia.ErroIA):
                    ia.pedir('viral_melhor', 'x')

    def test_canal_inventado_pela_ia_e_ignorado(self):
        with mock.patch.object(ia, 'pedir', lambda *a: {'cortes': {'1': ['b', 'zzz', 'b'], '9': ['a']}}):
            self.assertEqual(canal.combinar([{'id': 1, 'titulo': 't', 'descricao': 'd'}, {'id': 2, 'titulo': 't', 'descricao': 'd'}], CANAIS), {1: ['b']})     # o 2 não veio na resposta: continua esperando
        with mock.patch.object(ia, 'pedir', lambda *a: {'cortes': {'1': []}}):
            self.assertEqual(canal.combinar([{'id': 1, 'titulo': 't', 'descricao': 'd'}], CANAIS), {1: []})


class Painel(Base):
    def setUp(self):
        super().setUp()
        s = ThreadingHTTPServer(('127.0.0.1', 0), server.Painel)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close); self.addCleanup(s.shutdown)
        self.u = f'http://127.0.0.1:{s.server_port}'

    def pede(self, rota, corpo=None, cab=None):
        r = urllib.request.Request(self.u + rota, data=json.dumps(corpo).encode() if corpo is not None else None, headers=cab or {})
        try:
            with urllib.request.urlopen(r, timeout=5) as x:
                return x.status, x.read(), x.headers
        except urllib.error.HTTPError as e:
            return e.code, e.read(), e.headers

    def test_muda_a_regra_e_mostra_o_destino(self):
        self.corte(1, 80, ['c'])
        ok = {'X-Cortes': '1'}
        self.assertEqual(self.pede('/api/maquina/m', {'saida': {'por_assunto': True, 'escolhidos': ['a', 'c']}}, ok)[0], 200)
        e = json.loads(self.pede('/api/estado')[1])['maquinas'][0]
        self.assertEqual(e['cortes'][0]['destino'], 'c')
        self.assertEqual(self.pede('/api/maquina/m', {'saida': {'escolhidos': []}}, ok)[0], 200)
        self.assertEqual(json.loads(self.pede('/api/estado')[1])['maquinas'][0]['cortes'][0]['destino'], 'o')

    def test_so_o_clique_libera(self):
        self.gravar(entregar=True); self.x3(); ok = {'X-Cortes': '1'}
        with mock.patch.object(liberacao.trabalho, 'sincronizar', lambda *a: 0):
            self.pede('/'); self.assertEqual(json.loads(self.pede('/api/estado')[1])['maquinas'][0]['liberada'], '')    # abrir não libera
            self.assertEqual(self.pede('/api/maquina/m/liberar', {})[0], 403)
            t = db.travar(); self.assertEqual(self.pede('/api/maquina/m/liberar', {}, ok)[0], 409); t.close()
            self.assertEqual(self.pede('/api/maquina/zz/liberar', {}, ok)[0], 404)
            self.assertEqual(self.pede('/api/maquina/m/liberar', {}, ok)[0], 200)
        self.assertTrue(json.loads(self.pede('/api/estado')[1])['maquinas'][0]['liberada'])

    def test_numeros_do_topo(self):
        a, b, _ = self.corte(1, 90), self.corte(2, 80), self.corte(3, 70)
        self.corte(4, 60, status='reprovado')
        for i, ref in ((a, '11'), (b, '12')):
            self.con.execute("INSERT INTO entregas(corte_id,canal,status,ref) VALUES(?,'o','entregue',?)", (i, ref))
        n = json.loads(self.pede('/api/estado')[1])['maquinas'][0]['numeros']
        self.assertEqual((n['cortes_feitos'], n['prontos'], n['entregues'], n['publicados'], n['na_fila']), (4, 1, 2, None, None))      # publicador fora do ar: não inventa
        resp = {'itens': {'11': {'youtube': {'status': 'feito', 'url': 'https://youtu.be/x'}}, '12': {'youtube': {'status': 'aguardando'}}}, 'canal': {}}
        entrega._guardado.clear()
        with mock.patch.object(entrega, '_x3', lambda *a: json.dumps(resp)):
            m = json.loads(self.pede('/api/estado')[1])['maquinas'][0]
        self.assertEqual((m['numeros']['entregues'], m['numeros']['publicados'], m['numeros']['na_fila'], m['numeros']['lives_cortadas']), (2, 1, 1, 1))
        self.assertEqual({e['x3']['youtube']['status'] for c in m['cortes'] for e in c['entregas']}, {'feito', 'aguardando'})

    def test_lista_junta_o_que_o_publicador_ja_tinha(self):
        v = self.t.name + '/x.mp4'
        with open(v, 'wb') as f:
            f.write(b'0123456789')
        resp = {'cortes': [{'item': 5, 'live': 'VIDEO01', 'titulo': 'A', 'arquivo': v, 'vertical': False, 'duracao': 9, 'status': 'feito', 'url': 'https://y/1', 'motivo': '', 'quando': '2026-12-01 06:15:00'},
                           {'item': 6, 'live': 'VIDEO01', 'titulo': 'B', 'arquivo': '/etc/passwd', 'vertical': False, 'duracao': 9, 'status': 'aguardando', 'url': '', 'motivo': '', 'quando': ''},
                           {'item': 7, 'live': 'VIDEO01', 'titulo': 'C', 'arquivo': v, 'vertical': True, 'duracao': 9, 'status': 'feito', 'url': 'u', 'motivo': '', 'quando': ''}],
                'lives': {'VIDEO01': {'titulo': 'INEMA', 'data': '2026-12-01'}}}
        i = self.corte(1); self.con.execute("INSERT INTO entregas(corte_id,canal,status,ref) VALUES(?,'o','entregue','7')", (i,))
        self.con.execute("INSERT INTO lives(maquina,video_id,titulo) VALUES('m','VIDEO01','LIVE: tema de verdade')")
        entrega._listas.clear()
        with mock.patch.object(entrega, '_x3', lambda *a: json.dumps(resp)):
            c, b, _ = self.pede('/api/publicador/m')
            d = json.loads(b)
            self.assertEqual((c, d['respondeu'], [(x['item'], x['tem_video'], x['url']) for x in d['cortes']]), (200, True, [(5, True, 'https://y/1'), (6, False, ''), (7, True, 'u')]))
            self.assertEqual(d['lives']['VIDEO01'], {'titulo': 'LIVE: tema de verdade', 'data': '2026-12-01'})
            self.assertNotIn(b'arquivo', b)
            self.assertEqual(self.pede('/api/publicador/m/5', cab={'Range': 'bytes=2-4'})[:2], (206, b'234'))
            os.symlink('/etc/passwd', self.t.name + '/y.mp4'); entrega._listas.clear(); resp['cortes'][2]['arquivo'] = self.t.name + '/y.mp4'      # atalho para o que não é vídeo
            for r in ('m/6', 'm/7', 'm/99', 'zz', 'zz/5'):
                self.assertEqual(self.pede('/api/publicador/' + r)[0], 404, r)
            self.assertEqual(self.pede('/api/publicador/m', cab={'Host': 'mau.com'})[0], 403)

    def test_lista_com_o_publicador_fora_do_ar_ou_antigo(self):
        def cai(*a):
            raise live.ErroLive('fora')
        for f in (cai, lambda *a: 'uso: ...', lambda *a: '[]', lambda *a: '{}'):
            entrega._listas.clear()
            with mock.patch.object(entrega, '_x3', f):
                self.assertEqual(json.loads(self.pede('/api/publicador/m')[1]), {'respondeu': False, 'cortes': [], 'lives': {}})

    def test_icone_da_aba(self):
        self.assertIn(b'rel="icon" type="image/png" href="/api/icone"', self.pede('/')[1])
        c, b, h = self.pede('/api/icone')
        self.assertEqual((c, b[:4], h['Content-Type']), (200, b'\x89PNG', 'image/png'))

    def test_diz_as_redes_do_canal(self):
        self.x3()
        for ligado, espera in ((True, ['tiktok']), (False, [])):
            with open(config.x3() + '/canais/o.yaml', 'w') as f:
                yaml.safe_dump({'rs': {'provedor': 'metricool', 'ligado': ligado, 'redes': ['tiktok']}}, f)
            self.assertEqual(json.loads(self.pede('/api/estado')[1])['maquinas'][0]['redes'], espera)

    def test_recusas(self):
        self.assertEqual(self.pede('/api/maquina/m', {'saida': {'por_assunto': True}})[0], 403)            # outra página do navegador
        self.assertEqual(self.pede('/api/estado', cab={'Host': 'mau.com'})[0], 403)
        self.assertEqual(self.pede('/api/maquina/m', {'entregar': True}, {'X-Cortes': '1'})[0], 400)
        self.assertEqual(self.pede('/api/maquina/m', {'corte': {'tipo': 'z'}}, {'X-Cortes': '1'})[0], 400)
        self.assertEqual(self.pede('/api/video/1')[0], 404)

    def test_descartar_e_voltar(self):
        i, ok = self.corte(1), {'X-Cortes': '1'}
        self.assertEqual(self.pede(f'/api/corte/{i}/descartar', {})[0], 403)
        self.assertEqual(self.pede(f'/api/corte/{i}/descartar', {}, ok)[0], 200)
        self.assertEqual(entrega.plano(self.con, self.m()), [])
        self.corte(1)                               # cortar a live de novo não ressuscita o descartado
        self.assertEqual(entrega.plano(self.con, self.m()), [])
        self.assertEqual(self.pede(f'/api/corte/{i}/voltar', {}, ok)[0], 200)
        self.con.execute("INSERT INTO entregas(corte_id,canal,status) VALUES(?,'o','entregue')", (i,))
        self.assertEqual(self.pede(f'/api/corte/{i}/descartar', {}, ok)[0], 409)

    def test_video_em_pedacos(self):
        p = self.t.name + '/v.mp4'
        with open(p, 'wb') as f:
            f.write(b'0123456789')
        i = self.corte(1); self.con.execute('UPDATE cortes SET arquivo=? WHERE id=?', (p, i))
        c, b, h = self.pede(f'/api/video/{i}', cab={'Range': 'bytes=2-4'})
        self.assertEqual((c, b, h['Content-Range']), (206, b'234', 'bytes 2-4/10'))
        self.assertEqual(self.pede(f'/api/video/{i}')[1], b'0123456789')
        self.assertEqual(self.pede(f'/api/video/{i}', cab={'Range': 'bytes=50-'})[0], 416)


class Montagem(unittest.TestCase):
    """Nei, 29/12/2026: "a machete do corte ficou pequna. letra de manchete de magazine e nao deve ser amarela"."""
    pes = os.path.join(config.RAIZ, 'montagem')

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, cls.pes)
        cls.addClassCleanup(sys.path.remove, cls.pes)
        with open(cls.pes + '/marca/marca.json', encoding='utf-8') as f:
            cls.m = json.load(f)

    def test_a_montagem_e_a_daqui(self):
        with mock.patch.dict(os.environ):
            os.environ.pop('CORTES_PES', None)
            self.assertEqual(config.pes(), self.pes)
        for f in ('pes.py', 'LICENSE', 'marca/fontes/OFL-Anton.txt', self.m['manchete']['fonte']):
            self.assertTrue(os.path.exists(os.path.join(self.pes, f)), f)

    def test_manchete_no_video_e_branca_grande_e_sai_em_quatro_segundos(self):
        import cv2
        from pathlib import Path
        from types import SimpleNamespace
        from pes import render
        d = Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, d)
        ep = d / 'episodios/e'; os.makedirs(ep / 'raw'); os.makedirs(ep / 'work')
        shutil.copytree(self.pes + '/marca', d / 'marca')
        subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'color=c=0x203050:s=640x360:r=30:d=6', '-f', 'lavfi', '-i', 'sine=d=6', '-c:v', 'libx264',
                        '-preset', 'ultrafast', '-shortest', ep / 'raw/video.mp4'], check=True)
        (ep / 'ep.json').write_text('{}')
        (ep / 'work/palavras.json').write_text(json.dumps([{'i': i, 'w': f'fala{i}.', 's': i, 'e': i + .8} for i in range(6)]))
        c = {'id': 's1', 'ini': 0, 'fim': 5, 's': 0, 'e': 5.8, 'titulo': 'Robô custa pouco'}
        with mock.patch('builtins.print'):
            render.renderizar(SimpleNamespace(raiz=str(d), ep='e'), c, {'modo': 'tela', 'tela': [0, 0, 640, 360], 'rosto_medio': None, 'largura': 640, 'altura': 360})
        x, y, w, h = json.loads((ep / 'clips/s1.legendas.json').read_text())['titulo']['caixa']
        v, brancos = cv2.VideoCapture(str(ep / 'clips/s1.mp4')), []
        self.addCleanup(v.release)
        for t in (1, 3.9, 4.1):
            v.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
            q = v.read()[1][y:y + h, x:x + w].astype(int)
            brancos.append(float((q.min(axis=2) > 225).mean()))
            self.assertLess(float(((q[..., 2] > 200) & (q[..., 0] < 90)).mean()), .001, 'tem amarelo na manchete')
        self.assertGreater(min(brancos[:2]), .25)
        self.assertLess(brancos[2], .001)
        self.assertGreater(h, 200)

    def test_a_letra_cabe_no_quadro_e_so_encolhe_se_precisar(self):
        from pathlib import Path
        from pes import manchete
        r = [next(manchete.opcoes(t, self.m, Path(self.pes))) for t in ('Robô custa pouco', 'Entrou na faculdade agora? Pense em 2030', 'Microempreendedorismo tem futuro', 'W' * 30 + ' dá sim')]
        self.assertTrue(r[0]['tamanho'] > r[1]['tamanho'] >= 96 > r[2]['tamanho'] > r[3]['tamanho'], [x['tamanho'] for x in r])
        for a in r:
            x, y, w, h = a['caixa']
            self.assertTrue(x >= 1080 * .06 and x + w <= 1080 * .94 and y >= 1920 * .1 and y + h <= 1920 * .4 and len(a['linhas']) <= 2)

    def test_manchete_foge_do_rosto_e_aceita_webcam_estreita(self):
        from pathlib import Path
        from pes import render
        from pes.util import cruzam
        c, raiz = {'titulo': 'Robô custa pouco'}, Path(self.pes)
        lay = {'modo': 'tela', 'tela': [0, 0, 608, 1080], 'rosto_medio': [250, 420, 110, 140], 'largura': 608, 'altura': 1080}
        r = render.com_manchete(lay, c, self.m, raiz)['manchete']
        self.assertFalse(cruzam(r['caixa'], render.proteger_cabeca(render.rosto_na_tela(lay), 1920 * .04)))
        sem_rosto = render.com_manchete(dict(lay, rosto_medio=None), c, self.m, raiz)['manchete']
        self.assertGreater(sem_rosto['tamanho'], r['tamanho'])      # encolheu por causa do rosto
        estreita = {'modo': 'tela+camera', 'camera': [400, 100, 240, 260], 'tela': [0, 0, 400, 360], 'rosto_medio': [490, 185, 60, 85], 'largura': 640, 'altura': 360}
        self.assertGreaterEqual(render.com_manchete(estreita, c, self.m, raiz)['manchete']['rosto'], self.m['manchete']['rosto_min'])

    def test_a_tira_da_tela_ao_lado_da_webcam_sai(self):
        import cv2
        import numpy as np
        from pes.enquadramento import so_a_webcam
        rng, d = np.random.default_rng(1), tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        def video(nome, borda):
            v = cv2.VideoWriter(os.path.join(d, nome), cv2.VideoWriter_fourcc(*'MJPG'), 10, (640, 360))
            for _ in range(30):
                q = np.full((360, 640, 3), 40, np.uint8)
                q[100:, borda:] = 90
                v.write(cv2.add(q, rng.integers(0, 4, q.shape, np.uint8)))
            v.release()
            return os.path.join(d, nome)
        lay = {'camera': [300, 100, 340, 260], 'rosto_medio': [470, 180, 60, 80]}
        x = so_a_webcam(video('a.avi', 340), lay, {'s': 0, 'e': 3})['camera'][0]
        self.assertTrue(340 <= x <= 344, x)
        self.assertEqual(so_a_webcam(video('b.avi', 200), lay, {'s': 0, 'e': 3})['camera'], lay['camera'])      # sem borda, fica a estimativa


if __name__ == '__main__':
    unittest.main()
