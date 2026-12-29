"""A trava "não roda até olhar o painel" (Nei, 29/12/2026).

A máquina pode estar ligada (ficha com `entregar: true` e timer instalado) e mesmo assim não faz nada até o dono
clicar em Liberar no painel. O marcador fica fora da ficha; sem ele, ou com ele ilegível, a máquina fica parada."""
import json
import os
import tempfile

from . import config, db, entrega, live, trabalho

REPETIDO = 'ensaio: o publicador já cortou esta live por assunto'


def _marcador(ident):
    return os.path.join(config.maquinas_dir(), ident + '.liberada.json')


def quando(ident):
    """Data da liberação, ou '' se ainda está parada."""
    try:
        with open(_marcador(ident), encoding='utf-8') as f:
            return str(json.load(f)['em'])
    except (OSError, ValueError, KeyError, TypeError):
        return ''


def _gravar(ident, d):
    fd, tmp = tempfile.mkstemp(dir=config.maquinas_dir(), prefix='.liberada-')
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, _marcador(ident))
    pasta = os.open(config.maquinas_dir(), os.O_RDONLY)     # queda de energia não pode levar o marcador e deixar o publicador parado
    try:
        os.fsync(pasta)
    finally:
        os.close(pasta)


def _trocando(ident):
    """Uma troca anterior foi interrompida (queda de energia, processo morto) com o publicador já parado."""
    try:
        with open(_marcador(ident), encoding='utf-8') as f:
            return bool(json.load(f).get('trocando'))
    except (OSError, ValueError, AttributeError):
        return False


def desfazer_interrompida(m):
    """Troca que morreu no meio: o publicador volta a cortar e a máquina segue esperando o clique. Pede a trava de corte."""
    if not _trocando(m['id']):
        return False
    entrega.devolver(m['entrada']['canal'])
    os.remove(_marcador(m['id']))
    return True


def liberar(con, m, listar=live.listar):
    """O clique do dono: o publicador para de cortar, as lives antigas ficam como vistas e a máquina assume.

    Quem chama já segura a trava de corte. Falhou: o publicador volta a cortar e a máquina segue parada.
    Interrompida no meio: a próxima rodada devolve o corte ao publicador, ou o próximo clique refaz a troca do começo."""
    ident, canal = m['id'], m['entrada']['canal']
    if quando(ident):
        return 0
    if not m['entregar']:
        raise live.ErroLive('a entrega está desligada na ficha (entregar: false)')
    if not entrega.aceita_corte():
        raise live.ErroLive('o publicador instalado ainda não aceita corte')
    vistas = []                                     # da mais nova para a mais antiga

    def ver(origem):
        vistas.extend(listar(origem))
        return vistas
    trabalho.sincronizar(con, m, ver)               # demora e pode falhar: vem antes de mexer no publicador
    cortava = entrega.x3_ainda_corta(canal) or _trocando(ident)
    if cortava:
        _gravar(ident, {'trocando': True})
    try:
        x3 = entrega.assumir(canal)
        fora = _acertar(con, m, x3['feitas'], x3['pendentes'], cortava, _novas(vistas, x3['feitas']))
        _gravar(ident, {'em': db.agora(), 'cortes_repetidos': fora, 'lives_que_faltavam': x3['pendentes']})
    except Exception:
        if cortava:
            entrega.devolver(canal)                 # se nem isto der certo, 'trocando' fica gravado para o próximo clique
            os.remove(_marcador(ident))
        raise
    return fora


def _novas(vistas, feitas):
    """Lives mais novas que a última que o publicador conheceu: saíram depois que ele parou de cortar, à mão, antes do clique."""
    feitas, novas = set(feitas), []
    for l in vistas:
        if l['video_id'] in feitas:
            return set(novas)
        novas.append(l['video_id'])
    return set()                                    # ele não conhece nenhuma: nunca cortou este canal, a máquina começa de agora


def _acertar(con, m, feitas, pendentes, cortava, novas=()):
    """Refaz do zero a situação de cada live. Pode repetir. Devolve quantos cortes do ensaio sairiam repetidos."""
    feitas, pendentes = set(feitas), set(pendentes)
    con.execute('BEGIN IMMEDIATE')
    try:
        for v in pendentes:
            con.execute('INSERT OR IGNORE INTO lives(maquina,video_id,em) VALUES(?,?,?)', (m['id'], v, db.agora()))
        for l in con.execute('SELECT video_id FROM lives WHERE maquina=?', (m['id'],)).fetchall():
            v = l['video_id']
            # Se o publicador vinha cortando, live que ele não conhece acabou de sair. Se não vinha, a máquina começa de agora.
            falta = v in pendentes or v in novas or (cortava and v not in feitas)
            # Ensaio não conta como corte feito: a rodada corta de novo, troca a escolha antiga e avisa o publicador.
            con.execute("UPDATE lives SET status=?, tentativas=0, erro='', em=? WHERE maquina=? AND video_id=?",
                        ('pendente' if falta else 'anterior', '' if falta else db.agora(), m['id'], v))
            if falta:       # o ensaio não sai na frente do corte de verdade
                con.execute("UPDATE cortes SET status='substituido' WHERE maquina=? AND video_id=? AND status='pronto'", (m['id'], v))
        # Os dois cortaram a mesma live por assunto. Vale também para o descartado: 'Trazer de volta' não pode repetir.
        n = 0
        for c in con.execute("SELECT id,video_id,status FROM cortes WHERE maquina=? AND tipo='assunto' AND status IN ('pronto','descartado')", (m['id'],)).fetchall():
            if c['video_id'] in feitas:
                con.execute("UPDATE cortes SET status='reprovado', motivo=? WHERE id=?", (REPETIDO, c['id']))
                n += c['status'] == 'pronto'
        con.execute('COMMIT')
        return n
    except Exception:
        con.execute('ROLLBACK')
        raise
