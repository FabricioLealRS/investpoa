(function () {
  'use strict';
  var mapa = window.mapaInvestPOA, tag = document.querySelector('script[data-url]');
  if (!mapa || !tag) return;
  var camadas = {}, dados = null, fmt = new Intl.NumberFormat('pt-BR');
  mapa.createPane('pontos').style.zIndex = 640; // abaixo dos balões (650): a bolinha nunca cobre o nome

  function esc(t) { return String(t).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }

  function camada(cat) {
    if (camadas[cat.id]) return camadas[cat.id];
    var g = L.layerGroup();
    (dados.pontos[cat.id] || []).forEach(function (p) {
      L.circleMarker([p[0], p[1]], { pane: 'pontos', radius: 6, weight: 2, color: '#fff', fillColor: cat.cor, fillOpacity: 0.95 })
        .bindTooltip('<span class="ponto-nome">' + esc(p[2] || 'Sem informação do nome') + '</span><small>' + esc(cat.nome) + '</small>', { className: 'ponto-dica', direction: 'top', offset: [0, -8], opacity: 1 }).addTo(g);
    });
    return (camadas[cat.id] = g);
  }

  function norm(t) { return String(t || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase(); }
  var destaque = null;
  function mostrar(cat, p) {
    if (destaque) mapa.removeLayer(destaque);
    destaque = L.circleMarker([p[0], p[1]], { pane: 'pontos', radius: 10, weight: 3, color: '#fff', fillColor: cat.cor, fillOpacity: 1 })
      .bindTooltip('<span class="ponto-nome">' + esc(p[2]) + '</span><small>' + esc(cat.nome) + '</small>',
        { className: 'ponto-dica', direction: 'top', offset: [0, -10], opacity: 1, permanent: true }).addTo(mapa);
    mapa.setView([p[0], p[1]], Math.max(mapa.getZoom(), 17));
  }

  fetch(tag.dataset.url).then(function (r) { return r.json(); }).then(function (d) {
    dados = d;
    var cats = d.categorias.filter(function (c) { return c.total > 0; });
    if (!cats.length) return;
    var ctl = L.control({ position: 'topright' });
    ctl.onAdd = function () {
      var div = L.DomUtil.create('div', 'pontos-ctl');
      div.innerHTML = '<button type="button" class="pontos-abrir" aria-expanded="false" aria-controls="pontos-lista">Pontos da cidade <span class="pontos-n" hidden></span></button>' +
        '<div id="pontos-lista" class="pontos-lista" hidden>' +
        '<div class="pontos-busca"><input type="search" class="pontos-busca-campo" placeholder="Buscar pelo nome…" autocomplete="off" aria-label="Buscar ponto pelo nome">' +
        '<ul class="pontos-achados" hidden></ul></div>' + cats.map(function (c) {
          return '<label class="ponto-opcao"><input type="checkbox" value="' + c.id + '"><span class="ponto-cor" style="background:' + c.cor + '"></span>' +
            '<span>' + esc(c.nome) + '</span><small>' + fmt.format(c.total) + '</small></label>';
        }).join('') + '<button type="button" class="pontos-limpar">Limpar</button><p class="pontos-fonte">Fonte: OpenStreetMap</p></div>';
      L.DomEvent.disableClickPropagation(div);
      L.DomEvent.disableScrollPropagation(div);
      var abrir = div.querySelector('.pontos-abrir'), lista = div.querySelector('.pontos-lista'), n = div.querySelector('.pontos-n');
      var campo = div.querySelector('.pontos-busca-campo'), achados = div.querySelector('.pontos-achados'), indice = null;
      function buscar() {
        var q = norm(campo.value).trim();
        achados.innerHTML = '';
        if (q.length < 2) { achados.hidden = true; return; }
        if (!indice) {
          indice = [];
          cats.forEach(function (c) { (dados.pontos[c.id] || []).forEach(function (p) { if (p[2]) indice.push({ c: c, p: p, n: norm(p[2]) }); }); });
        }
        var ini = [], meio = [];
        for (var i = 0; i < indice.length && ini.length < 8; i++) {
          var k = indice[i].n.indexOf(q);
          if (k === 0 || (k > 0 && indice[i].n.charAt(k - 1) === ' ')) ini.push(indice[i]); else if (k > 0 && meio.length < 8) meio.push(indice[i]);
        }
        var lista8 = ini.concat(meio).slice(0, 8);
        achados.hidden = false;
        if (!lista8.length) { achados.innerHTML = '<li class="achado-vazio">Nenhum ponto com esse nome</li>'; return; }
        lista8.forEach(function (a) {
          var li = document.createElement('li'), b = document.createElement('button');
          b.type = 'button';
          b.innerHTML = '<span class="ponto-cor" style="background:' + a.c.cor + '"></span><span>' + esc(a.p[2]) + '<small>' + esc(a.c.nome) + '</small></span>';
          b.addEventListener('click', function () { mostrar(a.c, a.p); });
          li.appendChild(b); achados.appendChild(li);
        });
      }
      campo.addEventListener('input', buscar);
      campo.addEventListener('keydown', function (e) {
        if (e.key === 'Enter') { var b = achados.querySelector('button'); if (b) b.click(); }
        if (e.key === 'Escape') { campo.value = ''; buscar(); if (destaque) { mapa.removeLayer(destaque); destaque = null; } }
      });
      function contar() {
        var q = lista.querySelectorAll('input:checked').length;
        n.hidden = !q; n.textContent = q;
      }
      abrir.addEventListener('click', function () {
        lista.hidden = !lista.hidden;
        abrir.setAttribute('aria-expanded', String(!lista.hidden));
      });
      lista.addEventListener('change', function (e) {
        var cat = cats.filter(function (c) { return c.id === e.target.value; })[0];
        if (!cat) return;
        if (e.target.checked) camada(cat).addTo(mapa); else if (camadas[cat.id]) mapa.removeLayer(camadas[cat.id]);
        contar();
      });
      div.querySelector('.pontos-limpar').addEventListener('click', function () {
        campo.value = ''; buscar(); if (destaque) { mapa.removeLayer(destaque); destaque = null; }
        lista.querySelectorAll('input:checked').forEach(function (i) { i.checked = false; i.dispatchEvent(new Event('change', { bubbles: true })); });
      });
      return div;
    };
    ctl.addTo(mapa);
  }).catch(function () { /* sem a lista, o mapa segue normal */ });
})();
