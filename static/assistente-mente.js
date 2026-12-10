/* A mente da Rê: um círculo que parece estar pensando.
 *
 * - Dentro: uma rede de neurônios em 3D, densa, que gira devagar. Cada neurônio é envolvido por uma pequena malha
 *   (a membrana dele), e as membranas vizinhas se ligam entre si.
 * - Por fora: uma malha em forma de casca, que envolve a rede inteira, por todos os lados (frente, fundo e borda),
 *   e se deforma de leve. Fios ligam a casca aos neurônios mais próximos.
 * - Sinais correm por todos os fios: do neurônio para a membrana, para a casca e de volta. É a extensão da mente da Rê.
 *
 * Estados: pronta (calma), pensando (rede dispara sem parar, casca ondula mais), falando (respira e ondas saem).
 *
 * Uso: var m = IAMente.criar(canvas, {mini: true}); m.estado('pensando');
 */
(function () {
  'use strict';
  var TAU = Math.PI * 2;
  var COR = [183, 204, 252];                           // azul claro da marca
  var ESTADOS = {
    pronta:   { giro: 0.22, taxa: 3,  vel: 1.3, saltos: 4, respira: 0,    defor: 0.025 },
    pensando: { giro: 1.0,  taxa: 28, vel: 3.2, saltos: 7, respira: 0.5,  defor: 0.07 },
    falando:  { giro: 0.45, taxa: 10, vel: 2.2, saltos: 5, respira: 0.35, defor: 0.045 }
  };
  var CASCA = 1.06;                                    // raio da casca, em relação à rede
  var reduzido = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;

  function semente(s) { return function () { s = (Math.imul(s, 1664525) + 1013904223) >>> 0; return s / 4294967296; }; }

  var halo;
  function sprite() {
    if (halo) return halo;
    halo = document.createElement('canvas'); halo.width = halo.height = 64;
    var x = halo.getContext('2d'), g = x.createRadialGradient(32, 32, 0, 32, 32, 32);
    g.addColorStop(0, 'rgba(255,255,255,1)'); g.addColorStop(0.2, 'rgba(' + COR.join(',') + ',.8)');
    g.addColorStop(0.55, 'rgba(' + COR.join(',') + ',.2)'); g.addColorStop(1, 'rgba(' + COR.join(',') + ',0)');
    x.fillStyle = g; x.fillRect(0, 0, 64, 64);
    return halo;
  }

  function criar(canvas, opc) {
    var mini = !!(opc && opc.mini);
    var rand = semente((opc && opc.seed) || 7741);
    function gauss() { return (rand() + rand() + rand() - 1.5) * 1.3; }
    var ctx = canvas.getContext('2d');
    var W = 0, H = 0, cx = 0, cy = 0, R = 1, tam = 1, dpr = 1;
    var tempo = 0, ang = 0, giro = ESTADOS.pronta.giro, defor = ESTADOS.pronta.defor, respira = 0, resto = 0, proxOnda = 0;
    var nome = 'pronta', par = ESTADOS.pronta;

    // ---------------------------------------------------------------- neurônios: espalhados pela bola, com aglomerados
    var P = [], i, j, k;                               // k:0 neurônio, k:1 vértice da casca, k:2 vértice da membrana
    var N = (opc && opc.nos) || (mini ? 64 : 150), centros = [];
    for (i = 0; i < 6; i++) {
      var u = rand() * TAU, v = 2 * rand() - 1, sv = Math.sqrt(1 - v * v), rc = Math.cbrt(rand()) * 0.6;
      centros.push([rc * sv * Math.cos(u), rc * v, rc * sv * Math.sin(u)]);
    }
    for (i = 0; i < N; i++) {
      var x, y, z, tent = 0;
      do {
        if (rand() < 0.45) { var c = centros[Math.floor(rand() * centros.length)]; x = c[0] + gauss() * 0.28; y = c[1] + gauss() * 0.28; z = c[2] + gauss() * 0.28; }
        else { var uu = rand() * TAU, vv = 2 * rand() - 1, sw = Math.sqrt(1 - vv * vv), rr = 0.9 * Math.cbrt(rand()); x = rr * sw * Math.cos(uu); y = rr * vv; z = rr * sw * Math.sin(uu); }
        tent++;
      } while (Math.hypot(x, y, z) > 0.9 && tent < 30);
      var lg = Math.hypot(x, y, z); if (lg > 0.9) { x *= 0.9 / lg; y *= 0.9 / lg; z *= 0.9 / lg; }
      P.push({ k: 0, x: x, y: y, z: z, hub: rand() < 0.15, ph: rand() * TAU, fl: 0 });
    }
    var nNos = P.length;

    // ---------------------------------------------------------------- membrana: malha pequena em volta de cada neurônio
    var membranaDe = {};
    for (i = 0; i < nNos; i++) {
      var m = P[i].hub ? 7 : (rand() < 0.5 ? 4 : 0), rho = P[i].hub ? 0.13 : 0.075;
      for (k = 0; k < m; k++) {
        var yy = 1 - 2 * (k + 0.5) / m, rq = Math.sqrt(1 - yy * yy), fi = k * 2.399963 + rand() * 0.6;
        P.push({ k: 2, o: i, ox: rq * Math.cos(fi) * rho, oy: yy * rho, oz: rq * Math.sin(fi) * rho, ph: rand() * TAU, fl: 0 });
        (membranaDe[i] = membranaDe[i] || []).push(P.length - 1);
      }
    }
    var cascaBase = P.length;

    // ---------------------------------------------------------------- casca: malha que envolve tudo (esfera de Fibonacci)
    var NV = (opc && opc.casca) || (mini ? 110 : 250);
    for (i = 0; i < NV; i++) {
      var ys = 1 - 2 * (i + 0.5) / NV, rs = Math.sqrt(1 - ys * ys), fs = i * 2.399963;
      P.push({ k: 1, dx: rs * Math.cos(fs), dy: ys, dz: rs * Math.sin(fs), ph: rand() * TAU, fl: 0 });
    }
    var T = P.length, adj = [], E = [], chaves = {};
    for (i = 0; i < T; i++) adj.push([]);
    function ligar(a, b, w) {
      var key = a < b ? a + '-' + b : b + '-' + a;
      if (a === b || chaves[key]) return;
      chaves[key] = 1; E.push({ a: a, b: b, w: w });
      adj[a].push(E.length - 1); adj[b].push(E.length - 1);
    }
    function repouso(q) {
      var p = P[q];
      if (p.k === 0) return [p.x, p.y, p.z];
      if (p.k === 2) return [P[p.o].x + p.ox, P[p.o].y + p.oy, P[p.o].z + p.oz];
      return [p.dx * CASCA, p.dy * CASCA, p.dz * CASCA];
    }
    function dist(a, b) { var A = repouso(a), B = repouso(b); return Math.hypot(A[0] - B[0], A[1] - B[1], A[2] - B[2]); }

    // neurônio com os 3 mais próximos (hubs, 5) e algumas ligações longas entre regiões
    for (i = 0; i < nNos; i++) {
      var viz = [];
      for (j = 0; j < nNos; j++) if (j !== i) viz.push([j, dist(i, j)]);
      viz.sort(function (p, q) { return p[1] - q[1]; });
      for (k = 0; k < (P[i].hub ? 5 : 3); k++) ligar(i, viz[k][0], 0);
      if (rand() < 0.16) { var longe = Math.floor(rand() * nNos); if (dist(i, longe) < 1.1) ligar(i, longe, 0); }
    }
    // membrana: ligada ao neurônio e aos dois vizinhos dela
    Object.keys(membranaDe).forEach(function (no) {
      var vs = membranaDe[no];
      vs.forEach(function (v) {
        ligar(v, +no, 4);
        var viz = vs.filter(function (u) { return u !== v; }).map(function (u) { return [u, dist(v, u)]; }).sort(function (p, q) { return p[1] - q[1]; });
        for (var n = 0; n < Math.min(2, viz.length); n++) ligar(v, viz[n][0], 3);
      });
    });
    // membranas vizinhas se ligam (no máximo 2 ligações por ponto)
    var uso = {};
    for (i = nNos; i < cascaBase; i++) for (j = i + 1; j < cascaBase; j++) {
      if (P[i].o === P[j].o || (uso[i] || 0) >= 2 || (uso[j] || 0) >= 2) continue;
      if (dist(i, j) < 0.22) { ligar(i, j, 5); uso[i] = (uso[i] || 0) + 1; uso[j] = (uso[j] || 0) + 1; }
    }
    // casca: cada vértice liga aos 5 mais próximos, formando uma malha de triângulos
    for (i = cascaBase; i < T; i++) {
      var vc = [];
      for (j = cascaBase; j < T; j++) if (j !== i) vc.push([j, dist(i, j)]);
      vc.sort(function (p, q) { return p[1] - q[1]; });
      for (k = 0; k < 5; k++) ligar(i, vc[k][0], 1);
    }
    // fios da casca aos neurônios mais próximos: a casca "segura" a rede
    for (i = cascaBase; i < T; i += 2) {
      var melhor = -1, dm = 9;
      for (j = 0; j < nNos; j++) { var dd = dist(i, j); if (dd < dm) { dm = dd; melhor = j; } }
      if (melhor >= 0 && dm < 0.5) ligar(i, melhor, 2);
    }

    // ---------------------------------------------------------------- sinais
    var pulsos = [], ondas = [];
    function novoPulso(e, de, hops, v) { pulsos.push({ e: e, de: de, para: E[e].a === de ? E[e].b : E[e].a, t: 0, hops: hops, v: v }); }
    function disparar() {
      if (pulsos.length > (mini ? 24 : 90) || !E.length) return;
      var e = Math.floor(rand() * E.length);
      novoPulso(e, rand() < 0.5 ? E[e].a : E[e].b, par.saltos, par.vel * (0.8 + rand() * 0.5));
    }
    function chegou(p) {
      P[p.para].fl = 1;
      if (p.hops <= 0) return false;
      var cand = adj[p.para].filter(function (e) { return e !== p.e; });
      if (!cand.length) return false;
      var e = cand[Math.floor(rand() * cand.length)];
      p.e = e; p.de = p.para; p.para = E[e].a === p.de ? E[e].b : E[e].a; p.t = 0; p.hops--;
      return true;
    }

    // ---------------------------------------------------------------- desenho
    var PX = new Float32Array(T), PY = new Float32Array(T), PZ = new Float32Array(T);
    function projetar(esc) {
      var ca = Math.cos(ang), sa = Math.sin(ang), inc = 0.38 + Math.sin(tempo * 0.3) * 0.15, ci = Math.cos(inc), si = Math.sin(inc);
      var q, p, X, Y, Z, x, y, z, w, df;
      for (q = 0; q < T; q++) {
        p = P[q];
        if (p.k === 0) { X = p.x; Y = p.y; Z = p.z; }
        else if (p.k === 2) { w = 1 + defor * 7 * Math.sin(tempo * 0.9 + p.ph); var n = P[p.o]; X = n.x + p.ox * w; Y = n.y + p.oy * w; Z = n.z + p.oz * w; }
        else {                                          // a casca ondula: o raio varia com a direção e com o tempo
          df = defor * (0.6 * Math.sin(3 * p.dx + 2 * p.dy + tempo * 0.8 + p.ph * 0.2) + 0.4 * Math.sin(4 * p.dz - 3 * p.dy - tempo * 1.1));
          w = CASCA * (1 + df); X = p.dx * w; Y = p.dy * w; Z = p.dz * w;
        }
        x = X * ca + Z * sa; z = -X * sa + Z * ca; y = Y * ci - z * si; z = Y * si + z * ci;
        PX[q] = cx + x * R * esc; PY[q] = cy + y * R * esc; PZ[q] = z;
      }
    }
    function brilhar(x, y, raio, alfa) {                // luz aditiva só nos brilhos
      ctx.globalCompositeOperation = 'lighter'; ctx.globalAlpha = Math.min(1, alfa);
      ctx.drawImage(sprite(), x - raio, y - raio, raio * 2, raio * 2);
      ctx.globalCompositeOperation = 'source-over';
    }

    var ALFA = { 1: [0.1, 0.2, 0.5], 2: [0.08, 0.16, 0.3], 0: [0.14, 0.3, 0.52], 3: [0.2, 0.34, 0.55], 4: [0.1, 0.18, 0.3], 5: [0.14, 0.26, 0.4] };
    var ORDEM = [1, 2, 0, 5, 4, 3];                      // casca por baixo, membranas por cima
    var lotes = {};
    ORDEM.forEach(function (w) { lotes[w] = [[], [], []]; });

    function desenhar() {
      if (!W || !H) return;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, W, H);
      ctx.globalCompositeOperation = 'source-over';
      var esc = 1 + respira * 0.035 * Math.sin(tempo * 5), q, p, e, a, b, atividade = Math.min(1, pulsos.length / 20);
      projetar(esc);

      var g = ctx.createRadialGradient(cx, cy, 0, cx, cy, R * esc * CASCA);   // o meio nunca fica escuro
      g.addColorStop(0, 'rgba(120,160,255,' + (0.2 + 0.16 * atividade).toFixed(3) + ')'); g.addColorStop(1, 'rgba(120,160,255,0)');
      ctx.globalAlpha = 1; ctx.fillStyle = g; ctx.fillRect(cx - R * 1.6, cy - R * 1.6, R * 3.2, R * 3.2);

      ondas.forEach(function (o) {
        ctx.globalAlpha = Math.max(0, (1 - o.r) * 0.45); ctx.strokeStyle = 'rgb(' + COR.join(',') + ')'; ctx.lineWidth = tam;
        ctx.beginPath(); ctx.arc(cx, cy, R * esc * (CASCA + 0.05 + o.r * 0.3), 0, TAU); ctx.stroke();
      });

      ORDEM.forEach(function (w) { lotes[w][0].length = lotes[w][1].length = lotes[w][2].length = 0; });
      for (q = 0; q < E.length; q++) {
        e = E[q]; var zm = (PZ[e.a] + PZ[e.b]) / 2, bin;
        if (e.w === 1 || e.w === 2) { var rim = 1 - Math.min(1, Math.abs(zm)); bin = rim < 0.4 ? 0 : rim < 0.75 ? 1 : 2; }   // casca: forte na borda
        else bin = zm < -0.3 ? 0 : zm < 0.3 ? 1 : 2;                                                                       // resto: forte na frente
        lotes[e.w][bin].push(e);
      }
      ctx.strokeStyle = 'rgb(' + COR.join(',') + ')'; ctx.lineWidth = mini ? 0.55 : 0.7;
      ORDEM.forEach(function (w) {
        for (var d = 0; d < 3; d++) {
          ctx.globalAlpha = ALFA[w][d]; ctx.beginPath();
          for (var n = 0; n < lotes[w][d].length; n++) { a = lotes[w][d][n].a; b = lotes[w][d][n].b; ctx.moveTo(PX[a], PY[a]); ctx.lineTo(PX[b], PY[b]); }
          ctx.stroke();
        }
      });

      for (q = cascaBase; q < T; q++) {                                         // vértices da casca: mais fortes na borda
        p = P[q]; var rm = 1 - Math.min(1, Math.abs(PZ[q])), zc = (0.5 + 1.1 * rm * rm + p.fl * 1.2) * tam;
        ctx.globalAlpha = 0.25 + 0.6 * rm * rm + 0.5 * p.fl; ctx.fillStyle = p.fl > 0.3 ? '#fff' : 'rgb(' + COR.join(',') + ')';
        ctx.fillRect(PX[q] - zc / 2, PY[q] - zc / 2, zc, zc);
      }
      for (q = nNos; q < cascaBase; q++) {                                      // vértices das membranas
        p = P[q]; var zn = (PZ[q] + 1) / 2, zs = (0.55 + 0.5 * zn + p.fl) * tam;
        ctx.globalAlpha = 0.3 + 0.45 * zn + 0.5 * p.fl; ctx.fillStyle = p.fl > 0.3 ? '#fff' : 'rgb(' + COR.join(',') + ')';
        ctx.fillRect(PX[q] - zs / 2, PY[q] - zs / 2, zs, zs);
      }
      for (q = 0; q < nNos; q++) {                                              // neurônios
        p = P[q]; var zq = (PZ[q] + 1) / 2, f = p.fl, ra = ((p.hub ? 1.8 : 1) * (0.55 + 0.55 * zq) + f * 1.2) * tam;
        ctx.globalAlpha = 0.45 + 0.5 * zq; ctx.fillStyle = f > 0.3 ? '#fff' : 'rgb(' + COR.join(',') + ')';
        ctx.beginPath(); ctx.arc(PX[q], PY[q], ra * 0.75, 0, TAU); ctx.fill();
        if (p.hub || f > 0.05) brilhar(PX[q], PY[q], ra * (p.hub ? 3.2 : 4), (p.hub ? 0.12 + 0.2 * zq : 0.05) + 0.65 * f);
      }

      pulsos.forEach(function (s) {                                             // sinais correndo pelos fios
        var ax = PX[s.de], ay = PY[s.de], bx = PX[s.para], by = PY[s.para], t0 = Math.max(0, s.t - 0.35);
        ctx.globalAlpha = 0.85; ctx.lineWidth = tam * 0.9; ctx.strokeStyle = '#fff'; ctx.beginPath();
        ctx.moveTo(ax + (bx - ax) * t0, ay + (by - ay) * t0); ctx.lineTo(ax + (bx - ax) * s.t, ay + (by - ay) * s.t); ctx.stroke();
        brilhar(ax + (bx - ax) * s.t, ay + (by - ay) * s.t, 4 * tam, 0.8);
      });
      ctx.globalAlpha = 1; ctx.globalCompositeOperation = 'source-over';
    }

    function passo(dt) {
      tempo += dt;
      giro += (par.giro - giro) * Math.min(1, dt * 2.5);
      defor += (par.defor - defor) * Math.min(1, dt * 2);
      respira += (par.respira - respira) * Math.min(1, dt * 3);
      ang += giro * dt;
      resto += par.taxa * dt;
      while (resto >= 1) { resto -= 1; disparar(); }
      for (var q = pulsos.length - 1; q >= 0; q--) {
        var s = pulsos[q]; s.t += s.v * dt;
        if (s.t >= 1 && !chegou(s)) { pulsos[q] = pulsos[pulsos.length - 1]; pulsos.pop(); }
      }
      for (q = 0; q < T; q++) if (P[q].fl > 0) P[q].fl = Math.max(0, P[q].fl - dt * 1.8);
      if (nome === 'falando') { proxOnda -= dt; if (proxOnda <= 0) { ondas.push({ r: 0 }); proxOnda = 0.6; } }
      for (q = ondas.length - 1; q >= 0; q--) { ondas[q].r += dt * 0.8; if (ondas[q].r > 1) ondas.splice(q, 1); }
      desenhar();
    }

    function medir() {
      var rect = canvas.getBoundingClientRect();
      W = rect.width; H = rect.height; dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.max(1, Math.round(W * dpr)); canvas.height = Math.max(1, Math.round(H * dpr));
      cx = W / 2; cy = H / 2; R = Math.min(W, H) * 0.5 * 0.82 / CASCA;          // a casca toca quase a borda do espaço
      tam = Math.max(0.65, R / 42);
      desenhar();
    }
    if (window.ResizeObserver) new ResizeObserver(medir).observe(canvas); else medir();

    for (i = 0; i < 10; i++) disparar();
    var api = {
      passo: passo, desenhar: desenhar, _debug: function () { return { P: P, E: E, PX: PX, PY: PY, PZ: PZ }; },
      visivel: function () { return api.ativo !== false && canvas.getClientRects().length > 0 && W > 0; },
      estado: function (n) { if (!ESTADOS[n]) return; nome = n; par = ESTADOS[n]; if (reduzido) { for (var q = 0; q < 12; q++) disparar(); desenhar(); } }
    };
    vivas.push(api); iniciar();
    return api;
  }

  var vivas = [], quadro = 0, ultimo = 0;
  function laco(agora) {
    quadro = requestAnimationFrame(laco);
    var dt = Math.min(0.05, (agora - ultimo) / 1000 || 0); ultimo = agora;
    for (var k = 0; k < vivas.length; k++) if (vivas[k].visivel()) vivas[k].passo(dt);
  }
  function iniciar() { if (!reduzido && !quadro && !document.hidden) { ultimo = performance.now(); quadro = requestAnimationFrame(laco); } }
  document.addEventListener('visibilitychange', function () { if (document.hidden) { cancelAnimationFrame(quadro); quadro = 0; } else iniciar(); });

  window.IAMente = { criar: criar };
})();
