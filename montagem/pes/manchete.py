"""Manchete de capa de revista: letra condensada enorme, em maiúsculas e uma cor só, desenhada em PNG com a medida exata.

Opcional: só vale quando a marca tem o bloco "manchete"; sem ele, o título segue o desenho da R20."""
import math
from PIL import Image, ImageDraw, ImageFilter, ImageFont

LARGURA = 940
PISO = 20                   # palavra muito comprida desce da menor letra da marca até aqui, em vez de ficar sem vídeo
FACE = 302                  # rosto na divisão tela+camera quando há folga


def fonte(m, raiz, tam):
    return ImageFont.truetype(str(raiz / m['manchete']['fonte']), tam)


def quebrar(texto, f):
    """Uma ou duas linhas, as mais equilibradas. None se não couber na largura."""
    p = texto.upper().split()
    opcoes = [[' '.join(p[:i]), ' '.join(p[i:])] for i in range(1, len(p))] or [[' '.join(p)]]
    melhor = min(opcoes, key=lambda ls: max(f.getlength(t) for t in ls))
    return melhor if max(f.getlength(t) for t in melhor) <= LARGURA else None


def compor(texto, m, raiz, tam):
    """Medidas reais das letras, com acento e cedilha. None se não couber em duas linhas."""
    f = fonte(m, raiz, tam)
    linhas = quebrar(texto, f)
    if not linhas:
        return None
    y0, vao = math.ceil(1920 * m['area_segura']['topo']), round(tam * .1)
    y, bases, x0, x1 = y0, [], 1080, 0
    for t in linhas:
        e, topo, d, baixo = f.getbbox(t, anchor='ls')
        bases.append(y - topo)
        y += baixo - topo + vao
        x0, x1 = min(x0, (1080 - (d - e)) / 2), max(x1, (1080 + (d - e)) / 2)
    return {'linhas': linhas, 'tamanho': tam, 'bases': bases, 'fim': y - vao,
            'caixa': [math.floor(x0), y0, math.ceil(x1 - x0), y - vao - y0]}


def opcoes(texto, m, raiz):
    """Da maior letra para a menor."""
    menor, maior = m['manchete'].get('tamanho', [96, 170])
    for tam in range(maior, min(menor, PISO) - 1, -2):
        r = compor(texto, m, raiz, tam)
        if r:
            yield r


def rostos(m):
    """Primeiro o rosto grande; encolhe até o mínimo da marca para dar altura à letra."""
    return range(FACE, m['manchete'].get('rosto_min', FACE) - 1, -4)


def desenhar(r, m, raiz, destino):
    """Letra lisa com sombra e um escurecido que some para baixo; sem tarja."""
    f, alto = fonte(m, raiz, r['tamanho']), r['fim'] + 90
    fundo = tuple(int(m['cores']['fundo'].lstrip('#')[i:i + 2], 16) for i in (0, 2, 4))
    faixa = Image.new('L', (1, alto))
    for y in range(alto):
        faixa.putpixel((0, y), round(205 * min(1, max(0, (alto - y) / (alto * .55)))))
    arte = Image.new('RGBA', (1080, alto), fundo + (0,))
    arte.putalpha(faixa.resize((1080, alto)))
    sombra = Image.new('RGBA', arte.size, (0, 0, 0, 0))
    letras = Image.new('RGBA', arte.size, (0, 0, 0, 0))
    ds, dl = ImageDraw.Draw(sombra), ImageDraw.Draw(letras)
    for t, base in zip(r['linhas'], r['bases']):
        e, _, d, _ = f.getbbox(t, anchor='ls')
        x = (1080 - (d - e)) / 2 - e
        ds.text((x, base + 5), t, font=f, fill=(0, 0, 0, 255), anchor='ls', stroke_width=5, stroke_fill=(0, 0, 0, 255))
        dl.text((x, base), t, font=f, fill=m['manchete'].get('cor', '#FFFFFF'), anchor='ls')
    arte.alpha_composite(sombra.filter(ImageFilter.GaussianBlur(9)))
    arte.alpha_composite(letras)
    destino.parent.mkdir(parents=True, exist_ok=True)
    arte.save(destino)
    return destino
