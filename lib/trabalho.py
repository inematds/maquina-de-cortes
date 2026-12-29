"""A ordem do trabalho: achar lives → cortar → combinar com os canais → entregar."""
import json
import os

from . import assunto, canal, db, entrega, live, viral

TENTATIVAS = 3


def sincronizar(con, m, listar=live.listar):
    if not m['entrada']['youtube_id']:
        return 0
    n = 0
    for l in listar(m['entrada']['youtube_id']):
        n += con.execute("INSERT OR IGNORE INTO lives(maquina,video_id,titulo,data_live,em) VALUES(?,?,?,?,?)", (m['id'], l['video_id'], l['titulo'], l['data_live'], db.agora())).rowcount
    return n


def comecar_de_agora(con, m, listar=live.listar):
    """Marca o que já existe como visto: a máquina nova não sai cortando live antiga."""
    sincronizar(con, m, listar)
    return con.execute("UPDATE lives SET status='anterior', em=? WHERE maquina=? AND status='pendente'", (db.agora(), m['id'])).rowcount


def _avisar(con, m, vid, cortes, transcricao, log):
    """Só depois de assumir o canal. Falhar aqui não perde o corte."""
    from . import liberacao
    if not (m['entregar'] and liberacao.quando(m['id'])):
        return
    l = con.execute('SELECT titulo,data_live FROM lives WHERE maquina=? AND video_id=?', (m['id'], vid)).fetchone()
    try:
        entrega.avisar_live({**m, '_titulo': l['titulo'], '_data': l['data_live']}, vid, cortes, transcricao)
    except Exception as e:
        log(f'{vid}: o publicador não recebeu o aviso da live: {e}')


def _um_tipo(con, m, vid, p, segs, tipo, nivel, log):
    """Escolhe, monta e guarda os cortes de um tipo. Devolve (prontos, quantos reprovados, quantos não montaram)."""
    log(f'{vid}: escolha dos trechos (tipo {tipo}, IA {nivel})')
    if tipo == 'viral':
        cs = viral.escolher(p, segs, nivel, m['corte']['virais_por_live'], m['corte']['nota_minima'], log)
    else:
        cs = assunto.escolher(p, segs, nivel, log)
    if cs:
        log(f'{vid}: {len(cs)} trecho(s); baixando e montando')
        fonte = live.baixar(p, vid)
        cs = viral.montar(p, fonte, cs, log) if tipo == 'viral' else assunto.cortar(p, fonte, cs, log)
    faltam = sum(c.get('status') == 'falhou' for c in cs)
    cs = [c for c in cs if c.get('status') != 'falhou']
    for c in cs:
        if c.get('status', 'pronto') == 'pronto' and db.ja_saiu(con, m['id'], vid, tipo, c):
            c.update(status='reprovado', motivo='um corte deste mesmo trecho já saiu')
        c['id'] = db.add_corte(con, m['id'], vid, tipo, c)
    if not faltam:
        db.substituir(con, m['id'], vid, tipo, [c['id'] for c in cs])
    bons = [c for c in cs if c.get('status', 'pronto') == 'pronto']
    return bons, len(cs) - len(bons), faltam


def cortar(con, m, vid, log=print):
    """Corta uma live no tipo da ficha. Devolve (prontos, reprovados)."""
    if m['entregar']:       # ligada: nem à mão ela corta antes do clique no painel, nem junto com o publicador
        from . import liberacao
        if not liberacao.quando(m['id']):
            raise live.ErroLive('parada: falta liberar no painel; nada foi cortado')
        if entrega.x3_ainda_corta(m['entrada']['canal']):
            raise live.ErroLive(f"o yt-pub-x3 ainda corta as lives do {m['entrada']['canal']}; só um pode cortar")
    tipo, nivel = m['corte']['tipo'], m['corte']['ia']
    con.execute('INSERT OR IGNORE INTO lives(maquina,video_id,em) VALUES(?,?,?)', (m['id'], vid, db.agora()))
    con.execute("UPDATE lives SET status='cortando', erro='', tentativas=tentativas+1, em=? WHERE maquina=? AND video_id=?", (db.agora(), m['id'], vid))
    try:
        p = live.pasta(m, vid)
        log(f'{vid}: transcrição')
        segs = live.transcrever(p, vid)
        _avisar(con, m, vid, None, os.path.join(p, 'condensed.txt'), log)
        bons, fora, faltam = [], 0, 0
        for t in (('assunto', 'viral') if tipo == 'ambos' else (tipo,)):
            b, r, f = _um_tipo(con, m, vid, p, segs, t, nivel, log)
            bons, fora, faltam = bons + b, fora + r, faltam + f
        con.execute('UPDATE lives SET status=?, erro=?, em=? WHERE maquina=? AND video_id=?', ('erro' if faltam else 'cortada' if bons else 'sem_cortes', f'{faltam} corte(s) não foram montados' if faltam else '', db.agora(), m['id'], vid))
    except Exception as e:
        con.execute("UPDATE lives SET status='erro', erro=?, em=? WHERE maquina=? AND video_id=?", (f'{type(e).__name__}: {e}'[:300], db.agora(), m['id'], vid))
        raise
    if not faltam:
        _avisar(con, m, vid, len(bons), '', log)
    if m['saida']['canais'] and bons:
        try:
            combinar(con, m, bons, p)
        except Exception as e:      # os cortes estão prontos; a combinação pode ser refeita depois
            log(f'{vid}: não combinei com os canais: {e}')
    return len(bons), fora


def combinar(con, m, cortes=None, registro=None):
    """Sem lista, refaz os cortes que ainda não foram combinados."""
    if cortes is None:
        cortes = [dict(r) for r in con.execute("SELECT * FROM cortes WHERE maquina=? AND status='pronto' AND combina=''", (m['id'],))]
    for i in range(0, len(cortes), 60):
        for ident, ks in canal.combinar(cortes[i:i + 60], m['saida']['canais'], registro).items():
            con.execute('UPDATE cortes SET combina=? WHERE id=?', (json.dumps(ks), ident))
    return len(cortes)


def rodar(con, m, log=print):
    """A rodada do timer: respeita o limite de lives por dia e nunca corta live anterior à ligação da máquina."""
    from . import liberacao
    if not liberacao.quando(m['id']):       # vale também com a entrega desligada: agendada não é liberada
        if liberacao.desfazer_interrompida(m):
            log(f"[{m['id']}] uma troca ficou pela metade: o publicador voltou a cortar")
        log(f"[{m['id']}] parada: esperando o clique em Liberar no painel. Nada foi cortado nem entregue")
        return 0
    if m['entregar'] and entrega.x3_ainda_corta(m['entrada']['canal']):
        log(f"[{m['id']}] parada: o yt-pub-x3 ainda corta as lives do {m['entrada']['canal']}; só um pode cortar")
        return 1
    log(f"[{m['id']}] {sincronizar(con, m)} live(s) nova(s)")
    con.execute("UPDATE lives SET status='erro', erro='rodada interrompida' WHERE maquina=? AND status='cortando'", (m['id'],))
    feitas = con.execute("SELECT COUNT(*) FROM lives WHERE maquina=? AND status IN ('cortada','sem_cortes') AND em LIKE ?", (m['id'], db.agora()[:10] + '%')).fetchone()[0]
    falhas = 0
    for l in con.execute("""SELECT video_id FROM lives WHERE maquina=? AND (status='pendente' OR (status='erro' AND tentativas<?))
                            ORDER BY status='erro', data_live, video_id LIMIT ?""", (m['id'], TENTATIVAS, max(0, m['max_por_dia'] - feitas))).fetchall():
        try:
            b, r = cortar(con, m, l['video_id'], log)
            log(f"[{m['id']}] {l['video_id']}: {b} pronto(s), {r} reprovado(s)")
        except Exception as e:
            falhas += 1
            log(f"[{m['id']}] {l['video_id']}: erro: {e}")
    if m['saida']['canais']:
        try:
            combinar(con, m)        # o que ficou sem canal numa rodada anterior
        except Exception as e:
            falhas += 1
            log(f"[{m['id']}] cortes esperando a escolha do canal: {e}")
    try:
        log(f"[{m['id']}] {entrega.entregar(con, m, log)} entregue(s)")
    except live.ErroLive as e:
        falhas += 1
        log(f"[{m['id']}] entrega: {e}")
    return falhas
