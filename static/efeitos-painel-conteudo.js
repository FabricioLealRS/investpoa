(function () {
  'use strict';
  if (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  var fmt = {};
  function contar(el) {
    var original = el.textContent;
    var m = original.match(/\d[\d.]*(?:,\d+)?/);
    if (!m) return;
    var casas = (m[0].split(',')[1] || '').length;
    var alvo = parseFloat(m[0].replace(/\./g, '').replace(',', '.'));
    if (!isFinite(alvo) || alvo === 0) return;
    var f = fmt[casas] = fmt[casas] || new Intl.NumberFormat('pt-BR', { minimumFractionDigits: casas, maximumFractionDigits: casas });
    var ini = performance.now();
    (function tic(t) {
      var q = Math.min(1, (t - ini) / 1300);
      el.textContent = original.replace(m[0], f.format(alvo * (1 - Math.pow(1 - q, 4))));
      if (q < 1) requestAnimationFrame(tic); else el.textContent = original;
    })(ini);
  }

  // Barra de progresso de leitura.
  var barra = document.createElement('div');
  barra.className = 'fx-progresso';
  document.body.appendChild(barra);
  function rolar() {
    var total = document.documentElement.scrollHeight - innerHeight;
    barra.style.transform = 'scaleX(' + (total > 0 ? scrollY / total : 0) + ')';
  }
  addEventListener('scroll', rolar, { passive: true });
  rolar();

  // Indicadores: entram em cascata e contam até o valor (também quando o filtro os refaz).
  function indicadores(caixa) {
    caixa.querySelectorAll('.numero').forEach(function (n, i) { n.style.setProperty('--atraso', i * .07 + 's'); n.classList.add('fxm-pop'); });
    caixa.querySelectorAll('.numero .v').forEach(contar);
  }
  document.querySelectorAll('.kpis').forEach(function (caixa) {
    new MutationObserver(function () { indicadores(caixa); }).observe(caixa, { childList: true });
    if (caixa.children.length) indicadores(caixa);
  });

  // Cartões, filtro e tabelas aparecem ao rolar e quando a aba é aberta.
  var io = new IntersectionObserver(function (es) {
    es.forEach(function (e) {
      if (!e.isIntersecting) return;
      e.target.classList.add('fx-visivel');
      io.unobserve(e.target);
    });
  }, { threshold: .08 });
  document.querySelectorAll('.cartao, .filtro, .barra-mapa, .mapa-painel, .aviso').forEach(function (el) {
    var irmaos = el.parentNode.querySelectorAll(':scope > .cartao');
    el.style.setProperty('--atraso', Math.max(0, [].indexOf.call(irmaos, el)) % 4 * .1 + 's');
    el.classList.add('fx-revela', 'fxm-cartao');
    io.observe(el);
  });

  // Troca de aba: a seção nova entra com animação e a aba ativa ganha brilho.
  new MutationObserver(function (ms) {
    ms.forEach(function (m) {
      var el = m.target;
      if (el.tagName === 'SECTION' && !el.hidden) { el.classList.remove('fxm-troca'); void el.offsetWidth; el.classList.add('fxm-troca'); }
    });
  }).observe(document.querySelector('main'), { attributes: true, attributeFilter: ['hidden'], subtree: true });

  // Cartões: brilho que segue o ponteiro.
  document.addEventListener('pointermove', function (e) {
    var c = e.target.closest && e.target.closest('.cartao');
    if (!c || e.pointerType === 'touch') return;
    var l = c.getBoundingClientRect();
    c.style.setProperty('--mx', (e.clientX - l.left) + 'px');
    c.style.setProperty('--my', (e.clientY - l.top) + 'px');
  }, { passive: true });
})();
