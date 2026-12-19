"""Gráficos em SVG puro do boletim (sem JavaScript: funcionam na tela, na impressão e em PDF) e o mapa dos bairros."""
from functools import lru_cache
from math import cos, floor, log10, radians

from . import models as m

AZUL, AZUL2, CLARO, VERM, CINZA, TINTA, VERDE = '#0027a2', '#3866ae', '#b7ccfc', '#ac304e', '#8a97ad', '#182746', '#0a8f7a'
MESES = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez']


def n(v):
    return f'{round(v):,}'.replace(',', '.')


def curto(v):
    a = abs(v)
    s = f'{a / 1000:.1f}'.replace('.', ',').rstrip('0').rstrip(',') + ' mil' if a >= 10000 else n(a)
    return ('−' if v < 0 else '') + s


def mes_rotulo(mes):
    a, mm = mes.split('-')
    return f'{MESES[int(mm) - 1]}/{a[2:]}'


def _escala(vmin, vmax, passos=4):
    """Limites 'redondos' para o eixo."""
    if vmax == vmin:
        vmax = vmin + 1
    bruto = (vmax - vmin) / passos
    mag = 10 ** (len(str(int(bruto))) - 1) if bruto >= 1 else 10 ** floor(log10(bruto))
    for k in (1, 2, 2.5, 5, 10):
        if bruto <= k * mag:
            passo = k * mag
            break
    lo = (vmin // passo) * passo
    hi = -(-vmax // passo) * passo
    return lo, hi, passo


def _svg(w, h, corpo, titulo=''):
    return (f'<svg class="graf" viewBox="0 0 {w} {h}" role="img" aria-label="{titulo}" xmlns="http://www.w3.org/2000/svg">'
            f'<title>{titulo}</title>{corpo}</svg>')


def _eixo_y(lo, hi, passo, x0, x1, y0, y1, fmt=curto):
    out = []
    v = lo
    while v <= hi + 1e-9:
        y = y1 - (v - lo) / (hi - lo) * (y1 - y0)
        out.append(f'<line x1="{x0}" x2="{x1}" y1="{y:.1f}" y2="{y:.1f}" stroke="{"#9aa7bf" if v == 0 else "#e2e8f4"}" stroke-width="{1.2 if v == 0 else 1}"/>'
                   f'<text x="{x0 - 6}" y="{y + 4:.1f}" text-anchor="end" class="eixo">{fmt(v)}</text>')
        v += passo
    return ''.join(out)


def linha_area(rotulos, series, w=640, h=210, passo_rotulo=3, fmt=curto, zero=True):
    """series: [(nome, valores, cor, area?)]; None interrompe a linha."""
    ml, mr, mt, mb = 52, 12, 14, 26
    x0, x1, y0, y1 = ml, w - mr, mt, h - mb
    vals = [v for _, vs, _, _ in series for v in vs if v is not None]
    if not vals:
        return ''
    lo, hi, passo = _escala(min(0, min(vals)), max(0, max(vals))) if zero else _escala(min(vals), max(vals))
    N = len(rotulos)
    X = lambda i: x0 + (x1 - x0) * (i / max(N - 1, 1))
    Y = lambda v: y1 - (v - lo) / (hi - lo) * (y1 - y0)
    o = [_eixo_y(lo, hi, passo, x0, x1, y0, y1, fmt)]
    for i, r in enumerate(rotulos):
        if (N - 1 - i) % passo_rotulo == 0:
            o.append(f'<text x="{X(i):.1f}" y="{h - 8}" text-anchor="{"end" if i == N - 1 else "middle"}" class="eixo">{r}</text>')
    for nome, vs, cor, area in series:
        pts = [(X(i), Y(v)) for i, v in enumerate(vs) if v is not None]
        if len(pts) < 2:
            continue
        d = 'M' + ' L'.join(f'{x:.1f},{y:.1f}' for x, y in pts)
        if area:
            o.append(f'<path d="{d} L{pts[-1][0]:.1f},{Y(0):.1f} L{pts[0][0]:.1f},{Y(0):.1f} Z" fill="{cor}" opacity=".13"/>')
        o.append(f'<path d="{d}" fill="none" stroke="{cor}" stroke-width="2.6" stroke-linejoin="round" stroke-linecap="round"/>')
        x, y = pts[-1]
        o.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="#fff" stroke="{cor}" stroke-width="2.4"/>')
    return _svg(w, h, ''.join(o), 'Gráfico de linha')


def barras(rotulos, series, w=640, h=210, passo_rotulo=1, ultimo_parcial=False):
    """Barras agrupadas. series: [(nome, valores, cor)]."""
    ml, mr, mt, mb = 52, 12, 14, 26
    x0, x1, y0, y1 = ml, w - mr, mt, h - mb
    vals = [v for _, vs, _ in series for v in vs if v is not None]
    if not vals:
        return ''
    lo, hi, passo = _escala(min(0, min(vals)), max(0, max(vals)))
    N, S = len(rotulos), len(series)
    faixa = (x1 - x0) / N
    larg = faixa * 0.72 / S
    Y = lambda v: y1 - (v - lo) / (hi - lo) * (y1 - y0)
    o = [_eixo_y(lo, hi, passo, x0, x1, y0, y1)]
    for i, r in enumerate(rotulos):
        cx = x0 + faixa * (i + .5)
        if (N - 1 - i) % passo_rotulo == 0:
            o.append(f'<text x="{cx:.1f}" y="{h - 8}" text-anchor="middle" class="eixo">{r}</text>')
        for k, (_, vs, cor) in enumerate(series):
            v = vs[i]
            if v is None:
                continue
            bx = cx - (S * larg) / 2 + k * larg
            ya, yb = sorted((Y(v), Y(0)))
            o.append(f'<rect x="{bx:.1f}" y="{ya:.1f}" width="{larg - 1.2:.1f}" height="{max(yb - ya, .8):.1f}" rx="1.5" fill="{cor}"'
                     f'{" opacity=\".45\"" if ultimo_parcial and i == N - 1 else ""}/>')
    return _svg(w, h, ''.join(o), 'Gráfico de barras')


def barras_div(itens, w=640, linha=26, cor_pos=AZUL2, cor_neg=VERM, fmt=None, ml=230):
    """Barras horizontais divergentes: itens = [(rótulo, valor)], já ordenados."""
    if not itens:
        return ''
    mr = 54
    fmt = fmt or (lambda v: ('+' if v > 0 else '') + n(v).replace('-', '−'))
    h = linha * len(itens) + 8
    pos = max([x for _, x in itens if x > 0], default=0)
    neg = max([-x for _, x in itens if x < 0], default=0)
    folga = 52  # espaço para o número ao lado das barras negativas
    larg = w - ml - mr - (folga if neg else 0)
    esc = larg / ((pos + neg) or 1)
    zero = ml + (folga if neg else 0) + neg * esc
    o = [f'<line x1="{zero:.1f}" x2="{zero:.1f}" y1="2" y2="{h - 2}" stroke="#9aa7bf"/>']
    for i, (r, v) in enumerate(itens):
        y = 4 + i * linha
        c = max(abs(v) * esc, 1.5)
        bx = zero if v >= 0 else zero - c
        o.append(f'<text x="{ml - 8}" y="{y + 16}" text-anchor="end" class="rot">{r}</text>'
                 f'<rect x="{bx:.1f}" y="{y + 4}" width="{c:.1f}" height="16" rx="3" fill="{cor_pos if v >= 0 else cor_neg}"/>'
                 f'<text x="{(bx + c + 6) if v >= 0 else (bx - 6):.1f}" y="{y + 17}" text-anchor="{"start" if v >= 0 else "end"}" class="val">{fmt(v)}</text>')
    return _svg(w, h, ''.join(o), 'Saldo de empregos por setor')


def barras_h(itens, w=560, linha=24, cor=AZUL2, fmt=None, ml=200, cores=None, mr=50):
    """Barras horizontais simples: itens = [(rótulo, valor)]."""
    if not itens:
        return ''
    fmt = fmt or n
    h = linha * len(itens) + 6
    vmax = max(v for _, v in itens) or 1
    o = []
    for i, (r, v) in enumerate(itens):
        y = 3 + i * linha
        c = max((w - ml - mr) * v / vmax, 2)
        o.append(f'<text x="{ml - 8}" y="{y + 15}" text-anchor="end" class="rot">{r}</text><rect x="{ml}" y="{y + 3}" width="{c:.1f}" height="15" rx="3" fill="{(cores[i] if cores else cor)}"/>'
                 f'<text x="{ml + c + 6:.1f}" y="{y + 15}" class="val">{fmt(v)}</text>')
    return _svg(w, h, ''.join(o), 'Barras')


# ------------------------------------------------------------------ mapa dos bairros
@lru_cache(maxsize=1)
def _contornos():
    """Caminhos SVG de todos os bairros num mesmo enquadramento (equiretangular corrigido pela latitude)."""
    feitos = []
    xs, ys = [], []
    for b in m.Bairro.objects.only('codigo', 'geometria'):
        g = b.geometria or {}
        polis = g['coordinates'] if g.get('type') == 'MultiPolygon' else [g['coordinates']] if g.get('type') == 'Polygon' else []
        feitos.append((b.codigo, polis))
        for p in polis:
            for anel in p:
                for lon, lat in anel:
                    xs.append(lon)
                    ys.append(lat)
    k = cos(radians(sum(ys) / len(ys)))
    x0, y1 = min(xs), max(ys)
    W = (max(xs) - x0) * k
    H = y1 - min(ys)
    esc = 1000 / max(W, H)
    caminhos = {}
    for cod, polis in feitos:
        d = ''
        for p in polis:
            for anel in p:
                d += 'M' + 'L'.join(f'{(lon - x0) * k * esc:.1f},{(y1 - lat) * esc:.1f}' for lon, lat in anel) + 'Z'
        caminhos[cod] = d
    return caminhos, (W * esc, H * esc)


def mapa(destaques=(), cor_base='#dbe5f7', cor_dest=AZUL, classe='mapa', so_destaque=False, contorno='#fff'):
    caminhos, (W, H) = _contornos()
    base = ''.join(f'<path d="{d}" fill="{cor_base}" stroke="{contorno}" stroke-width="1.2"/>' for c, d in caminhos.items() if c not in destaques)
    dest = ''.join(f'<path d="{caminhos[c]}" fill="{cor_dest}" stroke="#fff" stroke-width="2"/>' for c in destaques if c in caminhos)
    return f'<svg class="{classe}" viewBox="0 0 {W:.0f} {H:.0f}" aria-hidden="true" xmlns="http://www.w3.org/2000/svg">{"" if so_destaque else base}{dest}</svg>'


def capa():
    """Arte vetorial da capa, impressa como conteúdo mesmo sem fundos de página."""
    caminhos, (largura, altura) = _contornos()
    altura_mapa = 190 * altura / largura
    bairros = ''.join(f'<path d="{d}"/>' for d in caminhos.values())
    return (
        '<svg class="capa-mapa" width="210mm" height="297mm" viewBox="0 0 210 297" '
        'preserveAspectRatio="xMidYMid slice" aria-hidden="true" xmlns="http://www.w3.org/2000/svg">'
        '<defs><linearGradient id="gradiente-capa" x1="0%" y1="0%" x2="65%" y2="100%">'
        '<stop offset="0%" stop-color="#001670"/><stop offset="48%" stop-color="#0027a2"/>'
        '<stop offset="100%" stop-color="#3866ae"/></linearGradient></defs>'
        '<rect width="210" height="297" fill="url(#gradiente-capa)"/>'
        f'<g transform="translate(48 {307 - altura_mapa:.3f}) scale({190 / largura:.6f})" '
        f'fill="#fff" fill-opacity=".18" stroke="#fff" stroke-opacity=".25" stroke-width="1.2">{bairros}</g>'
        '</svg>'
    )


def forma(codigo, cor=AZUL, classe='forma'):
    """O contorno de um bairro sozinho, enquadrado nele mesmo."""
    caminhos, _ = _contornos()
    d = caminhos.get(codigo)
    if not d:
        return ''
    import re
    pares = [tuple(map(float, p.split(','))) for p in re.findall(r'-?\d+\.?\d*,-?\d+\.?\d*', d)]
    xs, ys = [p[0] for p in pares], [p[1] for p in pares]
    mx, my, Mx, My = min(xs), min(ys), max(xs), max(ys)
    pad = 12
    return (f'<svg class="{classe}" viewBox="{mx - pad:.0f} {my - pad:.0f} {Mx - mx + 2 * pad:.0f} {My - my + 2 * pad:.0f}" aria-hidden="true" xmlns="http://www.w3.org/2000/svg">'
            f'<path d="{d}" fill="{cor}" stroke="#fff" stroke-width="3" stroke-linejoin="round"/></svg>')
