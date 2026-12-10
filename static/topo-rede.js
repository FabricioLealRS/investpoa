// Rede de pontos animada atrás do cabeçalho (a mesma do telão).
(function () {
  var c = document.querySelector('.topo-rede'); if (!c) return;
  var x = c.getContext('2d'), dpr = Math.min(window.devicePixelRatio || 1, 2), w = 0, h = 0, nos = [];
  var parado = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  function medir() {
    var r = c.getBoundingClientRect(); if (r.width < 10) return;
    w = r.width; h = r.height; c.width = w * dpr; c.height = h * dpr;
    nos = [];
    for (var i = 0, n = Math.min(70, Math.round(w * h / 4200)); i < n; i++)
      nos.push({ x: Math.random() * w, y: Math.random() * h, vx: (Math.random() - .5) * .5, vy: (Math.random() - .5) * .35, r: 1 + Math.random() * 1.6 });
    desenhar(true);
  }
  function desenhar(estatico) {
    if (!w) return;
    x.setTransform(dpr, 0, 0, dpr, 0, 0); x.clearRect(0, 0, w, h);
    for (var i = 0; i < nos.length; i++) {
      var a = nos[i];
      if (!estatico) { a.x += a.vx; a.y += a.vy; if (a.x < 0 || a.x > w) a.vx *= -1; if (a.y < 0 || a.y > h) a.vy *= -1; }
      for (var j = i + 1; j < nos.length; j++) {
        var b = nos[j], d = Math.hypot(a.x - b.x, a.y - b.y);
        if (d < 130) { x.strokeStyle = 'rgba(183,204,252,' + (.4 * (1 - d / 130)).toFixed(3) + ')'; x.lineWidth = .8; x.beginPath(); x.moveTo(a.x, a.y); x.lineTo(b.x, b.y); x.stroke(); }
      }
      x.fillStyle = 'rgba(217,230,255,.8)'; x.beginPath(); x.arc(a.x, a.y, a.r, 0, 6.2832); x.fill();
    }
  }
  function laco() { requestAnimationFrame(laco); if (!document.hidden) desenhar(false); }
  window.addEventListener('resize', medir);
  medir();
  if (!parado) laco();
})();
