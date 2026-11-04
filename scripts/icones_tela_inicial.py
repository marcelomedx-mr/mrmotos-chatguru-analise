"""Ícones da tela inicial no estilo do do site (mrmotos.com.br/apple-touch-icon.png).

Mesma letra (Arial Bold, branca) e a mesma faixa do ícone do site, medida nele em 180 px: de y=154 na borda
esquerda a y=92 na direita, 15 px de espessura. A faixa fica atrás da letra e cada app tem a sua cor de fundo
para ser reconhecido de longe: Painel azul, Dossiê verde, IG Intel com o degradê do Instagram (lá a faixa é
azul-escura, a cor do site, porque a laranja some no degradê). Desenha em 1024 e reduz para cada tamanho.
"""
import math
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

LARANJA = (255, 107, 26)
TINTA = (11, 17, 31)          # fundo do ícone do site
BRANCO = (255, 255, 255)
FONTE = "C:/Windows/Fonts/arialbd.ttf"
G = 1024
E = G / 180                   # escala das medidas do ícone do site

# Degradê do Instagram: amarelo embaixo à esquerda, laranja, rosa, roxo e azul em cima à direita
INSTAGRAM = [(0.0, (254, 218, 117)), (0.25, (250, 126, 30)), (0.5, (214, 41, 118)),
             (0.75, (150, 47, 191)), (1.0, (79, 91, 213))]

# nome: (texto, altura das letras em px de 180, fundo, cor da faixa)
APPS = {
    "painel": ("P", 80, (16, 58, 140), LARANJA),
    "dossie": ("D", 80, (12, 84, 60), LARANJA),
    "ig": ("IG", 66, "instagram", TINTA),
}


def degrade(paradas):
    """Degradê na diagonal, do canto de baixo à esquerda para o de cima à direita."""
    pequeno = Image.new("RGB", (256, 256))
    px = pequeno.load()
    for y in range(256):
        for x in range(256):
            t = min(1.0, max(0.0, (x + (255 - y)) / 510))
            for (t0, c0), (t1, c1) in zip(paradas, paradas[1:]):
                if t <= t1:
                    k = (t - t0) / (t1 - t0) if t1 > t0 else 0
                    px[x, y] = tuple(round(a + (b - a) * k) for a, b in zip(c0, c1))
                    break
    return pequeno.resize((G, G), Image.BICUBIC)


def desenhar(texto, altura_letra, fundo, faixa):
    im = degrade(INSTAGRAM) if fundo == "instagram" else Image.new("RGB", (G, G), fundo)
    d = ImageDraw.Draw(im)
    # faixa primeiro, para ficar atrás da letra
    meio = 7.5 * E
    yl, yr = 154 * E, 92 * E
    d.polygon([(0, yl - meio), (G, yr - meio), (G, yr + meio), (0, yl + meio)], fill=faixa)
    alvo = altura_letra * E
    tam = int(alvo * 1.4)
    fonte = ImageFont.truetype(FONTE, tam)
    for _ in range(20):       # acerta o tamanho para a altura das maiúsculas
        x0, y0, x1, y1 = d.textbbox((0, 0), texto, font=fonte)
        if abs((y1 - y0) - alvo) < 2:
            break
        tam = int(tam * alvo / (y1 - y0))
        fonte = ImageFont.truetype(FONTE, tam)
    x0, y0, x1, y1 = d.textbbox((0, 0), texto, font=fonte)
    cx, cy = 91 * E, 80 * E
    d.text((cx - (x0 + x1) / 2, cy - (y0 + y1) / 2), texto, font=fonte, fill=BRANCO)
    return im


def main(saida):
    saida = Path(saida)
    saida.mkdir(parents=True, exist_ok=True)
    for nome, args in APPS.items():
        grande = desenhar(*args)
        for lado in (32, 180, 192, 512):
            grande.resize((lado, lado), Image.LANCZOS).save(saida / f"{nome}-{lado}.png", optimize=True)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
