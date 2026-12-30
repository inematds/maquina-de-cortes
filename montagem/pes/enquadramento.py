"""Mede a pessoa no trecho, mantendo o recorte e o zoom fixos no render."""
import cv2
import numpy as np
from .rostos import Detector, mediana


BORDA = .72         # medido em 7 cortes: borda real de 0,75 para cima; parede e móvel até 0,65


def so_a_webcam(video, lay, c):
    """A caixa da webcam é estimada pelo rosto e pode pegar uma tira da tela ao lado. Corta na borda reta e fixa que houver
    entre a caixa e o rosto; sem borda clara, fica a estimativa."""
    x, y, w, h = map(int, lay['camera'])
    fx, _, fw, _ = lay['rosto_medio']
    captura, quadros = cv2.VideoCapture(str(video)), []
    try:
        for f in np.linspace(.03, .95, 9):
            captura.set(cv2.CAP_PROP_POS_MSEC, (c['s']+f*(c['e']-c['s']))*1000)
            ok, q = captura.read()
            if ok:
                quadros.append(cv2.cvtColor(q[y:y+h, x:x+w], cv2.COLOR_BGR2GRAY).astype(float))
    finally:
        captura.release()
    if len(quadros) < 5:
        return lay
    # A média dos quadros apaga o que se mexe; na borda fica um degrau, mesmo leve, em quase toda a altura.
    media = np.mean(quadros, axis=0)
    degrau = (abs(media[:, 2:]-media[:, :-2]) > 2.5).mean(axis=0)
    esq, dire = 0, w
    ate, de = int(fx-x-.35*fw), int(fx-x+1.35*fw)
    fortes = [i for i in range(2, max(2, ate)) if degrau[i] >= BORDA]
    if fortes:
        esq = max(fortes)+3
    fortes = [i for i in range(de, w-4) if degrau[i] >= BORDA]
    if fortes:
        dire = min(fortes)-1
    return dict(lay, camera=[x+esq, y, dire-esq, h]) if dire-esq >= 2.2*fw else lay


def medir_camera(video, lay, c, segundos_titulo):
    x, y, w, h = lay['camera']
    captura = cv2.VideoCapture(str(video))
    detector = Detector()
    faces, topos, bases = [], [], []
    try:
        for t in np.arange(0, c['e']-c['s'], .5):
            captura.set(cv2.CAP_PROP_POS_MSEC, (c['s']+t)*1000)
            ok, q = captura.read()
            if not ok:
                raise ValueError('Falha ao medir enquadramento da webcam.')
            candidatas = [f for f in detector.detectar(q)
                          if x <= f[0] and y <= f[1]
                          and f[0]+f[2] <= x+w and f[1]+f[3] <= y+h]
            if candidatas:
                face = candidatas[0]
                faces.append(face)
                bases.append(face[1]+face[3])
                if t < segundos_titulo:
                    topos.append(face[1]-.25*face[3])
    finally:
        captura.release()
    if not faces or not topos:
        raise ValueError('Sem rosto suficiente para enquadrar o título com segurança.')
    return dict(lay, rosto_medio=mediana(faces),
                cabelo_min=min(topos), queixo_max=max(bases))
