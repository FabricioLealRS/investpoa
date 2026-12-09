// Telão 24h: vitrine do Invest POA para quem tem ou quer abrir uma empresa. Sempre em movimento; quem passa pode escolher assunto, atividade ou bairro,
// e o convite para acessar (QR code e endereço) fica sempre à vista.
// Só dados agregados por bairro (mesmas fontes das outras páginas). Dado ausente aparece como "sem informação", nunca como zero.
// Parâmetros opcionais na URL: ?cena=<segundos por cena> ?espera=<segundos até voltar ao automático>
(function () {
  'use strict';
  var D = window.DADOS, E = window.EMPREGO || {}, T = window.TERRITORIAL || {}, PT = window.POTENCIAL || {};
  var $ = function (id) { return document.getElementById(id); };
  if (!D || !D.bairros) {
    $('erro').hidden = false;
    setTimeout(function () { location.reload(); }, 60000);
    return;
  }

  // ------------------------------------------------------------------ utilidades
  var fmt = new Intl.NumberFormat('pt-BR'), fmt1 = new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 1 });
  var brl = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL', maximumFractionDigits: 0 });
  var SEM = 'sem informação';
  function ok(x) { return x !== null && x !== undefined && typeof x === 'number' && isFinite(x); }
  function esc(s) { return String(s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function num(v) { return ok(v) ? fmt.format(Math.round(v)) : SEM; }
  function dec(v) { return ok(v) ? fmt1.format(v) : SEM; }
  function reais(v) { return ok(v) ? brl.format(v) : SEM; }
  function pct(v) { return ok(v) ? fmt1.format(v) + '%' : SEM; }
  function compacto(v) { return v >= 100000 ? fmt1.format(v / 1000) + ' mil' : fmt.format(Math.round(v)); }
  function soma(a) { return a.reduce(function (s, x) { return s + (x || 0); }, 0); }
  function param(nome) { return new URLSearchParams(location.search).get(nome); }
  var CENA_MS = Math.max(3, +param('cena') || 12) * 1000, MANUAL_MS = Math.max(10, +param('espera') || 60) * 1000;
  var MIN_MORADORES = 500;  // abaixo disso as taxas por morador ficam instáveis
  var MESES = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];

  // ------------------------------------------------------------------ medidas por bairro
  var empB = E.bairros || {}, potB = PT.bairros || {}, faixas = PT.faixas_idade || [];
  var anos = T.anos || [], nAnos = anos.length, iFim = nAnos - 2, iIni = Math.max(0, iFim - 5);
  var terr = {};
  (T.bairros || []).forEach(function (b) { terr[b.c] = b; });
  var competencia = T.competencia || '';
  var rotuloComp = competencia ? MESES[+competencia.split('-')[1] - 1] + '/' + competencia.split('-')[0] : '';

  var bairros = D.bairros.features.map(function (f) {
    var p = f.properties, e = empB[p.codigo], x = potB[p.codigo] || {}, t = terr[p.codigo] || null, pop = p.populacao, area = p.area_km2;
    var emp = e ? (e.privados !== undefined ? e.privados : (e.vinculos !== undefined ? e.vinculos : null)) : null;
    var popOk = pop >= MIN_MORADORES;
    var b = { c: p.codigo, n: p.nome, f: f, p: p, pop: pop, area: area, renda: p.renda_media, ativas: p.ativas, ab12: p.aberturas_12m, idade: x.idade || null, emp: emp, t: t };
    b.empPor100 = popOk && ok(emp) ? 100 * emp / pop : null;
    b.empresasMil = popOk && ok(p.ativas) ? 1000 * p.ativas / pop : null;
    b.abMil = popOk && ok(p.aberturas_12m) ? 1000 * p.aberturas_12m / pop : null;
    b.cresc = t && t.est && t.est[iIni] >= 30 ? 100 * (Math.pow(t.est[iFim] / t.est[iIni], 1 / (iFim - iIni)) - 1) : null;
    return b;
  });
  var porCodigo = {};
  bairros.forEach(function (b) { porCodigo[b.c] = b; });
  var alfabetica = bairros.slice().sort(function (a, b) { return a.n.localeCompare(b.n, 'pt-BR'); });

  function razao(num, den) {
    var a = 0, d = 0;
    bairros.forEach(function (x) { var n = num(x), m = den(x); if (ok(n) && ok(m)) { a += n; d += m; } });
    return d ? a / d : null;
  }
  var cidade = {
    pop: soma(bairros.map(function (b) { return b.pop; })),
    renda: D.resumo.renda_media_cidade || null,
    ativas: D.resumo.total_ativas, semBairro: D.resumo.ativas_sem_bairro,
    ab12: soma(bairros.map(function (b) { return ok(b.ab12) ? b.ab12 : 0; })),
    empresasMil: razao(function (b) { return ok(b.ativas) ? 1000 * b.ativas : null; }, function (b) { return b.pop; }),
    abMil: razao(function (b) { return ok(b.ab12) ? 1000 * b.ab12 : null; }, function (b) { return b.pop; }),
    empPor100: razao(function (b) { return ok(b.emp) ? 100 * b.emp : null; }, function (b) { return ok(b.emp) ? b.pop : null; }),
    idade: faixas.map(function (_, i) { return soma(bairros.map(function (b) { return b.idade ? b.idade[i] : 0; })); }),
    secoes: {}
  };
  bairros.forEach(function (b) { Object.keys(b.p.secoes || {}).forEach(function (s) { cidade.secoes[s] = (cidade.secoes[s] || 0) + b.p.secoes[s]; }); });
  var tEst = new Array(nAnos).fill(0);
  bairros.forEach(function (b) { if (b.t) b.t.est.forEach(function (v, i) { tEst[i] += v || 0; }); });
  cidade.cresc = tEst[iIni] ? 100 * (Math.pow(tEst[iFim] / tEst[iIni], 1 / (iFim - iIni)) - 1) : null;

  // Camadas do mapa: o que pintar. Atividade = mesma subclasse da CNAE; contagem de empresas ativas por bairro.
  var ab = D.atividades_bairro || {}, totAtiv = {};
  Object.keys(ab).forEach(function (c) { Object.keys(ab[c]).forEach(function (a) { totAtiv[a] = (totAtiv[a] || 0) + ab[c][a]; }); });
  var NOME_CURTO = { '7319002': 'Promoção de vendas', '9602501': 'Cabeleireiros e manicures', '8219999': 'Apoio administrativo', '4781400': 'Roupas e acessórios',
    '8599604': 'Cursos profissionais', '6911701': 'Advocacia', '8211300': 'Serviços de escritório', '8599699': 'Outros cursos', '4399103': 'Obras de alvenaria',
    '9602502': 'Estética e beleza', '5611201': 'Restaurantes', '7020400': 'Consultoria empresarial', '8230001': 'Feiras e eventos', '8630503': 'Consultas médicas' };
  function nomeAtiv(c) { var n = NOME_CURTO[c] || (D.cnaes || {})[c] || c; return n.length > 34 ? n.slice(0, 33) + '…' : n; }
  var ATIVS = Object.keys(totAtiv).sort(function (x, y) { return totAtiv[y] - totAtiv[x]; }).filter(function (c) { return NOME_CURTO[c]; }).slice(0, 8);
  var CAMADAS = { todas: { id: 'todas', t: 'Empresas ativas por bairro', c: 'Empresas', f: num, v: function (b) { return b.ativas; } },
    ab12: { id: 'ab12', t: 'Empresas abertas em 12 meses (inclui MEI)', c: 'Abertas em 12 meses', f: num, v: function (b) { return b.ab12; } },
    renda: { id: 'renda', t: 'Renda média do responsável pelo domicílio', c: 'Renda', f: reais, v: function (b) { return b.renda; } } };
  ATIVS.forEach(function (c) {
    CAMADAS[c] = { id: c, t: 'Empresas ativas: ' + nomeAtiv(c), c: nomeAtiv(c), f: num, v: function (b) { return ab[b.c] ? (ab[b.c][c] || 0) : null; } };
  });
  var camada = CAMADAS.todas;
  function valor(b, cam) { return (cam || camada).v(b); }

  var rankCache = {};
  function ranking(id) {
    var cam = CAMADAS[id];
    return rankCache[id] || (rankCache[id] = bairros.filter(function (b) { return ok(cam.v(b)); }).sort(function (a, b) { return cam.v(b) - cam.v(a); }));
  }

  // ------------------------------------------------------------------ mapa em canvas: câmera cinematográfica (sem dependência de internet)
  var cv = $('mapa'), cx = cv.getContext('2d'), W = 0, H = 0, dpr = 1, rem = 20;
  var polos = [], todos = null, corDe = [], corPara = [], fade = 1;
  var RAMPA = ['#e6effe', '#c6d8f5', '#8daee6', '#4e78c0', '#204f9d'], COR_SEM = '#e9edf5';  // mesma escala das outras páginas
  function rgb(h) { return [parseInt(h.slice(1, 3), 16), parseInt(h.slice(3, 5), 16), parseInt(h.slice(5, 7), 16)]; }
  var RGB = RAMPA.map(rgb), RGB_SEM = rgb(COR_SEM);
  var limites = {};
  function lim(k) {
    if (limites[k]) return limites[k];
    var v = ranking(k).map(function (b) { return CAMADAS[k].v(b); }).reverse(), q = [];
    for (var i = 1; i < 5; i++) q.push(v[Math.floor(i * v.length / 5)]);
    return (limites[k] = q);
  }
  function classe(k, v) {
    if (!ok(v)) return -1;
    var q = lim(k), c = 0;
    for (var i = 0; i < q.length; i++) if (v >= q[i]) c = i + 1;
    return c;
  }
  function coresDa(id) { return bairros.map(function (b) { var i = classe(id, CAMADAS[id].v(b)); return i < 0 ? RGB_SEM : RGB[i]; }); }

  // Projeção equiretangular corrigida pela latitude.
  var minX = 1e9, maxX = -1e9, minY = 1e9, maxY = -1e9;
  var latMedia = -30.05, kx = Math.cos(latMedia * Math.PI / 180);
  function aneis(g) { return g.type === 'Polygon' ? [g.coordinates] : g.coordinates; }
  bairros.forEach(function (b) {
    b.partes = aneis(b.f.geometry).map(function (pl) {
      return pl.map(function (anel) {
        return anel.map(function (pt) {
          var x = pt[0] * kx, y = -pt[1];
          if (x < minX) minX = x; if (x > maxX) maxX = x; if (y < minY) minY = y; if (y > maxY) maxY = y;
          return [x, y];
        });
      });
    });
  });

  var cam = { x: 0, y: 0, k: 1, a: 0 }, focoI = -1, planoIdx = -1, tFoco = 0, tVoo = 9999, dim = 0, subida = 0, chegou = false, sobreI = null;
  var particulas = [], ondas = [], brilhos = [], proxOnda = 0, proxBrilho = 0, plano = [];

  function ajustarMapa() {
    var r = cv.getBoundingClientRect();
    if (r.width < 10) return;
    rem = parseFloat(getComputedStyle(document.documentElement).fontSize) || 20;
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    W = r.width; H = r.height;
    cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr);
    var ml = .8 * rem, mt = 5.6 * rem, mb = 4.6 * rem;
    var esc_ = Math.min((W - 2 * ml) / (maxX - minX), (H - mt - mb) / (maxY - minY));
    var ox = (W - esc_ * (maxX - minX)) / 2 - esc_ * minX, oy = mt + (H - mt - mb - esc_ * (maxY - minY)) / 2 - esc_ * minY;
    todos = new Path2D();
    polos = bairros.map(function (b) {
      var path = new Path2D(), melhor = 0, cxm = 0, cym = 0, x0b = 1e9, x1b = -1e9, y0b = 1e9, y1b = -1e9;
      b.partes.forEach(function (pl) {
        pl.forEach(function (anel, idx) {
          anel.forEach(function (pt, i) {
            var x = ox + esc_ * pt[0], y = oy + esc_ * pt[1];
            if (i) path.lineTo(x, y); else path.moveTo(x, y);
            if (idx === 0) { if (x < x0b) x0b = x; if (x > x1b) x1b = x; if (y < y0b) y0b = y; if (y > y1b) y1b = y; }
          });
          path.closePath();
          if (idx === 0) {  // centroide do maior anel externo
            var a = 0, sx = 0, sy = 0;
            for (var i = 0; i < anel.length - 1; i++) {
              var xa = anel[i][0], ya = anel[i][1], xb = anel[i + 1][0], yb = anel[i + 1][1], cr = xa * yb - xb * ya;
              a += cr; sx += (xa + xb) * cr; sy += (ya + yb) * cr;
            }
            if (Math.abs(a) > melhor && a) { melhor = Math.abs(a); cxm = sx / (3 * a); cym = sy / (3 * a); }
          }
        });
      });
      todos.addPath(path);
      var bw = Math.max(8, x1b - x0b), bh = Math.max(8, y1b - y0b);
      return { b: b, path: path, x: ox + esc_ * cxm, y: oy + esc_ * cym, kFoco: Math.max(2.2, Math.min(9, .42 * Math.min(W / bw, (H - 7 * rem) / bh))) };
    });
    cam.x = W / 2; cam.y = H / 2;
    if (!corPara.length) { corPara = coresDa(camada.id); corDe = corPara; }
  }

  // ---- câmera: voa até cada bairro de que a cena fala, gira, sobe o bairro em 3D e solta partículas
  function matriz() {
    var c = Math.cos(cam.a) * cam.k, s = Math.sin(cam.a) * cam.k;
    return { a: c, b: s, c: -s, d: c, e: W / 2 - (c * cam.x - s * cam.y), f: H / 2 - (s * cam.x + c * cam.y) };
  }
  function paraTela(m, x, y) { return [m.a * x + m.c * y + m.e, m.b * x + m.d * y + m.f]; }
  function definir(m, dy) { cx.setTransform(m.a * dpr, m.b * dpr, m.c * dpr, m.d * dpr, m.e * dpr, (m.f + (dy || 0)) * dpr); }

  function aoFocar(i) {
    planoIdx = i;
    if (i >= 0 && plano[i]) { focoI = bairros.indexOf(plano[i].b); tFoco = 0; subida = 0; chegou = false; tVoo = 0; }
    else { focoI = -1; tVoo = 0; }
    Array.prototype.forEach.call(document.querySelectorAll('.barra[data-c]'), function (el) {
      el.classList.toggle('foco', i >= 0 && !!plano[i] && el.dataset.c === plano[i].b.c);
    });
  }
  function explodir(sx, sy) {
    for (var i = 0; i < 38; i++) {
      var ang = Math.random() * 6.2832, v = 60 + Math.random() * 220;
      particulas.push({ x: sx, y: sy, vx: Math.cos(ang) * v, vy: Math.sin(ang) * v, t: 0, vida: .9 + Math.random() * .9, r: 1.5 + Math.random() * 3, cor: Math.random() < .5 ? '#f2a900' : '#0027a2' });
    }
    ondas.push({ x: sx, y: sy, t: 0, vida: 1.3, forte: true }, { x: sx, y: sy, t: -.25, vida: 1.3, forte: true });
  }

  function passoCamera(dt, now) {
    var dec = est.decorrido, n = plano.length, i = -1;
    if (n) { var ini = 1300, fim = est.dur - 900, slot = (fim - ini) / n; if (dec >= ini && dec < fim) i = Math.min(n - 1, Math.floor((dec - ini) / slot)); }
    if (i !== planoIdx) aoFocar(i);
    var f = 1 - Math.exp(-dt / 1000 * 2.3), tx, ty, tk, ta;
    if (focoI >= 0 && polos[focoI]) {
      var p = polos[focoI]; tk = p.kFoco; tx = p.x; ty = p.y - .05 * H / tk; ta = (planoIdx % 2 ? .16 : -.16);
    } else {
      tx = W / 2 + Math.sin(now / 9000) * W * .03; ty = H / 2 + Math.cos(now / 11000) * H * .02; tk = 1.06 + .05 * Math.sin(now / 7000); ta = .035 * Math.sin(now / 8000);
    }
    tVoo += dt;
    if (tVoo < 1500) tk *= 1 - .38 * Math.sin(Math.PI * tVoo / 1500);  // recua no meio do voo e mergulha no destino
    cam.x += (tx - cam.x) * f; cam.y += (ty - cam.y) * f; cam.a += (ta - cam.a) * f; cam.k *= Math.pow(tk / cam.k, f);
    dim += ((focoI >= 0 ? 1 : 0) - dim) * (1 - Math.exp(-dt / 300));
    if (focoI >= 0) { tFoco += dt; subida = Math.min(1, subida + dt / 900); }
    if (fade < 1) fade = Math.min(1, fade + dt / 1400);
    if (focoI >= 0 && !chegou && tFoco > 900) { chegou = true; var q0 = paraTela(matriz(), polos[focoI].x, polos[focoI].y); explodir(q0[0], q0[1]); }
    particulas = particulas.filter(function (q) { q.t += dt / 1000; q.x += q.vx * dt / 1000; q.y += q.vy * dt / 1000; q.vx *= .975; q.vy *= .975; return q.t < q.vida; });
    ondas = ondas.filter(function (o) { o.t += dt / 1000; return o.t < o.vida; });
    if (now > proxOnda && focoI < 0 && polos.length) {  // ondas de choque ao acaso quando a câmera está aberta
      var pp = polos[Math.floor(Math.random() * polos.length)], qq = paraTela(matriz(), pp.x, pp.y);
      ondas.push({ x: qq[0], y: qq[1], t: 0, vida: 2.4 }); proxOnda = now + 900;
    }
    if (now > proxBrilho && polos.length) { brilhos.push({ i: Math.floor(Math.random() * polos.length), t0: now }); proxBrilho = now + 380; }
    brilhos = brilhos.filter(function (x) { return now - x.t0 < 2000; });
  }

  function mistura(i) {
    var a = corDe[i], b = corPara[i];
    return 'rgb(' + Math.round(a[0] + (b[0] - a[0]) * fade) + ',' + Math.round(a[1] + (b[1] - a[1]) * fade) + ',' + Math.round(a[2] + (b[2] - a[2]) * fade) + ')';
  }
  function desenharMapa(now) {
    if (!polos.length) return;
    cx.setTransform(1, 0, 0, 1, 0, 0); cx.clearRect(0, 0, cv.width, cv.height);
    var m = matriz(), i, p;
    definir(m); cx.lineJoin = 'round';
    cx.lineWidth = 1 / cam.k; cx.strokeStyle = '#ffffff';
    for (i = 0; i < polos.length; i++) {
      if (i === focoI) continue;
      cx.globalAlpha = 1 - .62 * dim;
      cx.fillStyle = mistura(i); cx.fill(polos[i].path, 'evenodd'); cx.stroke(polos[i].path);
    }
    cx.globalAlpha = 1;
    // faixa de luz que atravessa a cidade (recortada pelo contorno)
    cx.save(); cx.clip(todos, 'evenodd'); cx.setTransform(dpr, 0, 0, dpr, 0, 0);
    var s = ((now / 13000) % 1) * (W + H + 300) - 150, g = cx.createLinearGradient(s - 90, 0, s + 90, 90);
    g.addColorStop(0, 'rgba(0,39,162,0)'); g.addColorStop(.5, 'rgba(0,39,162,.14)'); g.addColorStop(1, 'rgba(0,39,162,0)');
    cx.fillStyle = g; cx.fillRect(0, 0, W, H); cx.restore();
    // bairros que acendem ao acaso
    definir(m);
    brilhos.forEach(function (x) {
      var a = Math.sin(Math.PI * (now - x.t0) / 2000);
      cx.fillStyle = 'rgba(0,39,162,' + (.24 * a * (1 - dim)).toFixed(3) + ')'; cx.fill(polos[x.i].path, 'evenodd');
    });
    if (sobreI !== null && polos[sobreI] && sobreI !== focoI) {
      cx.fillStyle = 'rgba(0,39,162,.2)'; cx.fill(polos[sobreI].path, 'evenodd'); cx.strokeStyle = '#0027a2'; cx.lineWidth = 2 / cam.k; cx.stroke(polos[sobreI].path);
    }
    // o bairro em foco sobe como um bloco 3D, com a luz do destaque
    if (focoI >= 0 && polos[focoI]) {
      p = polos[focoI];
      var altura = (.9 * rem + .25 * rem * Math.sin(now / 500)) * (1 - Math.pow(1 - subida, 3)) * Math.min(1.4, .45 + cam.k / 5), camadas = 10;
      for (i = camadas; i >= 1; i--) {
        definir(m, i / camadas * altura);
        cx.fillStyle = i === camadas ? '#0a1c63' : '#12308f'; cx.strokeStyle = '#0a1c63'; cx.lineWidth = 1 / cam.k;
        cx.fill(p.path, 'evenodd'); cx.stroke(p.path);
      }
      definir(m);
      var pulso = .5 + .5 * Math.sin(now / 320);
      cx.save(); cx.shadowColor = '#f2a900'; cx.shadowBlur = 14 + 14 * pulso;
      cx.fillStyle = mistura(focoI); cx.fill(p.path, 'evenodd'); cx.restore();
      cx.fillStyle = 'rgba(255,255,255,' + (.42 + .2 * pulso).toFixed(3) + ')'; cx.fill(p.path, 'evenodd');
      cx.strokeStyle = '#f2a900'; cx.lineWidth = 3.4 / cam.k; cx.stroke(p.path);
    }
    cx.setTransform(dpr, 0, 0, dpr, 0, 0);
    // ondas de choque
    ondas.forEach(function (o) {
      if (o.t < 0) return;
      var f = o.t / o.vida;
      cx.strokeStyle = (o.forte ? 'rgba(242,169,0,' : 'rgba(0,39,162,') + (.55 * (1 - f)).toFixed(3) + ')'; cx.lineWidth = o.forte ? 3 : 2;
      cx.beginPath(); cx.arc(o.x, o.y, 6 + f * (o.forte ? 150 : 90), 0, 6.2832); cx.stroke();
    });
    // anel de mira girando em volta do bairro, e o letreiro com o número
    if (focoI >= 0 && polos[focoI]) {
      var q = paraTela(m, polos[focoI].x, polos[focoI].y), pl = plano[planoIdx], r = 2.2 * rem + .25 * rem * Math.sin(now / 400);
      var ent = Math.min(1, tFoco / 700);
      cx.save(); cx.translate(q[0], q[1]); cx.rotate(now / 900);
      cx.strokeStyle = 'rgba(0,39,162,' + (.8 * ent).toFixed(3) + ')'; cx.lineWidth = 2.4; cx.setLineDash([10, 9]); cx.beginPath(); cx.arc(0, 0, r * 2.2 * (2 - ent), 0, 6.2832); cx.stroke();
      cx.rotate(-now / 450); cx.setLineDash([3, 12]); cx.strokeStyle = 'rgba(242,169,0,' + ent.toFixed(3) + ')'; cx.beginPath(); cx.arc(0, 0, r * 1.5 * (2 - ent), 0, 6.2832); cx.stroke();
      cx.restore();
      if (pl && tFoco > 600) {
        var a = Math.min(1, (tFoco - 600) / 500), prog = Math.min(1, (tFoco - 600) / 1100), v = pl.valor * (1 - Math.pow(1 - prog, 3));
        var nome = pl.b.n, txt = pl.fmt(v), fs = 1.0 * rem;
        cx.font = '700 ' + fs + 'px Arial'; var w1 = cx.measureText(nome).width;
        cx.font = '800 ' + (1.7 * rem) + 'px Arial'; var w2 = cx.measureText(txt).width;
        var bw = Math.max(w1, w2) + 1.6 * rem, bh = 4.1 * rem, bx = q[0] + 2.4 * rem, by = q[1] - bh - 2.4 * rem;
        bx = Math.max(.5 * rem, Math.min(W - bw - .5 * rem, bx)); by = Math.max(5.6 * rem, Math.min(H - bh - 5 * rem, by));
        cx.save(); cx.globalAlpha = a; cx.translate(0, (1 - a) * 14);
        cx.strokeStyle = '#0027a2'; cx.lineWidth = 2; cx.beginPath(); cx.moveTo(q[0], q[1]); cx.lineTo(bx + bw / 2, by + bh); cx.stroke();
        cx.shadowColor = 'rgba(0,16,74,.35)'; cx.shadowBlur = 18; cx.fillStyle = '#0027a2';
        cx.beginPath(); cx.roundRect(bx, by, bw, bh, .7 * rem); cx.fill(); cx.shadowBlur = 0;
        cx.fillStyle = '#d9e6ff'; cx.font = '700 ' + fs + 'px Arial'; cx.fillText(nome, bx + .8 * rem, by + 1.35 * rem);
        cx.fillStyle = '#fff'; cx.font = '800 ' + (1.7 * rem) + 'px Arial'; cx.fillText(txt, bx + .8 * rem, by + 3.3 * rem);
        cx.restore();
      }
    }
    // partículas
    particulas.forEach(function (q) {
      cx.globalAlpha = Math.max(0, 1 - q.t / q.vida); cx.fillStyle = q.cor; cx.beginPath(); cx.arc(q.x, q.y, q.r, 0, 6.2832); cx.fill();
    });
    cx.globalAlpha = 1;
  }

  function legenda() {
    var q = lim(camada.id), f = camada.f;
    $('legenda').innerHTML = '<b>' + esc(camada.t) + '</b><div class="escala">' + RAMPA.map(function (c, i) {
      return '<span style="--cor:' + c + '">' + esc(i === 0 ? 'até ' + f(q[0]) : i === 4 ? 'a partir de ' + f(q[3]) : '') + '</span>';
    }).join('') + '</div><div class="sem">Sem informação</div>';
  }
  function trocarCamada(id) {
    if (CAMADAS[id] === camada && corPara.length) return;
    camada = CAMADAS[id];
    corDe = corDe.map(function (_, i) { var a = corDe[i], b = corPara[i]; return [a[0] + (b[0] - a[0]) * fade, a[1] + (b[1] - a[1]) * fade, a[2] + (b[2] - a[2]) * fade]; });
    corPara = coresDa(id); fade = 0;
    Array.prototype.forEach.call($('chips').children, function (c) { c.classList.toggle('ativo', c.dataset.k === id); });
    legenda();
  }
  var ORDEM_CHIPS = ['todas', 'ab12', 'renda'].concat(ATIVS);
  $('chips').innerHTML = ORDEM_CHIPS.map(function (id) { return '<button type="button" data-k="' + id + '">' + esc(CAMADAS[id].c) + '</button>'; }).join('');
  $('chips').addEventListener('click', function (e) {
    var b = e.target.closest('button'); if (!b) return;
    interagiu();
    var id = b.dataset.k;
    if (ATIVS.indexOf(id) >= 0) { iAtv = ATIVS.indexOf(id); mostrarCena('atividade'); }
    else mostrarCena(id === 'todas' ? 'cidade' : id === 'ab12' ? 'nascem' : 'emprego');
  });

  function acharPolo(ev) {
    var r = cv.getBoundingClientRect(), x = (ev.clientX - r.left) * dpr, y = (ev.clientY - r.top) * dpr;
    definir(matriz());
    for (var i = 0; i < polos.length; i++) if (cx.isPointInPath(polos[i].path, x, y, 'evenodd')) return i;
    return null;
  }
  cv.addEventListener('pointermove', function (ev) {
    sobreI = acharPolo(ev);
    var d = $('dica');
    if (sobreI === null) { d.hidden = true; return; }
    var b = polos[sobreI].b, r = cv.getBoundingClientRect();
    d.hidden = false; d.style.left = (ev.clientX - r.left) + 'px'; d.style.top = (ev.clientY - r.top) + 'px';
    var v = valor(b); d.innerHTML = esc(b.n) + ' · <b>' + esc(ok(v) ? camada.f(v) : SEM) + '</b>';
  });
  cv.addEventListener('pointerleave', function () { sobreI = null; $('dica').hidden = true; });
  cv.addEventListener('click', function (ev) {
    var i = acharPolo(ev);
    if (i !== null) { interagiu(); bairroEscolhido = polos[i].b; mostrarCena('bairro'); }
  });
  window.addEventListener('resize', function () { ajustarMapa(); });

  // ------------------------------------------------------------------ animação dos números
  var tweens = [];
  function animarNumero(el, para, f) {
    tweens = tweens.filter(function (t) { return t.el !== el; });
    if (!ok(para)) { el.textContent = SEM; el.style.fontSize = '1.5rem'; return; }
    el.style.fontSize = '';
    var de = el._v;
    el._v = para;
    if (!ok(de)) de = 0;
    tweens.push({ el: el, de: de, para: para, f: f, t: 0, dur: 1400 });
  }
  function passoTweens(dt) {
    tweens = tweens.filter(function (t) {
      t.t += dt;
      var p = Math.min(1, t.t / t.dur), e = 1 - Math.pow(1 - p, 3);
      t.el.textContent = t.f(t.de + (t.para - t.de) * e);
      return p < 1;
    });
  }

  // ------------------------------------------------------------------ gráficos
  var seq = 0;
  function eixoY(lo, hi, n) { var t = []; for (var i = 0; i <= n; i++) t.push(lo + (hi - lo) * i / n); return t; }
  // pontos: [{r: rótulo do eixo, v: valor|null, parcial, mostrar}]
  function graficoLinha(pontos) {
    var vals = pontos.filter(function (p) { return ok(p.v); }).map(function (p) { return p.v; });
    if (vals.length < 2) return '<p class="vazio">Série ' + SEM + '</p>';
    var w = 520, h = 330, m = { l: 66, r: 46, t: 28, b: 34 }, id = 'ga' + (++seq);
    var lo = Math.min.apply(null, vals), hi = Math.max.apply(null, vals), folga = (hi - lo) * .18 || hi * .1 || 1;
    lo = Math.max(0, lo - folga); hi = hi + folga;
    var X = function (i) { return m.l + (w - m.l - m.r) * i / (pontos.length - 1); };
    var Y = function (v) { return m.t + (h - m.t - m.b) * (1 - (v - lo) / (hi - lo)); };
    var d = '', primeiro = null, ultimo = null, marcas = '', rotulos = '';
    pontos.forEach(function (p, i) {
      if (!ok(p.v)) return;
      d += (d ? 'L' : 'M') + X(i).toFixed(1) + ' ' + Y(p.v).toFixed(1);
      if (primeiro === null) primeiro = i; ultimo = i;
    });
    var grade = eixoY(lo, hi, 4).map(function (v) {
      return '<line class="grade-h" x1="' + m.l + '" x2="' + (w - m.r) + '" y1="' + Y(v).toFixed(1) + '" y2="' + Y(v).toFixed(1) + '"/><text x="' + (m.l - 8) + '" y="' + (Y(v) + 4).toFixed(1) + '" text-anchor="end">' + (v >= 100000 ? fmt.format(Math.round(v / 1000)) + ' mil' : fmt.format(Math.round(v))) + '</text>';
    }).join('');
    pontos.forEach(function (p, i) {
      if (p.r) rotulos += '<text x="' + X(i).toFixed(1) + '" y="' + (h - 10) + '" text-anchor="middle">' + esc(p.r) + '</text>';
      if (!ok(p.v)) return;
      var atraso = (.3 + 1.9 * i / pontos.length).toFixed(2);
      marcas += '<circle class="ponto' + (i === ultimo ? ' fim' : '') + '" cx="' + X(i).toFixed(1) + '" cy="' + Y(p.v).toFixed(1) + '" r="' + (i === ultimo ? 6 : 4.5) + '" style="animation-delay:' + atraso + 's"/>';
      if (p.mostrar) marcas += '<text class="val" x="' + X(i).toFixed(1) + '" y="' + (Y(p.v) - 12).toFixed(1) + '" text-anchor="middle" style="animation:surge .5s ' + atraso + 's backwards">' + compacto(p.v) + '</text>';
    });
    var area = d + 'L' + X(ultimo).toFixed(1) + ' ' + (h - m.b) + 'L' + X(primeiro).toFixed(1) + ' ' + (h - m.b) + 'Z';
    return '<svg viewBox="0 0 ' + w + ' ' + h + '" preserveAspectRatio="xMidYMid meet"><defs><linearGradient id="' + id + '" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#2458ba" stop-opacity=".35"/><stop offset="1" stop-color="#2458ba" stop-opacity="0"/></linearGradient></defs>' +
      grade + '<path class="area" style="fill:url(#' + id + ')" d="' + area + '"/><path class="linha" pathLength="1" d="' + d + '"/>' + marcas + rotulos + '</svg>';
  }
  function colunas(itens) {  // [{r, v, parcial}]
    var max = Math.max.apply(null, itens.map(function (i) { return ok(i.v) ? i.v : 0; })) || 1;
    return '<div class="colunas">' + itens.map(function (i, n) {
      var h = ok(i.v) ? Math.max(3, 100 * i.v / max) : 0;
      return '<div class="coluna' + (i.parcial ? ' parcial' : '') + '"><div class="haste"><i style="--h:' + h + '%;--d:' + (n * .12).toFixed(2) + 's"></i><b style="--h:' + h + '%;--d:' + (n * .12).toFixed(2) + 's">' + (ok(i.v) ? compacto(i.v) : '–') + '</b></div><span>' + esc(i.r) + '</span></div>';
    }).join('') + '</div>';
  }
  function barras(linhas, opc) {  // [{r, v, ref, t, sel, c}]
    opc = opc || {};
    var max = Math.max.apply(null, linhas.map(function (l) { return Math.max(ok(l.v) ? l.v : 0, ok(l.ref) ? l.ref : 0); })) || 1;
    return '<div class="barras">' + linhas.map(function (l, n) {
      var d = (n * .1).toFixed(2) + 's';
      return '<div class="barra' + (opc.largo ? ' largo' : '') + (l.sel ? ' sel' : '') + (l.c ? ' clicavel' : '') + '"' + (l.c ? ' data-c="' + l.c + '"' : '') + '><span title="' + esc(l.r) + '">' + esc(l.r) + '</span><div class="trilha"><i style="--w:' + (ok(l.v) ? 100 * l.v / max : 0) + '%;--d:' + d + '"></i>' +
        (ok(l.ref) ? '<u style="--ref:' + 100 * l.ref / max + '%"></u>' : '') + '</div><b>' + esc(l.t) + '</b></div>';
    }).join('') + '</div>';
  }
  function cartao(titulo, nota, corpo, rodape) {
    return '<section class="card"><h2>' + esc(titulo) + '</h2>' + (nota ? '<p class="nota">' + esc(nota) + '</p>' : '') + corpo + (rodape ? '<p class="rodape">' + rodape + '</p>' : '') + '</section>';
  }
  function rotuloAno(i) { return anos[i] + (i === nAnos - 1 ? '*' : ''); }
  var notaParcial = '* ' + anos[nAnos - 1] + ' até ' + (rotuloComp || 'a edição mais recente') + '.';
  var LEG_REF = '<div class="legenda-ref">Traço dourado: a cidade</div>';

  // ------------------------------------------------------------------ cenas da vitrine
  var BASE = location.origin + location.pathname.replace(/telao\/?$/, ''), URL_EXIBIDA = $('telao').dataset.url || location.host;
  var iAtv = -1, bairroEscolhido = null;
  function titulo(kicker, html) { return '<div class="cena-titulo"><small>' + esc(kicker) + '</small><h1>' + html + '</h1></div>'; }
  function contador(n, f, rotulo, i) {
    return '<div class="contador" style="--atraso:' + (i * 1.6) + 's"><b data-n="' + (ok(n) ? n : '') + '" data-f="' + f + '">' + (ok(n) ? '0' : SEM) + '</b><span>' + esc(rotulo) + '</span></div>';
  }
  var FORMATOS = { num: num, reais: reais, dec: dec };
  function porAno(campo) {
    var r = new Array(nAnos).fill(0);
    bairros.forEach(function (b) { if (b.t) (b.t[campo] || []).forEach(function (v, i) { r[i] += v || 0; }); });
    return r;
  }
  var abAno = porAno('ab');
  var mensal = (function () {
    var m = T.mensal || {}, v = (m.ab || []).slice(), meses = (m.meses || []).slice();
    if (meses.length && meses[meses.length - 1] === competencia) { v.pop(); meses.pop(); }  // mês da edição ainda incompleto
    return { v: v, meses: meses };
  })();
  var porMes12 = mensal.v.length >= 12 ? soma(mensal.v.slice(-12)) / 12 : null;
  var vinculos = E.vinculos_ativos, rem = (E.remuneracao || {}).resumo || {}, sal = E.salario_admissao || {};

  var CENAS = {
    cidade: function () {
      var est = tEst.map(function (v, i) { return { r: rotuloAno(i), v: v, mostrar: true }; });
      return titulo('Porto Alegre empreende', 'Uma cidade com <em>' + num(cidade.ativas) + '</em> empresas ativas') + '<div class="grade g2">' +
        '<div class="contadores">' + contador(cidade.ativas, 'num', 'empresas ativas hoje', 0) + contador(cidade.ab12, 'num', 'empresas abertas em 12 meses (inclui MEI)', 1) +
        contador(vinculos, 'num', 'empregos formais (RAIS ' + (E.ano_rais || '') + ')', 2) + contador(cidade.renda, 'reais', 'renda média do responsável pelo domicílio', 3) + '</div>' +
        cartao('Empresas ativas no fim de cada ano', 'Todos os bairros somados', graficoLinha(est), notaParcial) + '</div>';
    },
    nascem: function () {
      var cols = abAno.map(function (v, i) { return { r: rotuloAno(i), v: v, parcial: i === nAnos - 1 }; });
      var ini = Math.max(0, mensal.v.length - 48);
      var pts = mensal.v.slice(ini).map(function (v, i) {
        var mes = mensal.meses[ini + i].split('-');
        return { r: mes[1] === '01' ? mes[0] : '', v: v, mostrar: ini + i === mensal.v.length - 1 };
      });
      return titulo('Quem está começando', ok(porMes12) ? 'Cerca de <em>' + num(porMes12) + '</em> empresas abrem por mês' : 'Empresas que abrem na cidade') + '<div class="grade g2">' +
        cartao('Abertas por ano', 'Inclui MEI. Só aberturas: as saídas do cadastro não são comparáveis.', colunas(cols), notaParcial) +
        cartao('Abertas por mês', 'Últimos 4 anos completos', graficoLinha(pts), 'Média dos últimos 12 meses completos. O mês da edição mais recente ainda está incompleto.') + '</div>';
    },
    atividade: function () {
      var id = ATIVS[iAtv], cam = CAMADAS[id], top = ranking(id).slice(0, 5), em = ranking(id).filter(function (b) { return cam.v(b) > 0; }).length;
      return titulo('Pergunta de quem quer abrir', 'Onde já existem <em>' + esc(nomeAtiv(id).toLowerCase()) + '</em>?') + '<div class="grade g2">' +
        '<div class="contadores" style="grid-template-columns:1fr">' + contador(totAtiv[id], 'num', 'empresas ativas dessa atividade em Porto Alegre', 0) + contador(em, 'num', 'bairros com pelo menos uma', 1) + '</div>' +
        cartao('Bairros com mais empresas dessa atividade', 'Toque em um bairro para ver o retrato', barras(top.map(function (b) { return { r: b.n, v: cam.v(b), t: num(cam.v(b)), c: b.c }; })),
          'Mostra onde há mais empresas hoje (mesma subclasse da CNAE). Não indica onde abrir.') + '</div>';
    },
    setores: function () {
      var sec = Object.keys(cidade.secoes), tot = soma(sec.map(function (x) { return cidade.secoes[x]; }));
      var top = sec.sort(function (x, y) { return cidade.secoes[y] - cidade.secoes[x]; }).slice(0, 7);
      var at = Object.keys(totAtiv).sort(function (x, y) { return totAtiv[y] - totAtiv[x]; }).slice(0, 7);
      return titulo('O que a cidade faz', 'Do que vive a economia de <em>Porto Alegre</em>') + '<div class="grade g2">' +
        cartao('Áreas da economia', 'Participação nas empresas ativas', barras(top.map(function (l) { return { r: (D.secoes || {})[l] || l, v: 100 * cidade.secoes[l] / tot, t: pct(100 * cidade.secoes[l] / tot) }; }))) +
        cartao('Atividades com mais empresas', 'Empresas ativas por atividade (CNAE)', barras(at.map(function (c) { return { r: nomeAtiv(c), v: totAtiv[c], t: num(totAtiv[c]) }; }))) + '</div>';
    },
    emprego: function () {
      var set = (E.vinculos_setor || []).filter(function (x) { return ok(x[2]); }).sort(function (x, y) { return y[2] - x[2]; }).slice(0, 7);
      return titulo('Trabalho e renda', 'Quanto a cidade <em>emprega</em> e paga') + '<div class="grade g2">' +
        '<div class="contadores">' + contador(vinculos, 'num', 'empregos formais (RAIS ' + (E.ano_rais || '') + ')', 0) + contador(rem.p50, 'reais', 'remuneração mediana dos vínculos', 1) +
        contador(sal.cidade, 'reais', 'salário médio de admissão (últimos 12 meses)', 2) + contador(cidade.renda, 'reais', 'renda média do responsável pelo domicílio', 3) + '</div>' +
        cartao('Quem mais emprega', 'Empregos formais por área da economia', set.length ? barras(set.map(function (x) { return { r: x[1], v: x[2], t: num(x[2]) }; })) : '<p class="vazio">' + SEM + '</p>') + '</div>';
    },
    descubra: function () {
      var itens = [['Mapa dos bairros', 'Veja onde estão as empresas do seu ramo e compare bairros lado a lado.', 'mapa'], ['Retrato dos bairros', 'Moradores, renda, idade e empregos de cada bairro, sempre comparados com a cidade.', 'bairros'],
        ['Empresas', 'Empresas ativas, aberturas e porte, ano a ano.', 'panorama'], ['Emprego e renda', 'Vínculos formais, salários e contratações.', 'emprego'],
        ['Setores', 'Como cada atividade da economia evoluiu e onde ela está.', 'setores'], ['Conjuntura', 'O momento da economia da cidade.', 'conjuntura']];
      return titulo('Para quem tem ou quer abrir uma empresa', 'Tudo isso, e mais, no <em>Invest POA</em>') + '<div class="recursos">' + itens.map(function (x, i) {
        return '<div class="recurso" style="--d:' + (i * .25).toFixed(2) + 's"><h2>' + esc(x[0]) + '</h2><p>' + esc(x[1]) + '</p><i>' + esc(URL_EXIBIDA.replace(/\/$/, '') + '/' + x[2]) + '</i></div>';
      }).join('') + '</div>';
    },
    bairro: function () {
      var b = bairroEscolhido, v = valor(b), est = b.t ? b.t.est.map(function (x, i) { return { r: rotuloAno(i), v: x, mostrar: true }; }) : [];
      var pa = ranking('todas').indexOf(b) + 1;
      return titulo('Bairro escolhido', esc(b.n) + ' <em>· ' + (ok(v) ? camada.f(v) : SEM) + '</em>') + '<div class="grade g2">' +
        '<div class="contadores">' + contador(b.pop, 'num', 'moradores (Censo 2022)', 0) + contador(b.ativas, 'num', 'empresas ativas' + (pa ? ' · ' + pa + 'º entre ' + ranking('todas').length : ''), 1) +
        contador(b.ab12, 'num', 'abertas em 12 meses (inclui MEI)', 2) + contador(b.renda, 'reais', 'renda média do responsável', 3) + '</div>' +
        cartao('Empresas ativas no fim de cada ano', camada.t + ' (mapa)', est.length ? graficoLinha(est) : '<p class="vazio">Série ' + SEM + '</p>', notaParcial) + '</div>';
    }
  };
  var ORDEM = ['cidade', 'nascem', 'atividade', 'setores', 'emprego', 'atividade', 'descubra'];
  var ABAS = [['cidade', 'Porto Alegre'], ['nascem', 'Quem está abrindo'], ['atividade', 'Por atividade'], ['setores', 'Setores'], ['emprego', 'Emprego e renda'], ['descubra', 'Explore']];
  var DURACAO = { cidade: 15000, nascem: 15000, atividade: 22000, setores: 11000, emprego: 15000, descubra: 12000, bairro: 15000 };
  // Bairros que a câmera visita em cada cena (do 3º ao 1º, para dar suspense) e o que mostrar no letreiro.
  function planoDe(chave) {
    function topo(id, n, fmt, sufixo) {
      return ranking(id).slice(0, n).reverse().map(function (b) { var v = CAMADAS[id].v(b); return { b: b, valor: v, fmt: function (x) { return fmt(x) + sufixo; } }; });
    }
    if (chave === 'cidade') return topo('todas', 3, num, ' empresas');
    if (chave === 'nascem') return topo('ab12', 3, num, ' abertas em 12 meses');
    if (chave === 'atividade') return topo(ATIVS[iAtv], 5, num, ' empresas');
    if (chave === 'emprego') return topo('renda', 3, reais, '');
    if (chave === 'bairro' && bairroEscolhido) { var v = valor(bairroEscolhido); return ok(v) ? [{ b: bairroEscolhido, valor: v, fmt: function (x) { return camada.f(x); } }] : []; }
    return [];
  }
  var CAMADA_DA_CENA = { cidade: 'todas', nascem: 'ab12', setores: 'todas', emprego: 'renda', descubra: 'todas' };

  // ------------------------------------------------------------------ controle da exibição
  var est = { dur: 12000, chave: null, ci: -1, decorrido: 0, modo: 'auto', espera: 0, pausado: false };
  var cenaEl = $('cena'), inicio = Date.now();
  $('abas').innerHTML = ABAS.map(function (a) { return '<button type="button" data-c="' + a[0] + '">' + esc(a[1]) + '</button>'; }).join('');
  $('abas').addEventListener('click', function (e) {
    var b = e.target.closest('button'); if (!b) return;
    interagiu(); mostrarCena(b.dataset.c);
  });
  function mostrarCena(chave) {
    if (chave === 'atividade' && iAtv < 0) iAtv = 0;
    est.chave = chave; est.decorrido = 0; est.dur = DURACAO[chave] * CENA_MS / 12000;
    trocarCamada(chave === 'atividade' ? ATIVS[iAtv] : CAMADA_DA_CENA[chave] || camada.id);
    plano = planoDe(chave); planoIdx = -2;
    var novo = document.createElement('div');
    novo.className = 'cena';
    novo.innerHTML = CENAS[chave]();
    var tt = novo.querySelector('.cena-titulo');
    if (tt) { var ht = $('heroi-texto'); ht.innerHTML = tt.innerHTML; tt.remove(); ht.classList.remove('t'); void ht.offsetWidth; ht.classList.add('t'); }
    if (chave === 'bairro') novo.insertAdjacentHTML('beforeend', '<button type="button" class="voltar" data-voltar>Voltar à exibição automática</button>');
    cenaEl.parentNode.replaceChild(novo, cenaEl); cenaEl = novo;
    Array.prototype.forEach.call(novo.querySelectorAll('[data-n]'), function (el) { animarNumero(el, +el.dataset.n, FORMATOS[el.dataset.f]); });
    Array.prototype.forEach.call($('abas').children, function (a) { a.classList.toggle('ativo', a.dataset.c === chave); });
  }
  $('cena').parentNode.addEventListener('click', function (e) {
    if (e.target.closest('[data-voltar]')) { est.modo = 'auto'; est.espera = 0; proxima(); return; }
    var l = e.target.closest('[data-c]');
    if (l && l.classList.contains('barra')) { interagiu(); bairroEscolhido = porCodigo[l.dataset.c]; mostrarCena('bairro'); }
  });
  function interagiu() { est.modo = 'manual'; est.espera = MANUAL_MS; }
  function proxima() {
    if (Date.now() - inicio > 6 * 3600e3) { location.reload(); return; }  // recarrega os dados de tempos em tempos
    est.ci = (est.ci + 1) % ORDEM.length;
    var chave = ORDEM[est.ci];
    if (chave === 'atividade') iAtv = (iAtv + 1) % ATIVS.length;
    mostrarCena(chave);
  }
  function fimDaCena() { if (est.modo === 'auto') proxima(); else mostrarCena(est.chave); }  // no modo manual a cena se repete, com as animações

  $('b-pausa').addEventListener('click', alternarPausa);
  $('b-tela').addEventListener('click', telaCheia);
  function alternarPausa() { est.pausado = !est.pausado; $('b-pausa').textContent = est.pausado ? 'Retomar' : 'Pausar'; }
  function telaCheia() {
    if (document.fullscreenElement) document.exitFullscreen(); else if (document.documentElement.requestFullscreen) document.documentElement.requestFullscreen().catch(function () {});
  }
  document.addEventListener('keydown', function (e) {
    if (e.key === ' ') { e.preventDefault(); alternarPausa(); }
    else if (e.key === 'f' || e.key === 'F') telaCheia();
    else if (e.key === 'ArrowRight' || e.key === 'n' || e.key === 'N') { est.modo = 'auto'; proxima(); }
  });

  // Frases que rolam no rodapé.
  function fatos() {
    var f = [];
    f.push('Porto Alegre tem <b>' + num(cidade.ativas) + '</b> empresas ativas em <b>' + bairros.length + '</b> bairros');
    if (ok(porMes12)) f.push('Cerca de <b>' + num(porMes12) + '</b> empresas abrem por mês na cidade (média dos últimos 12 meses completos, inclui MEI)');
    ATIVS.slice(0, 4).forEach(function (c) { var t = ranking(c)[0]; if (t) f.push('<b>' + num(totAtiv[c]) + '</b> empresas ativas de ' + esc(nomeAtiv(c).toLowerCase()) + '; o bairro com mais é <b>' + esc(t.n) + '</b>'); });
    if (vinculos) f.push('<b>' + num(vinculos) + '</b> empregos formais na cidade (RAIS ' + (E.ano_rais || '') + ')');
    if (ok(cidade.cresc)) f.push('O número de empresas ativas cresceu <b>' + dec(cidade.cresc) + '%</b> ao ano entre ' + anos[iIni] + ' e ' + anos[iFim]);
    f.push('Procure o seu ramo no mapa: <b>' + esc(URL_EXIBIDA) + '</b>');
    if (rotuloComp) f.push('Cadastro de empresas: edição de ' + rotuloComp + ' · Censo 2022 · RAIS ' + (E.ano_rais || '') + ' · só dados agregados por bairro');
    var tr = $('fatos');
    tr.innerHTML = f.map(function (x) { return '<span>' + x + '</span>'; }).join('');
    tr.style.setProperty('--dur', Math.max(70, tr.textContent.length * .2) + 's');
  }

  // Relógio e rótulo do modo.
  var dias = new Intl.DateTimeFormat('pt-BR', { weekday: 'long', day: 'numeric', month: 'long' });
  function relogio() {
    var d = new Date();
    $('hora').textContent = d.toLocaleTimeString('pt-BR');
    $('data').textContent = dias.format(d);
    var m = $('modo');
    if (est.pausado) { m.className = 'modo pausa'; m.innerHTML = '<i></i>Pausado'; }
    else if (est.modo === 'manual') { m.className = 'modo manual'; m.innerHTML = '<i></i>Você escolheu · a exibição volta ao automático em ' + Math.ceil(est.espera / 1000) + ' s'; }
    else { m.className = 'modo'; m.innerHTML = '<i></i>Exibição contínua · toque no mapa ou escolha um assunto'; }
  }
  setInterval(relogio, 1000);

  // Rede de pontos do herói (o mesmo recurso da home).
  var rede = $('rede'), rx = rede.getContext('2d'), rw = 0, rh = 0, nos = [];
  function medirRede() {
    var r = rede.getBoundingClientRect(); if (r.width < 10) return;
    rw = r.width; rh = r.height; rede.width = rw * dpr; rede.height = rh * dpr;
    nos = [];
    for (var i = 0, n = Math.min(70, Math.round(rw * rh / 6000)); i < n; i++) nos.push({ x: Math.random() * rw, y: Math.random() * rh, vx: (Math.random() - .5) * .5, vy: (Math.random() - .5) * .5, r: 1 + Math.random() * 1.6 });
  }
  function desenharRede() {
    if (!rw) return;
    rx.setTransform(dpr, 0, 0, dpr, 0, 0); rx.clearRect(0, 0, rw, rh);
    for (var i = 0; i < nos.length; i++) {
      var a = nos[i]; a.x += a.vx; a.y += a.vy;
      if (a.x < 0 || a.x > rw) a.vx *= -1; if (a.y < 0 || a.y > rh) a.vy *= -1;
      for (var j = i + 1; j < nos.length; j++) {
        var b = nos[j], d = Math.hypot(a.x - b.x, a.y - b.y);
        if (d < 110) { rx.strokeStyle = 'rgba(183,204,252,' + (.4 * (1 - d / 110)).toFixed(3) + ')'; rx.lineWidth = .8; rx.beginPath(); rx.moveTo(a.x, a.y); rx.lineTo(b.x, b.y); rx.stroke(); }
      }
      rx.fillStyle = 'rgba(217,230,255,.8)'; rx.beginPath(); rx.arc(a.x, a.y, a.r, 0, 6.2832); rx.fill();
    }
  }
  window.addEventListener('resize', medirRede);

  // ------------------------------------------------------------------ laço principal
  var ultimo = 0, batida = Date.now(), barra = $('progresso');
  function laco(now) {
    requestAnimationFrame(laco);
    batida = Date.now();
    var dt = now - ultimo;
    if (dt < 32) return;
    ultimo = now; dt = Math.min(dt, 200);
    passoTweens(dt);
    if (!est.pausado) {
      est.decorrido += dt;
      if (est.modo === 'manual') { est.espera -= dt; if (est.espera <= 0) { est.modo = 'auto'; proxima(); } }
      if (est.decorrido >= est.dur) fimDaCena();
    }
    barra.style.width = Math.min(100, 100 * est.decorrido / est.dur).toFixed(1) + '%';
    passoCamera(dt, now);
    desenharMapa(now);
    desenharRede();
  }

  // Cursor some quando ninguém mexe no mouse.
  var tCursor;
  document.addEventListener('pointermove', function () {
    document.body.classList.remove('sem-cursor');
    clearTimeout(tCursor); tCursor = setTimeout(function () { document.body.classList.add('sem-cursor'); }, 4000);
  });

  // Tela sempre acesa e vigia: se o desenho travar, recarrega.
  function manterAcesa() { if (navigator.wakeLock) navigator.wakeLock.request('screen').catch(function () {}); }
  document.addEventListener('visibilitychange', function () { if (!document.hidden) manterAcesa(); });
  setInterval(function () { if (!document.hidden && Date.now() - batida > 60000) location.reload(); }, 20000);
  window.addEventListener('error', function () { setTimeout(function () { if (Date.now() - batida > 30000) location.reload(); }, 31000); });

  // ------------------------------------------------------------------ partida
  ajustarMapa();
  medirRede();
  legenda();
  Array.prototype.forEach.call($('chips').children, function (c) { c.classList.toggle('ativo', c.dataset.k === camada.id); });
  fatos();
  manterAcesa();
  relogio();
  proxima();
  requestAnimationFrame(laco);
})();
