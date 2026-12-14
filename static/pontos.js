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

  fetch(tag.dataset.url).then(function (r) { return r.json(); }).then(function (d) {
    dados = d;
    var cats = d.categorias.filter(function (c) { return c.total > 0; });
    if (!cats.length) return;
    var ctl = L.control({ position: 'topright' });
    ctl.onAdd = function () {
      var div = L.DomUtil.create('div', 'pontos-ctl');
      div.innerHTML = '<button type="button" class="pontos-abrir" aria-expanded="false" aria-controls="pontos-lista">Pontos da cidade <span class="pontos-n" hidden></span></button>' +
        '<div id="pontos-lista" class="pontos-lista" hidden>' + cats.map(function (c) {
          return '<label class="ponto-opcao"><input type="checkbox" value="' + c.id + '"><span class="ponto-cor" style="background:' + c.cor + '"></span>' +
            '<span>' + esc(c.nome) + '</span><small>' + fmt.format(c.total) + '</small></label>';
        }).join('') + '<button type="button" class="pontos-limpar">Limpar</button><p class="pontos-fonte">Fonte: OpenStreetMap</p></div>';
      L.DomEvent.disableClickPropagation(div);
      L.DomEvent.disableScrollPropagation(div);
      var abrir = div.querySelector('.pontos-abrir'), lista = div.querySelector('.pontos-lista'), n = div.querySelector('.pontos-n');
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
        lista.querySelectorAll('input:checked').forEach(function (i) { i.checked = false; i.dispatchEvent(new Event('change', { bubbles: true })); });
      });
      return div;
    };
    ctl.addTo(mapa);
  }).catch(function () { /* sem a lista, o mapa segue normal */ });
})();
