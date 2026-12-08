(function () {
  'use strict';
  // Efeitos comuns às páginas internas: cabeçalho vivo, progresso de leitura.
  if (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  var cab = document.querySelector('.cabecalho-painel');
  if (!cab) return;
  document.body.classList.add('fxm');

  // Cabeçalho: grade, feixe e rede de pontos que reage ao ponteiro.
  var grade = document.createElement('div'); grade.className = 'fxm-grade';
  var feixe = document.createElement('div'); feixe.className = 'fxm-feixe';
  var rede = document.createElement('canvas'); rede.className = 'fxm-rede';
  cab.prepend(rede, grade, feixe);
  var ctx = rede.getContext('2d');
  var w, h, nos = [], p = { x: -999, y: -999 }, visivel = true;
  function medir() {
    var d = Math.min(devicePixelRatio || 1, 2);
    w = cab.clientWidth; h = cab.clientHeight;
    rede.width = w * d; rede.height = h * d;
    ctx.setTransform(d, 0, 0, d, 0, 0);
    nos = [];
    for (var i = 0, n = Math.min(70, Math.round(w * h / 5200)); i < n; i++)
      nos.push({ x: Math.random() * w, y: Math.random() * h, vx: (Math.random() - .5) * .3, vy: (Math.random() - .5) * .3, f: Math.random() * 6.28 });
  }
  medir(); addEventListener('resize', medir);
  cab.addEventListener('pointermove', function (e) { var l = cab.getBoundingClientRect(); p.x = e.clientX - l.left; p.y = e.clientY - l.top; });
  cab.addEventListener('pointerleave', function () { p.x = p.y = -999; });
  new IntersectionObserver(function (e) { visivel = e[0].isIntersecting; }).observe(cab);
  (function quadro(t) {
    requestAnimationFrame(quadro);
    if (!visivel || document.hidden) return;
    ctx.clearRect(0, 0, w, h);
    for (var i = 0; i < nos.length; i++) {
      var a = nos[i], j, d;
      a.x += a.vx; a.y += a.vy;
      if (a.x < 0 || a.x > w) a.vx *= -1;
      if (a.y < 0 || a.y > h) a.vy *= -1;
      for (j = i + 1; j < nos.length; j++) {
        d = Math.hypot(a.x - nos[j].x, a.y - nos[j].y);
        if (d < 110) { ctx.strokeStyle = 'rgba(183,204,252,' + .3 * (1 - d / 110) + ')'; ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(nos[j].x, nos[j].y); ctx.stroke(); }
      }
      d = Math.hypot(a.x - p.x, a.y - p.y);
      if (d < 170) { ctx.strokeStyle = 'rgba(255,255,255,' + .6 * (1 - d / 170) + ')'; ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(p.x, p.y); ctx.stroke(); }
      ctx.fillStyle = 'rgba(217,230,255,' + (.5 + .5 * Math.sin(t / 700 + a.f)) + ')';
      ctx.beginPath(); ctx.arc(a.x, a.y, 1.5, 0, 6.283); ctx.fill();
    }
  })(0);

  // Título digitado.
  var h1 = cab.querySelector('h1');
  var texto = h1.textContent;
  h1.setAttribute('aria-label', texto); h1.textContent = ''; h1.classList.add('fxm-digita');
  var k = 0;
  setTimeout(function passo() {
    h1.textContent = texto.slice(0, ++k);
    if (k < texto.length) setTimeout(passo, 55 + Math.random() * 45); else h1.classList.add('fxm-pronto');
  }, 350);

})();
