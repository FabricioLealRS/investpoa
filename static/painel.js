// Peças comuns das páginas de painel (Panorama das empresas e Emprego e renda).
(function () {
  'use strict';
  var P = window.Painel = {};
  P.fmt = new Intl.NumberFormat('pt-BR');
  P.fmt1 = new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 1 });
  P.fmt2 = new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 2 });
  P.reais = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL', maximumFractionDigits: 0 });
  P.CORES = ['#2458ba', '#9a561c', '#344b87', '#237d69', '#b83b56', '#4675c1', '#936d1b', '#5e708b'];
  P.ESCALA = ['#e6effe', '#c6d8f5', '#8daee6', '#4e78c0', '#204f9d'];
  P.esc = function (s) {
    return String(s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; });
  };
  P.pct = function (v) { return v === null || v === undefined || isNaN(v) ? '–' : P.fmt1.format(v) + '%'; };
  P.num = function (v) { return v === null || v === undefined || isNaN(v) ? '–' : P.fmt.format(Math.round(v)); };
  P.soma = function (a) { return a.reduce(function (s, x) { return s + (x || 0); }, 0); };
  P.media = function (a) { return a.length ? P.soma(a) / a.length : null; };
  P.desvio = function (a) {
    if (a.length < 2) return null;
    var m = P.media(a);
    return Math.sqrt(a.reduce(function (s, x) { return s + (x - m) * (x - m); }, 0) / (a.length - 1));
  };
  P.pearson = function (x, y) {
    var n = x.length; if (n < 3) return null;
    var mx = P.media(x), my = P.media(y), sxy = 0, sxx = 0, syy = 0;
    for (var i = 0; i < n; i++) { sxy += (x[i] - mx) * (y[i] - my); sxx += (x[i] - mx) * (x[i] - mx); syy += (y[i] - my) * (y[i] - my); }
    return sxx && syy ? sxy / Math.sqrt(sxx * syy) : null;
  };

  // info: chave do botão "i" (static/info.js) com fonte, data e metodologia do número.
  P.info = function (chave) { return chave && window.Info ? ' ' + window.Info.b(chave) : ''; };
  P.numero = function (valor, rotulo, classe, info) {
    return '<div class="numero ' + (classe || '') + '"><div class="v">' + valor + '</div><div class="r">' + rotulo + P.info(info) + '</div></div>';
  };
  // Sinais: respostas diretas, em linguagem comum, para quem decide (empreendedor ou investidor).
  // item: { pergunta, resposta, texto, tom: 'bom' | 'atencao' | 'neutro', info }
  P.sinais = function (id, titulo, itens) {
    var el = document.getElementById(id);
    if (!el) return;
    var seta = { bom: '▲', atencao: '▼', neutro: '●' };
    el.innerHTML = '<h2 class="sinais-titulo">' + P.esc(titulo) + '</h2><div class="sinais-grade">' + itens.filter(Boolean).map(function (i) {
      var tom = i.tom || 'neutro';
      return '<article class="sinal tom-' + tom + '"><span class="sinal-ico" aria-hidden="true">' + seta[tom] + '</span><h3>' + P.esc(i.pergunta) + P.info(i.info) + '</h3>' +
        '<b class="sinal-resp">' + P.esc(i.resposta) + '</b><p>' + P.esc(i.texto) + '</p></article>';
    }).join('') + '</div>';
  };
  // Gráficos e mapas criados com a seção recolhida precisam se ajustar quando ela abre.
  document.addEventListener('toggle', function (e) {
    if (e.target.classList && e.target.classList.contains('aprofundar') && e.target.open) {
      setTimeout(function () { window.dispatchEvent(new Event('resize')); }, 60);
      setTimeout(function () { window.dispatchEvent(new Event('resize')); }, 400);
    }
  }, true);
  P.lista = function (pares, total) {
    return '<ul class="lista">' + pares.map(function (p) {
      return '<li><span>' + P.esc(p[0]) + '</span><span>' + P.fmt.format(p[1]) +
        (total ? ' (' + P.fmt1.format(100 * p[1] / total) + '%)' : '') + '</span></li>';
    }).join('') + '</ul>';
  };

  // CSV para planilha (separador ";" e vírgula decimal, como o Excel em português), com os valores sem formatação.
  P.csv = function (nome, cabecalho, linhas) {
    var celula = function (v) {
      if (v === null || v === undefined || (typeof v === 'number' && isNaN(v))) return '';
      if (typeof v === 'number') return String(Math.round(v * 100) / 100).replace('.', ',');
      v = String(v);
      return /[";\n]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v;
    };
    var texto = [cabecalho].concat(linhas).map(function (l) { return l.map(celula).join(';'); }).join('\r\n');
    var blob = new Blob(['\ufeff' + texto], { type: 'text/csv;charset=utf-8' });
    var a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = nome.replace(/[^\w.-]+/g, '-') + '.csv';
    document.body.appendChild(a);
    a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
  };

  // Tabela com cabeçalho que ordena. colunas: [{t, v(linha) -> número|texto, f(valor) -> texto, esq}]
  // Toda tabela ganha o botão "Baixar CSV" com as linhas na ordem em que estão (`arquivo` dá o nome; padrão: página + id).
  P.tabela = function (alvo, colunas, linhas, ordemInicial, arquivo) {
    var el = typeof alvo === 'string' ? document.getElementById(alvo) : alvo;
    var ord = ordemInicial || { i: 0, d: 1 };
    var ordenadas = [];
    var barra = null;
    arquivo = 'investpoa-' + (arquivo || ((location.pathname.replace(/[^\w]+/g, '-').replace(/^-|-$/g, '') || 'inicio') + '-' + el.id.replace(/^t-/, '')));
    if (arquivo) {
      barra = el.previousElementSibling && el.previousElementSibling.classList.contains('baixar-csv') ? el.previousElementSibling : null;
      if (!barra) {
        barra = document.createElement('div');
        barra.className = 'baixar-csv';
        barra.innerHTML = '<button type="button" class="leve">Baixar CSV</button>';
        el.parentNode.insertBefore(barra, el);
      }
      barra.querySelector('button').onclick = function () {
        P.csv(arquivo, colunas.map(function (c) { return c.t; }), ordenadas.map(function (r) { return colunas.map(function (c) { return c.v(r); }); }));
      };
    }
    function desenhar() {
      var l = linhas.slice().sort(function (a, b) {
        var x = colunas[ord.i].v(a), y = colunas[ord.i].v(b);
        if (x === null || x === undefined) return 1;
        if (y === null || y === undefined) return -1;
        return (typeof x === 'string' ? x.localeCompare(y, 'pt-BR') : x - y) * ord.d;
      });
      ordenadas = l;
      var h = '<table class="tab"><thead><tr>' + colunas.map(function (c, i) {
        return '<th class="' + (c.esq ? 'esq' : '') + '" data-i="' + i + '" tabindex="0" role="button" aria-label="Ordenar por ' + P.esc(c.t) + '">' + P.esc(c.t) +
          (ord.i === i ? (ord.d > 0 ? ' ▲' : ' ▼') : '') + '</th>';
      }).join('') + '</tr></thead><tbody>' + l.map(function (r) {
        return '<tr>' + colunas.map(function (c) {
          var v = c.v(r);
          return '<td class="' + (c.esq ? 'esq' : '') + '">' + (c.f ? c.f(v, r) : (v === null || v === undefined ? '–' : P.esc(v))) + '</td>';
        }).join('') + '</tr>';
      }).join('') + '</tbody></table>';
      el.innerHTML = h;
    }
    el.onclick = el.onkeydown = function (e) {
      if (e.type === 'keydown' && e.key !== 'Enter' && e.key !== ' ') return;
      var th = e.target.closest('th[data-i]');
      if (!th) return;
      var i = +th.getAttribute('data-i');
      ord = { i: i, d: ord.i === i ? -ord.d : (colunas[i].esq ? 1 : -1) };
      desenhar();
    };
    desenhar();
  };

  // Gráficos (Chart.js): um por canvas, refeito a cada desenho.
  if (window.Chart) {
    var tema = getComputedStyle(document.documentElement);
    Chart.defaults.font.family = tema.getPropertyValue('--fonte').trim();
    Chart.defaults.color = tema.getPropertyValue('--tinta-2').trim();
    Chart.defaults.borderColor = tema.getPropertyValue('--linha').trim();
    Chart.defaults.elements.bar.borderRadius = 4;
    Chart.defaults.elements.line.borderWidth = 2;
    Chart.defaults.elements.point.radius = 3;
    Chart.defaults.animation = false;
    Chart.defaults.plugins.legend.labels.boxWidth = 12;
  }
  var graficos = {};
  P.grafico = function (id, config) {
    if (graficos[id]) graficos[id].destroy();
    var cv = document.getElementById(id);
    if (!cv) return null;
    config.options = config.options || {};
    config.options.responsive = true;
    config.options.maintainAspectRatio = false;
    graficos[id] = new Chart(cv, config);
    return graficos[id];
  };
  P.eixoNumero = function (titulo) {
    return { beginAtZero: true, title: { display: !!titulo, text: titulo }, ticks: { callback: function (v) { return P.fmt.format(v); } } };
  };

  // Abas: cada aba chama seu desenhista ao ser aberta.
  P.abas = function (desenhistas, inicial) {
    var botoes = document.querySelectorAll('[role=tab]');
    var atual = null;
    function abrir(id) {
      atual = id;
      botoes.forEach(function (b) {
        var ativo = b.getAttribute('data-aba') === id;
        b.setAttribute('aria-selected', ativo);
        b.tabIndex = ativo ? 0 : -1;
        document.getElementById('aba-' + b.getAttribute('data-aba')).hidden = !ativo;
      });
      if (desenhistas[id]) desenhistas[id]();

    }
    botoes.forEach(function (b) {
      var id = b.getAttribute('data-aba');
      var painel = document.getElementById('aba-' + id);
      b.id = 'tab-' + id;
      b.setAttribute('aria-controls', painel.id);
      painel.setAttribute('role', 'tabpanel');
      painel.setAttribute('aria-labelledby', b.id);
      b.addEventListener('click', function () { abrir(b.getAttribute('data-aba')); });
      b.addEventListener('keydown', function (e) {
        var i = Array.prototype.indexOf.call(botoes, b), j = e.key === 'ArrowRight' ? i + 1 : e.key === 'ArrowLeft' ? i - 1 : -1;
        if (j >= 0 && j < botoes.length) { botoes[j].focus(); abrir(botoes[j].getAttribute('data-aba')); }
      });
    });
    var h = location.hash.slice(1);
    abrir(document.getElementById('aba-' + h) ? h : inicial);
    if (location.hash) history.replaceState(null, '', location.pathname + location.search);
    return { atual: function () { return atual; }, redesenhar: function () { if (desenhistas[atual]) desenhistas[atual](); } };
  };

  // Mapa de bairros colorido por um valor (classes por quantis), no mesmo visual do mapa principal.
  var mapas = {};
  P.mapa = function (id, bairros, valor, formato, rotulo, mascara) {
    var m = mapas[id];
    if (!m) {
      var mapa = L.map(id, { preferCanvas: true, zoomSnap: 0.25 });
      if (location.protocol === 'file:') {
        L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}', { maxZoom: 19, attribution: 'Mapa base © Esri e colaboradores' }).addTo(mapa);
      } else {
        L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19, attribution: '© colaboradores do <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>' }).addTo(mapa);
      }
      mapa.createPane('mascara').style.zIndex = 350;
      mapa.getPane('mascara').style.pointerEvents = 'none';
      L.geoJSON(mascara, { pane: 'mascara', interactive: false, style: { stroke: false, fillColor: '#ebeff7', fillOpacity: 0.94 } }).addTo(mapa);
      m = mapas[id] = { mapa: mapa, camada: null, legenda: null, limites: L.latLngBounds([-30.36, -51.45], [-29.84, -50.92]) };
      mapa.setMaxBounds(m.limites);
      m.legenda = L.control({ position: 'bottomright' });
      m.legenda.onAdd = function () { this._div = L.DomUtil.create('div', 'legenda'); return this._div; };
      m.legenda.addTo(mapa);
    }
    if (m.camada) m.camada.remove();
    var v = bairros.features.map(function (f) { return valor(f.properties); })
      .filter(function (x) { return x !== null && x !== undefined && !isNaN(x); }).sort(function (a, b) { return a - b; });
    var cortes = v.length ? [1, 2, 3, 4].map(function (k) { return v[Math.floor(k * (v.length - 1) / 5)]; }) : [];
    function cor(x) {
      if (x === null || x === undefined || isNaN(x)) return '#ffffff';
      var i = 0; while (i < cortes.length && x > cortes[i]) i++;
      return P.ESCALA[i];
    }
    m.camada = L.geoJSON(bairros, {
      style: function (f) { return { color: '#204f9d', weight: 1, opacity: 0.8, fillColor: cor(valor(f.properties)), fillOpacity: 0.75 }; },
      onEachFeature: function (f, l) {
        l.bindTooltip(function () {
          var x = valor(f.properties);
          return '<strong>' + P.esc(f.properties.nome) + '</strong><br>' + P.esc(rotulo) + ': ' + (x === null || x === undefined || isNaN(x) ? 'sem dado' : formato(x));
        }, { sticky: true, direction: 'top' });
      }
    }).addTo(m.mapa);
    var h = '<strong>' + P.esc(rotulo) + '</strong>';
    P.ESCALA.forEach(function (c, i) {
      var t = i === 0 ? 'até ' + formato(cortes[0]) : i < cortes.length ? 'até ' + formato(cortes[i]) : 'acima de ' + formato(cortes[cortes.length - 1]);
      h += '<div><i style="background:' + c + '"></i>' + t + '</div>';
    });
    h += '<div><i style="background:#fff"></i>sem dado</div>';
    m.legenda._div.innerHTML = h;
    m.mapa.invalidateSize();
    m.mapa.setMinZoom(Math.max(9, m.mapa.getBoundsZoom(m.limites, true)));
    m.mapa.fitBounds(m.camada.getBounds(), { padding: [8, 8] });
  };

  P.sobre = function () {
    var d = document.getElementById('sobre');
    var b = document.getElementById('abrir-sobre');
    if (b) b.addEventListener('click', function () { d.showModal(); });
  };
})();
