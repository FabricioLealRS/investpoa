// Telão 24h: vitrine do InvestPOA para quem tem ou quer abrir uma empresa. Sempre em movimento; quem passa pode escolher assunto, atividade ou bairro,
// e o convite para acessar (QR code e endereço) fica sempre à vista.
// Só dados agregados por bairro (mesmas fontes das outras páginas). Dado ausente aparece como "sem informação", nunca como zero.
// Parâmetros opcionais na URL: ?cena=<segundos por cena> ?espera=<segundos até voltar ao automático>
(function () {
  'use strict';
  var D = window.DADOS, E = window.EMPREGO || {}, T = window.TERRITORIAL || {}, PT = window.POTENCIAL || {};
  var $ = function (id) { return document.getElementById(id); };
  var dadosIss = $('dados-iss');
  var iss = dadosIss ? JSON.parse(dadosIss.textContent) : null;
  var nomeAssistente = $('telao').dataset.assistente;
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
  function reaisCurtos(v) {
    if (v >= 1e9) return 'R$ ' + dec(v / 1e9) + ' bi';
    if (v >= 1e6) return 'R$ ' + dec(v / 1e6) + ' mi';
    return reais(v);
  }
  function pct(v) { return ok(v) ? fmt1.format(v) + '%' : SEM; }
  function variacao(v) { return ok(v) ? (v > 0 ? '+' : '') + pct(v) : SEM; }
  function compacto(v) { return v >= 100000 ? fmt1.format(v / 1000) + ' mil' : fmt.format(Math.round(v)); }
  function soma(a) { return a.reduce(function (s, x) { return s + (x || 0); }, 0); }
  function param(nome) { return new URLSearchParams(location.search).get(nome); }
  var CENA_MS = Math.max(3, +param('cena') || 12) * 1000, MANUAL_MS = Math.max(10, +param('espera') || 60) * 1000;
  var MIN_MORADORES = 500;  // abaixo disso as taxas por morador ficam instáveis
  var MESES = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];
  function rotuloMes(mes) { return MESES[+mes.slice(5) - 1] + '/' + mes.slice(0, 4); }
  var periodoIss = iss ? rotuloMes(iss.inicio) + ' a ' + rotuloMes(iss.competencia) : '';
  var mapaIss = iss && Object.keys(iss.bairros).length > 0;

  // ------------------------------------------------------------------ medidas por bairro
  var empB = E.bairros || {}, potB = PT.bairros || {}, faixas = PT.faixas_idade || [];
  var anos = T.anos || [], nAnos = anos.length, iFim = nAnos - 2, iIni = Math.max(0, iFim - 5);
  var terr = {};
  // O telão não conta MEI: as séries por bairro saem já sem MEI (sem a série de MEI, o bairro fica sem informação).
  var sem = function (a, m) { return a.map(function (v, i) { return ok(v) && m && ok(m[i]) ? v - m[i] : null; }); };
  (T.bairros || []).forEach(function (b) { b.est = sem(b.est || [], b.mei); b.ab = sem(b.ab || [], b.mei_ab); terr[b.c] = b; });
  var competencia = T.competencia || '';
  var rotuloComp = competencia ? MESES[+competencia.split('-')[1] - 1] + '/' + competencia.split('-')[0] : '';

  var bairros = D.bairros.features.map(function (f) {
    var p = f.properties, e = empB[p.codigo], x = potB[p.codigo] || {}, t = terr[p.codigo] || null, pop = p.populacao, area = p.area_km2;
    var emp = e ? (e.privados !== undefined ? e.privados : (e.vinculos !== undefined ? e.vinculos : null)) : null;
    var popOk = pop >= MIN_MORADORES;
    var b = { c: p.codigo, n: p.nome, f: f, p: p, pop: pop, area: area, renda: p.renda_media, ativas: ok(p.ativas) && ok(p.mei) ? p.ativas - p.mei : null, ab12: t && t.ab ? t.ab[iFim] : null, idade: x.idade || null, emp: emp, t: t };
    b.empPor100 = popOk && ok(emp) ? 100 * emp / pop : null;
    b.empresasMil = popOk && ok(b.ativas) ? 1000 * b.ativas / pop : null;
    b.abMil = popOk && ok(b.ab12) ? 1000 * b.ab12 / pop : null;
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
    ativas: soma(bairros.map(function (b) { return ok(b.ativas) ? b.ativas : 0; })),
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
    ab12: { id: 'ab12', t: 'Empresas abertas em ' + anos[iFim] + ' (sem MEI)', c: 'Abertas em ' + anos[iFim], f: num, v: function (b) { return b.ab12; } },
    renda: { id: 'renda', t: 'Renda média do responsável pelo domicílio', c: 'Renda', f: reais, v: function (b) { return b.renda; } } };
  ATIVS.forEach(function (c) {
    CAMADAS[c] = { id: c, t: 'Empresas ativas: ' + nomeAtiv(c), c: nomeAtiv(c), f: num, v: function (b) { return ab[b.c] ? (ab[b.c][c] || 0) : null; } };
  });
  if (mapaIss) CAMADAS.iss = {
    id: 'iss', t: 'ISS por bairro do prestador · ' + periodoIss, c: 'ISS',
    f: reaisCurtos, v: function (b) { return iss.bairros[b.c]; }
  };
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
  var ondas = [], brilhos = [], proxOnda = 0, proxBrilho = 0, plano = [];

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

  // ---- câmera: voa até cada bairro de que a cena fala, gira e sobe o bairro em 3D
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
      if (est.chave === 'abertura') { tx = W / 2 + Math.sin(now / 3000) * W * .08; ty = H / 2 + Math.cos(now / 3600) * H * .06; tk = 1.2 + .14 * Math.sin(now / 2600); ta = .16 * Math.sin(now / 3400); }
      else { tx = W / 2 + Math.sin(now / 9000) * W * .03; ty = H / 2 + Math.cos(now / 11000) * H * .02; tk = 1.06 + .05 * Math.sin(now / 7000); ta = .035 * Math.sin(now / 8000); }
    }
    tVoo += dt;
    if (tVoo < 1500) tk *= 1 - .38 * Math.sin(Math.PI * tVoo / 1500);  // recua no meio do voo e mergulha no destino
    cam.x += (tx - cam.x) * f; cam.y += (ty - cam.y) * f; cam.a += (ta - cam.a) * f; cam.k *= Math.pow(tk / cam.k, f);
    dim += ((focoI >= 0 ? 1 : 0) - dim) * (1 - Math.exp(-dt / 300));
    if (focoI >= 0) { tFoco += dt; subida = Math.min(1, subida + dt / 900); }
    if (fade < 1) fade = Math.min(1, fade + dt / 1400);
    if (focoI >= 0 && !chegou && tFoco > 900) { chegou = true; var q0 = paraTela(matriz(), polos[focoI].x, polos[focoI].y); explodir(q0[0], q0[1]); }
    ondas = ondas.filter(function (o) { o.t += dt / 1000; return o.t < o.vida; });
    if (now > proxOnda && focoI < 0 && polos.length) {  // ondas de choque ao acaso quando a câmera está aberta
      var pp = polos[Math.floor(Math.random() * polos.length)], qq = paraTela(matriz(), pp.x, pp.y);
      ondas.push({ x: qq[0], y: qq[1], t: 0, vida: 2.4 }); proxOnda = now + (est.chave === 'abertura' ? 300 : 900);
    }
    if (now > proxBrilho && polos.length) { brilhos.push({ i: Math.floor(Math.random() * polos.length), t0: now }); proxBrilho = now + (est.chave === 'abertura' ? 110 : 380); }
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
  var ORDEM_CHIPS = ['todas', 'ab12', 'renda'].concat(mapaIss ? ['iss'] : [], ATIVS);
  $('chips').innerHTML = ORDEM_CHIPS.map(function (id) { return '<button type="button" data-k="' + id + '">' + esc(CAMADAS[id].c) + '</button>'; }).join('');
  $('chips').addEventListener('click', function (e) {
    var b = e.target.closest('button'); if (!b) return;
    interagiu();
    var id = b.dataset.k;
    if (ATIVS.indexOf(id) >= 0) { iAtv = ATIVS.indexOf(id); mostrarCena('atividade'); }
    else mostrarCena({ todas: 'cidade', ab12: 'nascem', renda: 'emprego', iss: 'iss' }[id]);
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
  function faixa(itens) { return '<div class="contadores" style="--n:' + itens.length + '">' + itens.join('') + '</div>'; }
  function contador(n, f, rotulo, i) {
    return '<div class="contador" style="--atraso:' + (i * 1.6) + 's"><b' + (ok(n) ? ' data-n="' + n + '" data-f="' + f + '"' : '') + '>' + (ok(n) ? '0' : SEM) + '</b><span>' + esc(rotulo) + '</span></div>';
  }
  var FORMATOS = { num: num, reais: reais, reaisCurtos: reaisCurtos, dec: dec, variacao: variacao };
  function porAno(campo) {
    var r = new Array(nAnos).fill(0);
    bairros.forEach(function (b) { if (b.t) (b.t[campo] || []).forEach(function (v, i) { r[i] += v || 0; }); });
    return r;
  }
  var abAno = porAno('ab');
  var mensal = (function () {
    var m = T.mensal || {}, v = sem(m.ab || [], m.mei_ab).map(function (x) { return x === null ? 0 : x; }), meses = (m.meses || []).slice();
    if (meses.length && meses[meses.length - 1] === competencia) { v.pop(); meses.pop(); }  // mês da edição ainda incompleto
    return { v: v, meses: meses };
  })();
  var porMes12 = mensal.v.length >= 12 ? soma(mensal.v.slice(-12)) / 12 : null;
  var vinculos = E.vinculos_ativos, remun = (E.remuneracao || {}).resumo || {}, sal = E.salario_admissao || {};

  var menteRe = null;
  var CENAS = {
    abertura: function () {
      var SLOTS = [[0, 2], [44, 14], [0, 27], [44, 39], [0, 52], [44, 64], [0, 77], [44, 88]];
      var bolhas = ATIVS.slice(0, 8).map(function (c, i) {
        var t = totAtiv[c], tam = 1 + .3 * (t / totAtiv[ATIVS[0]]);
        return '<span class="bolha" style="left:' + SLOTS[i][0] + '%;top:' + SLOTS[i][1] + '%;--tam:' + tam.toFixed(2) + ';--d:' + (i * .25).toFixed(2) + 's;--f:' + (5 + (i * 7 % 4)) + 's"><b>' + num(t) + '</b>' + esc(nomeAtiv(c)) + '</span>';
      }).join('');
      return '<div class="cena-titulo"><div class="bolhas" aria-hidden="true">' + bolhas + '</div><small>InvestPOA · Observatório Econômico</small><h1>Porto Alegre <em><span class="digita">empreende.</span><i class="cursor"></i></em></h1>' +
        '<p class="chamada">Setores que crescem, quantas empresas sobrevivem, quanto se paga e como andam os bairros: os dados públicos que investidores e empreendedores olham antes de decidir.</p>' +
        '<p class="inst">Uma iniciativa do <strong>Fundo Amanhã</strong> em parceria com a <strong>Prefeitura de Porto Alegre</strong></p></div>';
    },
    cidade: function () {
      var est = tEst.map(function (v, i) { return { r: rotuloAno(i), v: v, mostrar: true }; });
      var cols = abAno.map(function (v, i) { return { r: rotuloAno(i), v: v, parcial: i === nAnos - 1 }; });
      return titulo('Porto Alegre empreende', 'Uma cidade com <em>' + num(cidade.ativas) + '</em> empresas ativas') +
        faixa([contador(cidade.ativas, 'num', 'empresas ativas hoje', 0), contador(cidade.ab12, 'num', 'abertas em ' + anos[iFim] + ' (sem MEI)', 1),
          contador(vinculos, 'num', 'empregos formais (RAIS ' + (E.ano_rais || '') + ')', 2), contador(cidade.renda, 'reais', 'renda média do responsável', 3)]) +
        '<div class="grade g2">' + cartao('Empresas ativas no fim de cada ano', 'Todos os bairros somados', graficoLinha(est), notaParcial) +
        cartao('Empresas abertas por ano', 'Sem MEI', colunas(cols), notaParcial) + '</div>';
    },
    nascem: function () {
      var cols = abAno.map(function (v, i) { return { r: rotuloAno(i), v: v, parcial: i === nAnos - 1 }; });
      var ini = Math.max(0, mensal.v.length - 48);
      var pts = mensal.v.slice(ini).map(function (v, i) {
        var mes = mensal.meses[ini + i].split('-');
        return { r: mes[1] === '01' ? mes[0] : '', v: v, mostrar: ini + i === mensal.v.length - 1 };
      });
      return titulo('Quem está começando', ok(porMes12) ? 'Cerca de <em>' + num(porMes12) + '</em> empresas abrem por mês' : 'Empresas que abrem na cidade') + '<div class="grade g2">' +
        cartao('Abertas por ano', 'Sem MEI. Só aberturas: as saídas do cadastro não são comparáveis.', colunas(cols), notaParcial) +
        cartao('Abertas por mês', 'Últimos 4 anos completos', graficoLinha(pts), 'Média dos últimos 12 meses completos. O mês da edição mais recente ainda está incompleto.') + '</div>';
    },
    atividade: function () {
      var id = ATIVS[iAtv], cam = CAMADAS[id], top = ranking(id).slice(0, 5), em = ranking(id).filter(function (b) { return cam.v(b) > 0; }).length;
      return titulo('Pergunta de quem quer abrir', 'Onde já existem <em>' + esc(nomeAtiv(id).toLowerCase()) + '</em>?') + faixa([contador(totAtiv[id], 'num', 'empresas ativas dessa atividade em Porto Alegre', 0), contador(em, 'num', 'bairros com pelo menos uma', 1)]) + '<div class="grade">' +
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
      var sa = sal.secoes || {}, salarios = barras(Object.keys(sa).filter(function (l) { return ok(sa[l]); }).sort(function (x, y) { return sa[y] - sa[x]; }).slice(0, 6).map(function (l) { return { r: (D.secoes || {})[l] || l, v: sa[l], t: reais(sa[l]) }; }));
      var set = (E.vinculos_setor || []).filter(function (x) { return ok(x[2]); }).sort(function (x, y) { return y[2] - x[2]; }).slice(0, 6);
      return titulo('Trabalho e renda', 'Quanto a cidade <em>emprega</em> e paga') + faixa([contador(vinculos, 'num', 'empregos formais (RAIS ' + (E.ano_rais || '') + ')', 0), contador(remun.p50, 'reais', 'remuneração mediana dos vínculos', 1),
          contador(sal.cidade, 'reais', 'salário médio de admissão (12 meses)', 2), contador(cidade.renda, 'reais', 'renda média do responsável', 3)]) + '<div class="grade g2">' +
        cartao('Quem mais emprega', 'Empregos formais por área da economia', set.length ? barras(set.map(function (x) { return { r: x[1], v: x[2], t: num(x[2]) }; })) : '<p class="vazio">' + SEM + '</p>') +
        cartao('Quanto se paga ao contratar', 'Salário médio de admissão por área, últimos 12 meses', salarios) + '</div>';
    },
    iss: function () {
      var ultimo = iss.serie[iss.serie.length - 1];
      var pontos = iss.serie.map(function (linha, i) {
        var mostraRotulo = i % 6 === 0 && i < iss.serie.length - 4 || i === iss.serie.length - 1;
        return { r: mostraRotulo ? rotuloMes(linha[0]).replace('/20', '/') : '', v: ok(linha[1]) ? linha[1] / 1e6 : null };
      });
      var bairrosIss = mapaIss ? ranking('iss').slice(0, 5).map(function (b) {
        var v = CAMADAS.iss.v(b);
        return { r: b.n, v: v, t: reaisCurtos(v), c: b.c };
      }) : [];
      return titulo('Imposto sobre serviços', 'Arrecadação de <em>ISS</em> em Porto Alegre') + faixa([
        contador(ultimo[1], 'reaisCurtos', 'arrecadado em ' + rotuloMes(iss.competencia), 0),
        contador(iss.acumulado, 'reaisCurtos', 'acumulado em 12 meses', 1),
        contador(iss.variacao, 'variacao', 'variação nominal frente aos 12 meses anteriores', 2)
      ]) + '<div class="grade' + (mapaIss ? ' g2' : '') + '">' +
        cartao('Arrecadação mensal', 'Valores nominais em R$ milhões', graficoLinha(pontos), 'Fonte: Receita Municipal. Exclui dívida ativa.') +
        (mapaIss ? cartao('ISS por bairro do prestador', 'Acumulado de ' + periodoIss, barras(bairrosIss)) : '') + '</div>';
    },
    re: function () {
      var rk = ranking('renda')[0], pop = bairros.slice().sort(function (a, b) { return (b.pop || 0) - (a.pop || 0); })[0], at = ATIVS[0];
      var qa = [['Quantas empresas ativas em Porto Alegre?', ok(cidade.ativas) ? '<b>' + num(cidade.ativas) + '</b> empresas ativas na cidade.' : 'Sem informação.']];
      if (rk) qa.push(['Qual bairro tem a maior renda média?', '<b>' + esc(rk.n) + '</b>, com renda média de <b>' + reais(CAMADAS.renda.v(rk)) + '</b>.']);
      if (pop && ok(pop.pop)) qa.push(['Quais bairros têm mais moradores?', '<b>' + esc(pop.n) + '</b> lidera, com <b>' + num(pop.pop) + '</b> moradores (Censo 2022).']);
      if (at && ok(totAtiv[at])) qa.push(['Quantas empresas de ' + nomeAtiv(at).toLowerCase() + ' existem?', '<b>' + num(totAtiv[at]) + '</b> empresas ativas dessa atividade.']);
      var conv = qa.map(function (x, i) {
        return '<div class="re-par" style="--d:' + (.6 + i * 1.5).toFixed(2) + 's"><p class="re-q">' + esc(x[0]) + '</p><p class="re-r"><i class="re-av" aria-hidden="true">IA</i><span>' + x[1] + '</span></p></div>';
      }).join('');
      return titulo('Pergunte à assistente', 'Conheça a <em>' + esc(nomeAssistente) + '</em>') +
        '<div class="re-cena"><div class="re-lado"><div class="re-mente"></div><p>A ' + esc(nomeAssistente) + ' consulta os mesmos dados das telas e explica o que os números significam.</p>' +
        '<em>Toque em “Pergunte à ' + esc(nomeAssistente) + '” em ' + esc(URL_EXIBIDA) + '</em></div><div class="re-conversa">' + conv + '</div></div>';
    },
    descubra: function () {
      var P = 'fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"';
      var ICONES = {
        mapa: '<svg viewBox="0 0 24 24" ' + P + '><path d="M12 21s7-6.2 7-11.5A7 7 0 0 0 5 9.5C5 14.8 12 21 12 21z"/><circle cx="12" cy="9.5" r="2.4"/></svg>',
        bairros: '<svg viewBox="0 0 24 24" ' + P + '><path d="M4 20V10l5-3v13M9 20V5l6 3v12M15 20v-8l5 2v6M3 20h18"/></svg>',
        panorama: '<svg viewBox="0 0 24 24" ' + P + '><path d="M4 20V9M10 20V4M16 20v-8M22 20H2"/></svg>',
        emprego: '<svg viewBox="0 0 24 24" ' + P + '><rect x="3" y="7" width="18" height="13" rx="2.5"/><path d="M9 7V5a1.5 1.5 0 0 1 1.5-1.5h3A1.5 1.5 0 0 1 15 5v2M3 13h18"/></svg>',
        setores: '<svg viewBox="0 0 24 24" ' + P + '><path d="M12 3v9h9a9 9 0 1 1-9-9z"/><path d="M16 3.5A9 9 0 0 1 20.5 8H16z"/></svg>',
        conjuntura: '<svg viewBox="0 0 24 24" ' + P + '><path d="M3 17l5-5 4 3 8-9"/><path d="M15 6h5v5"/></svg>'
      };
      var ARTE = {  // desenho de fundo de cada cartão
        mapa: '<svg viewBox="0 0 120 70"><g fill="none" stroke="currentColor" stroke-width="1.4"><path d="M8 40l22-24 30 6 34-10 20 24-18 28-36 4-34-10z"/><path d="M30 16l8 30M60 22l-6 34M94 12l-12 30M38 46l44-4"/></g></svg>',
        bairros: '<svg viewBox="0 0 120 70"><g fill="currentColor"><rect x="6" y="36" width="16" height="30" rx="2"/><rect x="28" y="18" width="18" height="48" rx="2"/><rect x="52" y="30" width="16" height="36" rx="2"/><rect x="74" y="8" width="20" height="58" rx="2"/><rect x="100" y="26" width="14" height="40" rx="2"/></g></svg>',
        panorama: '<svg viewBox="0 0 120 70"><g fill="currentColor"><rect x="6" y="44" width="12" height="22" rx="2"/><rect x="26" y="34" width="12" height="32" rx="2"/><rect x="46" y="38" width="12" height="28" rx="2"/><rect x="66" y="22" width="12" height="44" rx="2"/><rect x="86" y="12" width="12" height="54" rx="2"/></g></svg>',
        emprego: '<svg viewBox="0 0 120 70"><g fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><path d="M6 52c14 0 14-26 28-26s14 22 28 22 14-34 28-34 14 18 24 18"/></g></svg>',
        setores: '<svg viewBox="0 0 120 70"><g fill="currentColor"><circle cx="30" cy="38" r="22"/><circle cx="76" cy="26" r="14" opacity=".7"/><circle cx="98" cy="50" r="10" opacity=".5"/><circle cx="62" cy="56" r="8" opacity=".6"/></g></svg>',
        conjuntura: '<svg viewBox="0 0 120 70"><g fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M6 58l22-18 20 10 26-30 20 14 20-22"/></g></svg>'
      };
      var vivo = {
        mapa: ok(bairros.length) ? num(bairros.length) + ' bairros' : '',
        bairros: ok(cidade.renda) ? 'renda média ' + reais(cidade.renda) : '',
        panorama: ok(cidade.ativas) ? num(cidade.ativas) + ' empresas ativas' : '',
        emprego: ok(vinculos) ? num(vinculos) + ' vínculos formais' : '',
        setores: Object.keys(D.secoes || {}).length ? Object.keys(D.secoes).length + ' setores' : '',
        conjuntura: ok(cidade.ab12) ? num(cidade.ab12) + ' aberturas em ' + anos[iFim] : ''
      };
      var itens = [['mapa', 'Mapa dos bairros', 'Veja onde estão as empresas do seu ramo e compare bairros lado a lado.'], ['bairros', 'Retrato dos bairros', 'Moradores, renda, idade e empregos de cada bairro, sempre comparados com a cidade.'],
        ['panorama', 'Empresas', 'Empresas ativas, aberturas e porte, ano a ano.'], ['emprego', 'Emprego e renda', 'Vínculos formais, salários e contratações.'],
        ['setores', 'Setores', 'Como cada atividade da economia evoluiu e onde ela está.'], ['conjuntura', 'Conjuntura', 'O momento da economia da cidade.']];
      return titulo('Para quem tem ou quer abrir uma empresa', 'Tudo isso, e mais, no <em>InvestPOA</em>') + '<div class="recursos">' + itens.map(function (x, i) {
        return '<div class="recurso t' + (i % 3) + '" style="--d:' + (i * .25).toFixed(2) + 's"><div class="rec-arte">' + ARTE[x[0]] + '</div><b class="rec-n">0' + (i + 1) + '</b>' +
          '<span class="rec-icone">' + ICONES[x[0]] + '</span><h2>' + esc(x[1]) + '</h2><p>' + esc(x[2]) + '</p>' +
          (vivo[x[0]] ? '<em class="rec-vivo">' + esc(vivo[x[0]]) + '</em>' : '') +
          '<i>' + esc(URL_EXIBIDA.replace(/\/$/, '') + '/' + x[0]) + '<span aria-hidden="true">→</span></i></div>';
      }).join('') + '</div>';
    },
    bairro: function () {
      var b = bairroEscolhido, v = valor(b), est = b.t ? b.t.est.map(function (x, i) { return { r: rotuloAno(i), v: x, mostrar: true }; }) : [];
      var pa = ranking('todas').indexOf(b) + 1;
      return titulo('Bairro escolhido', esc(b.n) + ' <em>· ' + (ok(v) ? camada.f(v) : SEM) + '</em>') + faixa([contador(b.pop, 'num', 'moradores (Censo 2022)', 0), contador(b.ativas, 'num', 'empresas ativas' + (pa ? ' · ' + pa + 'º entre ' + ranking('todas').length : ''), 1),
          contador(b.ab12, 'num', 'abertas em ' + anos[iFim] + ' (sem MEI)', 2), contador(b.renda, 'reais', 'renda média do responsável', 3)]) + '<div class="grade">' +
        cartao('Empresas ativas no fim de cada ano', 'Mapa: ' + camada.t, est.length ? graficoLinha(est) : '<p class="vazio">Série ' + SEM + '</p>', notaParcial) + '</div>';
    }
  };
  var ORDEM = ['abertura', 'cidade', 'nascem', 'atividade', 'setores', 'emprego', 'atividade', 're', 'descubra'];
  var ABAS = [['abertura', 'Início'], ['cidade', 'Porto Alegre'], ['nascem', 'Aberturas'], ['atividade', 'Por atividade'], ['setores', 'Setores'], ['emprego', 'Emprego e renda'], ['re', nomeAssistente], ['descubra', 'Explore']];
  if (iss) {
    ORDEM.splice(ORDEM.indexOf('emprego') + 1, 0, 'iss');
    ABAS.splice(6, 0, ['iss', 'ISS']);
  }
  var DURACAO = { abertura: 11000, cidade: 15000, nascem: 15000, atividade: 22000, setores: 11000, emprego: 15000, iss: 15000, re: 14000, descubra: 12000, bairro: 15000 };
  // Bairros que a câmera visita em cada cena (do 3º ao 1º, para dar suspense) e o que mostrar no letreiro.
  function planoDe(chave) {
    function topo(id, n, fmt, sufixo) {
      return ranking(id).slice(0, n).reverse().map(function (b) { var v = CAMADAS[id].v(b); return { b: b, valor: v, fmt: function (x) { return fmt(x) + sufixo; } }; });
    }
    if (chave === 'cidade') return topo('todas', 3, num, ' empresas');
    if (chave === 'nascem') return topo('ab12', 3, num, ' abertas em ' + anos[iFim]);
    if (chave === 'atividade') return topo(ATIVS[iAtv], 5, num, ' empresas');
    if (chave === 'emprego') return topo('renda', 3, reais, '');
    if (chave === 'iss' && mapaIss) return topo('iss', 3, reaisCurtos, ' em ISS');
    if (chave === 'bairro' && bairroEscolhido) { var v = valor(bairroEscolhido); return ok(v) ? [{ b: bairroEscolhido, valor: v, fmt: function (x) { return camada.f(x); } }] : []; }
    return [];
  }
  var CAMADA_DA_CENA = { abertura: 'todas', cidade: 'todas', nascem: 'ab12', setores: 'todas', emprego: 'renda', iss: mapaIss ? 'iss' : 'todas', re: 'todas', descubra: 'todas' };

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
    var velho = document.querySelector('.heroi-telao > .bolhas'); if (velho) velho.remove();
    if (tt) { var ht = $('heroi-texto'); ht.innerHTML = tt.innerHTML; tt.remove(); var bo = ht.querySelector('.bolhas'); if (bo) ht.parentNode.appendChild(bo); ht.classList.remove('t'); void ht.offsetWidth; ht.classList.add('t'); }
    if (chave === 'bairro') novo.insertAdjacentHTML('beforeend', '<button type="button" class="voltar" data-voltar>Voltar à exibição automática</button>');
    cenaEl.parentNode.classList.toggle('abertura', chave === 'abertura'); medirRede();
    cenaEl.parentNode.replaceChild(novo, cenaEl); cenaEl = novo;
    var ph = novo.querySelector('.re-mente');
    if (ph && window.IAMente) {  // a mente da Rê (a mesma da assistente do site): um só canvas, trazido para cada exibição da cena
      if (!menteRe) { var cv = document.createElement('canvas'); cv.setAttribute('aria-hidden', 'true'); menteRe = { cv: cv, m: IAMente.criar(cv, { seed: 7741 }) }; }
      ph.appendChild(menteRe.cv); menteRe.m.estado('pensando');
      setTimeout(function () { if (menteRe.cv.parentNode === ph) menteRe.m.estado('falando'); }, 1400);
      setTimeout(function () { if (menteRe.cv.parentNode === ph) menteRe.m.estado('pronta'); }, 9000);
    }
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
    if (ok(porMes12)) f.push('Cerca de <b>' + num(porMes12) + '</b> empresas abrem por mês na cidade (média dos últimos 12 meses completos, sem MEI)');
    ATIVS.slice(0, 4).forEach(function (c) { var t = ranking(c)[0]; if (t) f.push('<b>' + num(totAtiv[c]) + '</b> empresas ativas de ' + esc(nomeAtiv(c).toLowerCase()) + '; o bairro com mais é <b>' + esc(t.n) + '</b>'); });
    if (vinculos) f.push('<b>' + num(vinculos) + '</b> empregos formais na cidade (RAIS ' + (E.ano_rais || '') + ')');
    if (ok(cidade.cresc)) f.push('O número de empresas ativas cresceu <b>' + dec(cidade.cresc) + '%</b> ao ano entre ' + anos[iIni] + ' e ' + anos[iFim]);
    f.push('Fale com a <b>' + esc(nomeAssistente) + '</b>, a assistente do InvestPOA: pergunte sobre empresas, renda, população e emprego dos bairros');
    f.push('Procure o seu ramo no mapa: <b>' + esc(URL_EXIBIDA) + '</b>');
    if (rotuloComp) f.push('Cadastro de empresas: edição de ' + rotuloComp + ' · Censo 2022 · RAIS ' + (E.ano_rais || '') + ' · só dados agregados por bairro');
    var tr = $('fatos');
    var html = f.map(function (x) { return '<span>' + x + '</span>'; }).join('');
    // Duas cópias seguidas: ao terminar a primeira, a segunda já está na tela e o laço recomeça sem vazio.
    tr.innerHTML = html + html;
    tr.style.setProperty('--dur', Math.max(70, tr.textContent.length * .1) + 's');
  }

  // Pulsos do rodapé: números e séries da cidade que se redesenham em ciclo, para o rodapé nunca ficar parado.
  function mini(serie) {
    var v = serie.filter(ok); if (v.length < 2) return '';
    var lo = Math.min.apply(null, v), hi = Math.max.apply(null, v), w = 160, h = 48, pad = 5;
    var X = function (i) { return pad + (w - 2 * pad) * i / (v.length - 1); }, Y = function (x) { return h - pad - (h - 2 * pad) * (hi === lo ? .5 : (x - lo) / (hi - lo)); };
    var d = v.map(function (x, i) { return (i ? 'L' : 'M') + X(i).toFixed(1) + ' ' + Y(x).toFixed(1); }).join('');
    return '<svg viewBox="0 0 ' + w + ' ' + h + '" preserveAspectRatio="none"><path pathLength="1" d="' + d + '"/><path class="ponto" d="M' + X(v.length - 1).toFixed(1) + ' ' + Y(v[v.length - 1]).toFixed(1) + 'h0"/></svg>';
  }
  var cagedMeses = ((E.caged || {}).meses || []).map(function (x) { return x[1]; });
  var contrata12 = cagedMeses.length >= 13 ? soma(cagedMeses.slice(-13, -1)) / 12 : null;
  var PULSOS = [
    { n: cidade.ativas, f: 'num', t: 'empresas ativas na cidade', s: tEst },
    { n: porMes12, f: 'num', t: 'empresas abrem por mês (média de 12 meses, sem MEI)', s: mensal.v.slice(-36) },
    { n: contrata12, f: 'num', t: 'contratações formais por mês (média de 12 meses)', s: cagedMeses }
  ];
  function pulsos() {
    $('pulsos').innerHTML = PULSOS.map(function (p) {
      return '<div class="pulso"><div><b data-n="' + (ok(p.n) ? p.n : '') + '" data-f="' + p.f + '">' + (ok(p.n) ? '0' : SEM) + '</b><small>' + esc(p.t) + '</small></div>' + mini(p.s) + '</div>';
    }).join('');
    Array.prototype.forEach.call($('pulsos').querySelectorAll('[data-n]'), function (el) { animarNumero(el, +el.dataset.n, FORMATOS[el.dataset.f]); });
  }
  setInterval(pulsos, 14000);

  // Relógio e rótulo do modo.
  var dias = new Intl.DateTimeFormat('pt-BR', { weekday: 'long', day: 'numeric', month: 'long' });
  function relogio() {
    var d = new Date();
    $('hora').textContent = d.toLocaleTimeString('pt-BR');
    $('data').textContent = dias.format(d);
    var m = $('modo');
    if (est.pausado) { m.className = 'modo pausa'; m.innerHTML = '<i></i>Pausado'; }
    else if (est.modo === 'manual') { m.className = 'modo manual'; m.innerHTML = '<i></i>Você escolheu · volta em ' + Math.ceil(est.espera / 1000) + ' s'; }
    else { m.className = 'modo'; m.innerHTML = '<i></i>Exibição contínua'; }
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

  // A mesma rede de pontos no topo.
  var redeTopo = $('rede-topo'), rtx = redeTopo.getContext('2d'), tw = 0, th = 0, nosTopo = [];
  function medirTopo() {
    var r = redeTopo.getBoundingClientRect(); if (r.width < 10) return;
    tw = r.width; th = r.height; redeTopo.width = tw * dpr; redeTopo.height = th * dpr;
    nosTopo = [];
    for (var i = 0, n = Math.min(90, Math.round(tw * th / 4200)); i < n; i++) nosTopo.push({ x: Math.random() * tw, y: Math.random() * th, vx: (Math.random() - .5) * .5, vy: (Math.random() - .5) * .35, r: 1 + Math.random() * 1.6 });
  }
  function desenharTopo() {
    if (!tw) return;
    rtx.setTransform(dpr, 0, 0, dpr, 0, 0); rtx.clearRect(0, 0, tw, th);
    for (var i = 0; i < nosTopo.length; i++) {
      var a = nosTopo[i]; a.x += a.vx; a.y += a.vy;
      if (a.x < 0 || a.x > tw) a.vx *= -1; if (a.y < 0 || a.y > th) a.vy *= -1;
      for (var j = i + 1; j < nosTopo.length; j++) {
        var b = nosTopo[j], d = Math.hypot(a.x - b.x, a.y - b.y);
        if (d < 130) { rtx.strokeStyle = 'rgba(183,204,252,' + (.4 * (1 - d / 130)).toFixed(3) + ')'; rtx.lineWidth = .8; rtx.beginPath(); rtx.moveTo(a.x, a.y); rtx.lineTo(b.x, b.y); rtx.stroke(); }
      }
      rtx.fillStyle = 'rgba(217,230,255,.8)'; rtx.beginPath(); rtx.arc(a.x, a.y, a.r, 0, 6.2832); rtx.fill();
    }
  }
  window.addEventListener('resize', medirTopo);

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
    desenharTopo();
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
  medirTopo();
  legenda();
  Array.prototype.forEach.call($('chips').children, function (c) { c.classList.toggle('ativo', c.dataset.k === camada.id); });
  fatos();
  pulsos();
  manterAcesa();
  relogio();
  proxima();
  requestAnimationFrame(laco);
})();
