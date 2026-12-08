(function () {
  'use strict';
  if (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  var mapaEl = document.getElementById('mapa');
  var resultado = document.getElementById('resultado');
  var chips = document.getElementById('chips');

  // Mapa: moldura HUD, varredura, mira que segue o ponteiro e selo de status.
  var T = window.TERRITORIAL;
  var hud = document.createElement('div');
  hud.className = 'fxm-hud';
  hud.setAttribute('aria-hidden', 'true');
  hud.innerHTML = '<i class="fxm-c a"></i><i class="fxm-c b"></i><i class="fxm-c c"></i><i class="fxm-c d"></i>' +
    '<span class="fxm-mira-x"></span><span class="fxm-mira-y"></span>' +
    '<span class="fxm-selo"><b></b>' + (T ? T.bairros.length + ' bairros · ao vivo' : 'ao vivo') + '</span>';
  mapaEl.appendChild(hud);
  var mx = hud.querySelector('.fxm-mira-x'), my = hud.querySelector('.fxm-mira-y');
  mapaEl.addEventListener('pointermove', function (e) {
    if (e.pointerType === 'touch') return;
    var l = mapaEl.getBoundingClientRect();
    mx.style.transform = 'translateX(' + (e.clientX - l.left) + 'px)';
    my.style.transform = 'translateY(' + (e.clientY - l.top) + 'px)';
    hud.classList.add('fxm-mira-ativa');
  });
  mapaEl.addEventListener('pointerleave', function () { hud.classList.remove('fxm-mira-ativa'); });

  // Painel lateral: blocos entram em cascata; resultados contam até o valor.
  document.querySelectorAll('.painel .bloco').forEach(function (b, i) { b.style.setProperty('--atraso', .25 + i * .12 + 's'); b.classList.add('fxm-entra'); });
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
      var q = Math.min(1, (t - ini) / 900);
      el.textContent = original.replace(m[0], f.format(alvo * (1 - Math.pow(1 - q, 3))));
      if (q < 1) requestAnimationFrame(tic); else el.textContent = original;
    })(ini);
  }
  function aoTrocar() {
    resultado.classList.remove('fxm-flash'); void resultado.offsetWidth; resultado.classList.add('fxm-flash');
    resultado.querySelectorAll('.numero').forEach(function (n, i) { n.style.setProperty('--atraso', i * .05 + 's'); n.classList.add('fxm-pop'); });
    resultado.querySelectorAll('.numero .v').forEach(contar);
  }
  new MutationObserver(aoTrocar).observe(resultado, { childList: true });
  new MutationObserver(function () { chips.querySelectorAll('.chip, .chips > *').forEach(function (c) { c.classList.add('fxm-pop'); }); }).observe(chips, { childList: true });
})();
