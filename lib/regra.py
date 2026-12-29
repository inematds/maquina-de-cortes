"""Para onde vai cada corte. Só decide; não lê banco nem disco.

Regra do Nei (29/12/2026): o destino são os canais escolhidos e o mesmo vídeo não se repete em vários.
Cada corte sai em um canal só. Sem canal escolhido, sai no canal da própria live."""


def destino(saida, origem, combina=(), numero=0):
    """O canal deste corte, ou '' quando nenhum escolhido combina com o assunto.

    `combina`: canais do assunto, do melhor para o pior. `numero`: o do corte, para repartir sempre do mesmo jeito."""
    escolhidos = list(dict.fromkeys(saida.get('escolhidos') or [])) or [origem]
    if escolhidos == [origem]:
        return origem
    if saida.get('por_assunto'):
        return next((c for c in combina if c in escolhidos), '')
    return escolhidos[numero % len(escolhidos)]


def espera_assunto(saida, origem, combina):
    """O destino depende do assunto e ele ainda não foi classificado (combina vazio): o corte espera."""
    return bool(saida.get('por_assunto') and (saida.get('escolhidos') or [origem]) != [origem] and not combina)


def explica(saida, origem):
    e = saida.get('escolhidos') or []
    if not e or e == [origem]:
        return f'Todo corte sai no {origem}, o canal da própria live.'
    if len(e) == 1 and not saida.get('por_assunto'):
        return f'Todo corte sai no {e[0]}.'
    if saida.get('por_assunto'):
        return 'Cada corte sai em um canal só: o escolhido que mais combina com o assunto. Se nenhum combinar, ele espera você.'
    return 'Os cortes são repartidos entre os canais escolhidos, um canal para cada corte.'
