"""Diz em que canais cada corte combina, pelo público escrito na ficha. Quem decide o destino é a regra."""
import os

from . import ia
from .config import RAIZ


def combinar(cortes, canais, registro=None):
    """{id do corte: [canais, do melhor para o pior]}. Canal que não está na ficha é ignorado.
    Corte que a IA não respondeu fica fora do resultado: continua esperando, não vira "nenhum combina"."""
    if not cortes or not canais:
        return {}
    with open(os.path.join(RAIZ, 'prompts/canal.txt'), encoding='utf-8') as f:
        pedido = f.read()
    pedido += '\nCANAIS:\n' + '\n'.join(f'- {c}: {publico or "público não informado"}' for c, publico in canais.items())
    pedido += '\n\nVÍDEOS:\n' + '\n'.join(f"{c['id']}. {c['titulo']} — {c['descricao'][:300]}" for c in cortes)
    d = ia.pedir('canal', pedido, registro).get('cortes')
    if not isinstance(d, dict):
        raise ia.ErroIA('canal: a resposta veio sem a lista cortes')
    return {c['id']: [x for x in dict.fromkeys(d[str(c['id'])]) if x in canais] for c in cortes if isinstance(d.get(str(c['id'])), list)}
