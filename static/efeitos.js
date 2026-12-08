(function () {
  'use strict';
  var reduzido = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var raiz = document.documentElement;
  var heroi = document.querySelector('.heroi');
  var formato = new Intl.NumberFormat('pt-BR');

  // Progresso de leitura e topo que ganha vidro ao rolar.
  var barra = document.createElement('div');
  barra.className = 'fx-progresso';
  document.body.appendChild(barra);
  var topo = document.querySelector('.topo');
  function aoRolar() {
    var total = raiz.scrollHeight - innerHeight;
    barra.style.transform = 'scaleX(' + (total > 0 ? scrollY / total : 0) + ')';
    topo.classList.toggle('fx-rolou', scrollY > 20);
  }
  addEventListener('scroll', aoRolar, { passive: true });
  aoRolar();

  if (reduzido) return;
  document.body.classList.add('fx-pronto-js');

  // Camadas do herói: grade, feixe, luz do ponteiro e rede de pontos.
  var grade = document.createElement('div'); grade.className = 'fx-grade';
  var luz = document.createElement('div'); luz.className = 'fx-luz';
  var rede = document.createElement('canvas'); rede.className = 'fx-rede';
  heroi.prepend(luz, grade, rede);
  var ctx = rede.getContext('2d');
  var w, h, dpr, nos = [], ponteiro = { x: -999, y: -999 }, visivel = true;

  function medir() {
    dpr = Math.min(devicePixelRatio || 1, 2);
    w = heroi.clientWidth; h = heroi.clientHeight;
    rede.width = w * dpr; rede.height = h * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    var qtd = Math.min(110, Math.round(w * h / 11000));
    nos = [];
    for (var i = 0; i < qtd; i++) {
      nos.push({ x: Math.random() * w, y: Math.random() * h, vx: (Math.random() - .5) * .35, vy: (Math.random() - .5) * .35, r: 1 + Math.random() * 1.6, f: Math.random() * 6.28 });
    }
  }
  medir();
  addEventListener('resize', medir);
  heroi.addEventListener('pointermove', function (e) {
    var l = heroi.getBoundingClientRect();
    ponteiro.x = e.clientX - l.left; ponteiro.y = e.clientY - l.top;
    luz.style.transform = 'translate(' + ponteiro.x + 'px,' + ponteiro.y + 'px)';
  });
  heroi.addEventListener('pointerleave', function () { ponteiro.x = ponteiro.y = -999; });
  new IntersectionObserver(function (e) { visivel = e[0].isIntersecting; }).observe(heroi);

  function quadro(t) {
    requestAnimationFrame(quadro);
    if (!visivel || document.hidden) return;
    ctx.clearRect(0, 0, w, h);
    var i, j, a, b, dx, dy, d;
    for (i = 0; i < nos.length; i++) {
      a = nos[i];
      a.x += a.vx; a.y += a.vy;
      if (a.x < 0 || a.x > w) a.vx *= -1;
      if (a.y < 0 || a.y > h) a.vy *= -1;
      dx = a.x - ponteiro.x; dy = a.y - ponteiro.y; d = Math.hypot(dx, dy);
      if (d < 150 && d > 0) { a.x += dx / d * (150 - d) * .02; a.y += dy / d * (150 - d) * .02; }
      for (j = i + 1; j < nos.length; j++) {
        b = nos[j];
        d = Math.hypot(a.x - b.x, a.y - b.y);
        if (d < 125) {
          ctx.strokeStyle = 'rgba(183,204,252,' + (.34 * (1 - d / 125)) + ')';
          ctx.lineWidth = .8;
          ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke();
        }
      }
      d = Math.hypot(a.x - ponteiro.x, a.y - ponteiro.y);
      if (d < 190) {
        ctx.strokeStyle = 'rgba(255,255,255,' + (.65 * (1 - d / 190)) + ')';
        ctx.lineWidth = 1;
        ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(ponteiro.x, ponteiro.y); ctx.stroke();
      }
      var brilho = .55 + .45 * Math.sin(t / 700 + a.f);
      ctx.fillStyle = 'rgba(217,230,255,' + brilho + ')';
      ctx.beginPath(); ctx.arc(a.x, a.y, a.r, 0, 6.283); ctx.fill();
    }
  }
  requestAnimationFrame(quadro);

  // "empreende." digitado.
  var em = document.querySelector('.heroi h1 em');
  var texto = em.textContent;
  em.setAttribute('aria-label', texto);
  em.textContent = '';
  em.classList.add('fx-digita');
  var pos = 0;
  setTimeout(function passo() {
    em.textContent = texto.slice(0, ++pos);
    if (pos < texto.length) setTimeout(passo, 85 + Math.random() * 70);
    else em.classList.add('fx-pronto');
  }, 700);

  // Faixa de dados rolando.
  var T = window.TERRITORIAL, E = window.EMPREGO;
  if (T && E) {
    var u = T.anos.length - 1;
    var ativas = T.bairros.reduce(function (s, x) { return s + x.est[u]; }, 0);
    var mei = T.bairros.reduce(function (s, x) { return s + x.mei[u]; }, 0);
    var saldo = E.caged.meses.slice(-12).reduce(function (s, m) { return s + m[1] - m[2]; }, 0);
    var itens = [
      ['Empresas ativas', formato.format(ativas)],
      ['Bairros mapeados', formato.format(T.bairros.length)],
      ['Empresas MEI', Math.round(100 * mei / ativas) + '%'],
      ['Vínculos formais', formato.format(E.vinculos_ativos)],
      ['Saldo de empregos em 12 meses', (saldo > 0 ? '+' : '') + formato.format(saldo)],
      ['Série histórica', 'desde ' + T.anos[0]]
    ];
    var html = itens.map(function (i) { return '<span class="fx-faixa-item"><i></i>' + i[0] + ' <b>' + i[1] + '</b></span>'; }).join('');
    var faixa = document.createElement('div');
    faixa.className = 'fx-faixa';
    faixa.setAttribute('aria-hidden', 'true');
    faixa.innerHTML = '<div class="fx-faixa-trilho">' + html + html + html + html + '</div>';
    heroi.after(faixa);
  }

  // Varredura de radar sobre o mapa.
  var terr = document.querySelector('.atlas-territorio');
  var varre = document.createElement('div'); varre.className = 'fx-varredura';
  terr.appendChild(varre);

  // Revelar ao rolar, em cascata.
  var alvos = document.querySelectorAll('.indicadores-inicio, .explorar .titulo, .trio, .fontes, .projeto');
  var io = new IntersectionObserver(function (es) {
    es.forEach(function (e) {
      if (!e.isIntersecting) return;
      e.target.classList.add('fx-visivel');
      io.unobserve(e.target);
      if (e.target.classList.contains('indicadores-inicio')) contar(e.target);
    });
  }, { threshold: .15 });
  alvos.forEach(function (el, i) {
    el.classList.add('fx-revela');
    io.observe(el);
  });

  // Contadores.
  function contar(bloco) {
    bloco.querySelectorAll('.v').forEach(function (v) {
      var original = v.textContent;
      var numero = parseInt(original.replace(/\D/g, ''), 10);
      var sufixo = original.replace(/[\d.\s]/g, '');
      if (!numero) return;
      var ini = performance.now(), dur = 1900;
      (function tic(agora) {
        var p = Math.min(1, (agora - ini) / dur);
        v.textContent = formato.format(Math.round(numero * (1 - Math.pow(1 - p, 4)))) + sufixo;
        if (p < 1) requestAnimationFrame(tic); else v.textContent = original;
      })(ini);
    });
  }

  // Cards: inclinação 3D e brilho que segue o ponteiro.
  document.querySelectorAll('.porta').forEach(function (c) {
    c.addEventListener('pointermove', function (e) {
      if (e.pointerType === 'touch') return;
      var l = c.getBoundingClientRect();
      var x = (e.clientX - l.left) / l.width, y = (e.clientY - l.top) / l.height;
      c.style.setProperty('--mx', x * 100 + '%');
      c.style.setProperty('--my', y * 100 + '%');
      c.style.transform = 'rotateX(' + ((.5 - y) * 9) + 'deg) rotateY(' + ((x - .5) * 11) + 'deg) translateY(-4px)';
    });
    c.addEventListener('pointerleave', function () { c.style.transform = ''; });
  });

  // Botão magnético.
  var botao = document.querySelector('.heroi .botao');
  botao.addEventListener('pointermove', function (e) {
    var l = botao.getBoundingClientRect();
    botao.style.transform = 'translate(' + ((e.clientX - l.left - l.width / 2) * .18) + 'px,' + ((e.clientY - l.top - l.height / 2) * .28) + 'px)';
  });
  botao.addEventListener('pointerleave', function () { botao.style.transform = ''; });
})();
