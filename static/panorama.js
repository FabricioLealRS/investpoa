(function () {
  'use strict';
  var T = window.TERRITORIAL, D = window.DADOS, P = window.Painel;
  var anos = T.anos, n = anos.length, ULT = n - 1, COMPLETO = n - 2;   // o último ano vai só até a edição do cadastro
  var I21 = anos.indexOf(2021), I22 = anos.indexOf(2022);
  var SECOES = D.secoes;
  var PORTES = ['Não informado', 'MEI', 'Microempresa', 'Empresa de pequeno porte', 'Demais portes'];
  var rotuloAno = function (i) { return anos[i] + (i === ULT ? ' (até ' + mesEdicao() + ')' : ''); };
  function mesEdicao() {
    var m = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];
    var p = T.competencia.split('-');
    return m[+p[1] - 1] + '/' + p[0];
  }
  var rotulosAnos = anos.map(function (a, i) { return i === ULT ? a + '*' : String(a); });

  // ------------------------------------------------------------------ bairros e seleção
  var porCodigo = {};
  T.bairros.forEach(function (b) { porCodigo[b.c] = b; });
  var populacao = {};
  D.bairros.features.forEach(function (f) { populacao[f.properties.codigo] = f.properties.populacao; });
  var seletor = document.getElementById('bairros');
  function normalizar(texto) {
    return texto.normalize('NFD').replace(/\p{Diacritic}/gu, '').toLocaleLowerCase('pt-BR');
  }
  var opcoes = T.bairros.slice().sort(function (a, b) { return a.n.localeCompare(b.n, 'pt-BR'); }).map(function (b) {
    var rotulo = document.createElement('label');
    var caixa = document.createElement('input');
    caixa.type = 'checkbox';
    rotulo.append(caixa, b.n);
    seletor.appendChild(rotulo);
    return { bairro: b, caixa: caixa, rotulo: rotulo, nome: normalizar(b.n) };
  });
  var busca = document.getElementById('buscar-bairro');
  busca.addEventListener('input', function () {
    var termo = normalizar(busca.value.trim());
    var encontrados = 0;
    opcoes.forEach(function (opcao) {
      var visivel = opcao.nome.includes(termo);
      opcao.rotulo.hidden = !visivel;
      if (visivel) encontrados++;
    });
    document.getElementById('sem-bairros').hidden = encontrados > 0;
  });
  function selecionados() {
    var s = opcoes.filter(function (opcao) { return opcao.caixa.checked; }).map(function (opcao) { return opcao.bairro; });
    return s.length ? s : T.bairros;
  }

  function somarSerie(lista, chave) {
    var r = new Array(n).fill(0);
    lista.forEach(function (b) { for (var i = 0; i < n; i++) r[i] += b[chave][i]; });
    return r;
  }
  function somarVetor(lista, chave, tam) {
    var r = new Array(tam).fill(0);
    lista.forEach(function (b) { for (var i = 0; i < tam; i++) r[i] += b[chave][i]; });
    return r;
  }
  // Junta vários bairros num só conjunto de números.
  function juntar(lista) {
    var secoes = {}, ativas = P.soma(lista.map(function (b) { return b.est[ULT]; }));
    lista.forEach(function (b) { Object.keys(b.secoes).forEach(function (k) { secoes[k] = (secoes[k] || 0) + b.secoes[k]; }); });
    var somaIdade = 0, somaCap = 0, comCap = 0;
    lista.forEach(function (b) {
      if (b.idade_media !== null) somaIdade += b.idade_media * b.est[ULT];
      if (b.cap_aj !== null) { somaCap += b.cap_aj * b.est[ULT]; comCap += b.est[ULT]; }
    });
    return {
      n: lista.length, est: somarSerie(lista, 'est'), ab: somarSerie(lista, 'ab'), sai: somarSerie(lista, 'sai'), mei: somarSerie(lista, 'mei'),
      sn: somarSerie(lista, 'sn'), mei_ab: somarSerie(lista, 'mei_ab'), mei_sai: somarSerie(lista, 'mei_sai'),
      idade: somarVetor(lista, 'idade', 4), portes: somarVetor(lista, 'portes', 5), secoes: secoes,
      idade_media: ativas ? somaIdade / ativas : null,
      cap_aj: comCap ? somaCap / comCap : null,
      cap_med: lista.length === 1 ? lista[0].cap_med : null
    };
  }
  function metricas(o) {
    var est = o.est, taxaSai = [], cresc = [];
    for (var i = I22; i <= COMPLETO; i++) if (est[i - 1] > 0) taxaSai.push(100 * o.sai[i] / est[i - 1]);
    for (var j = I21; j <= COMPLETO; j++) if (est[j - 1] > 0) cresc.push(100 * (est[j] / est[j - 1] - 1));
    return {
      ativas: est[ULT], cresc4: est[I21] > 0 ? 100 * (Math.pow(est[COMPLETO] / est[I21], 1 / (COMPLETO - I21)) - 1) : null,
      ab: o.ab[COMPLETO], sai: o.sai[COMPLETO], saldo: o.ab[COMPLETO] - o.sai[COMPLETO],
      mei: est[ULT] ? 100 * o.mei[ULT] / est[ULT] : null, idade: o.idade_media
    };
  }
  var metBairro = {};
  T.bairros.forEach(function (b) { metBairro[b.c] = metricas(b); });

  // ------------------------------------------------------------------ cabeçalho: resumo e KPIs
  var sel, agg, met;
  function atualizarResumo() {
    sel = selecionados(); agg = juntar(sel); met = metricas(agg);
    var todos = sel.length === T.bairros.length;
    document.getElementById('resumo-filtro').innerHTML = todos
      ? '<strong>Porto Alegre</strong> · ' + sel.length + ' bairros'
      : '<strong>' + sel.length + ' bairro' + (sel.length > 1 ? 's' : '') + '</strong> · ' + P.esc(sel.slice(0, 6).map(function (b) { return b.n; }).join(', ')) +
        (sel.length > 6 ? ' e mais ' + (sel.length - 6) : '');
    var k = P.numero(P.num(met.ativas), 'empresas ativas (' + mesEdicao() + ')') +
      P.numero(P.pct(met.cresc4), 'crescimento médio por ano, ' + anos[I21] + ' a ' + anos[COMPLETO]) +
      P.numero(P.num(met.ab), 'aberturas em ' + anos[COMPLETO]) +
      P.numero(P.num(met.sai), 'saídas em ' + anos[COMPLETO]) +
      P.numero((met.saldo >= 0 ? '+' : '−') + P.num(Math.abs(met.saldo)), 'saldo de ' + anos[COMPLETO]) +
      P.numero(met.idade === null ? '–' : P.fmt1.format(met.idade) + ' anos', 'idade média das empresas') +
      P.numero(P.pct(met.mei), 'são MEI');
    document.getElementById('kpis').innerHTML = k;
  }

  // ------------------------------------------------------------------ abas
  function legendaBaixo() { return { position: 'bottom' }; }
  var desenho = {
    visao: function () {
      P.grafico('g-portes', { type: 'doughnut', data: { labels: PORTES, datasets: [{ data: agg.portes, backgroundColor: P.CORES }] }, options: { plugins: { legend: legendaBaixo() } } });
      P.grafico('g-idades', { type: 'bar', data: { labels: ['Menos de 2 anos', '2 a 5 anos', '5 a 10 anos', '10 anos ou mais'], datasets: [{ label: 'Empresas', data: agg.idade, backgroundColor: '#4675c1' }] },
        options: { plugins: { legend: { display: false } }, scales: { y: P.eixoNumero() } } });
      var sec = Object.keys(agg.secoes).map(function (k) { return [k, agg.secoes[k]]; }).sort(function (a, b) { return b[1] - a[1]; }).slice(0, 10);
      P.grafico('g-setores', { type: 'bar', data: { labels: sec.map(function (s) { return SECOES[s[0]] || 'Não informado'; }), datasets: [{ label: '% das empresas', data: sec.map(function (s) { return +(100 * s[1] / agg.est[ULT]).toFixed(1); }), backgroundColor: '#2458ba' }] },
        options: { indexAxis: 'y', plugins: { legend: { display: false } }, scales: { x: { title: { display: true, text: '% das empresas' } } } } });
    },
    evolucao: function () {
      document.getElementById('aviso-anos').innerHTML = '<strong>Atenção:</strong> as saídas de ' + anos[0] + ' e ' + anos[1] + ' estão subestimadas, porque a Receita guarda só parte das empresas que fecharam há muito tempo. O ano marcado com * vai até ' + mesEdicao() + '.';
      P.grafico('g-estoque', { type: 'line', data: { labels: rotulosAnos, datasets: [{ label: 'Empresas ativas', data: agg.est, borderColor: '#2458ba', backgroundColor: '#e6effe', fill: true, tension: .25 }] },
        options: { plugins: { legend: { display: false } }, scales: { y: P.eixoNumero() } } });
      var saldo = agg.ab.map(function (a, i) { return a - agg.sai[i]; });
      P.grafico('g-fluxo', { data: { labels: rotulosAnos, datasets: [
        { type: 'bar', label: 'Aberturas', data: agg.ab, backgroundColor: '#237d69' },
        { type: 'bar', label: 'Saídas', data: agg.sai, backgroundColor: '#b83b56' },
        { type: 'line', label: 'Saldo', data: saldo, borderColor: '#14213a', backgroundColor: '#14213a', tension: .25 }] },
        options: { plugins: { legend: legendaBaixo() }, scales: { y: P.eixoNumero() } } });
      var nat = [], mor = [];
      for (var i = 0; i < n; i++) { nat.push(i && agg.est[i - 1] ? +(100 * agg.ab[i] / agg.est[i - 1]).toFixed(1) : null); mor.push(i >= I22 && agg.est[i - 1] ? +(100 * agg.sai[i] / agg.est[i - 1]).toFixed(1) : null); }
      P.grafico('g-taxas', { type: 'line', data: { labels: rotulosAnos, datasets: [{ label: 'Natalidade (%)', data: nat, borderColor: '#237d69', tension: .25 }, { label: 'Mortalidade (%)', data: mor, borderColor: '#b83b56', tension: .25 }] },
        options: { plugins: { legend: legendaBaixo() }, scales: { y: { beginAtZero: true, title: { display: true, text: '% das empresas do ano anterior' } } } } });
      var vr = agg.est.map(function (e, i) { return i && agg.est[i - 1] ? +(100 * (e / agg.est[i - 1] - 1)).toFixed(1) : null; });
      P.grafico('g-variacao', { type: 'bar', data: { labels: rotulosAnos, datasets: [{ label: 'Variação (%)', data: vr, backgroundColor: vr.map(function (v) { return v >= 0 ? '#4675c1' : '#b83b56'; }) }] },
        options: { plugins: { legend: { display: false } }, scales: { y: { title: { display: true, text: '%' } } } } });
      var linhas = anos.map(function (a, i) { return i; });
      P.tabela('t-evolucao', [
        { t: 'Ano', esq: true, v: function (i) { return rotulosAnos[i]; } },
        { t: 'Ativas', v: function (i) { return agg.est[i]; }, f: P.num },
        { t: 'Aberturas', v: function (i) { return agg.ab[i]; }, f: P.num },
        { t: 'Saídas', v: function (i) { return agg.sai[i]; }, f: P.num },
        { t: 'Saldo', v: function (i) { return agg.ab[i] - agg.sai[i]; }, f: P.num },
        { t: 'Natalidade', v: function (i) { return i && agg.est[i - 1] ? 100 * agg.ab[i] / agg.est[i - 1] : null; }, f: P.pct },
        { t: 'Variação', v: function (i) { return i && agg.est[i - 1] ? 100 * (agg.est[i] / agg.est[i - 1] - 1) : null; }, f: P.pct }
      ], linhas, { i: 0, d: -1 });
    },
    mei: function () {
      var outros = agg.est.map(function (e, i) { return Math.max(0, e - agg.mei[i] - agg.sn[i]); });
      P.grafico('g-regime', { type: 'bar', data: { labels: rotulosAnos, datasets: [
        { label: 'MEI', data: agg.mei, backgroundColor: '#9a561c' },
        { label: 'Simples (não MEI)', data: agg.sn, backgroundColor: '#4675c1' },
        { label: 'Fora do Simples', data: outros, backgroundColor: '#b9c7da' }] },
        options: { plugins: { legend: legendaBaixo() }, scales: { x: { stacked: true }, y: Object.assign(P.eixoNumero(), { stacked: true }) } } });
      var pm = agg.est.map(function (e, i) { return e ? +(100 * agg.mei[i] / e).toFixed(1) : null; });
      var ps = agg.est.map(function (e, i) { return e ? +(100 * (agg.mei[i] + agg.sn[i]) / e).toFixed(1) : null; });
      P.grafico('g-pesomei', { type: 'line', data: { labels: rotulosAnos, datasets: [{ label: 'MEI (%)', data: pm, borderColor: '#9a561c', tension: .25 }, { label: 'MEI + Simples (%)', data: ps, borderColor: '#2458ba', tension: .25 }] },
        options: { plugins: { legend: legendaBaixo() }, scales: { y: { beginAtZero: true, title: { display: true, text: '% das empresas ativas' } } } } });
      P.grafico('g-meifluxo', { type: 'bar', data: { labels: rotulosAnos, datasets: [{ label: 'Nascem MEI no ano', data: agg.mei_ab, backgroundColor: '#237d69' }, { label: 'Saem do MEI no ano', data: agg.mei_sai, backgroundColor: '#b83b56' }] },
        options: { plugins: { legend: legendaBaixo() }, scales: { y: P.eixoNumero() } } });
      var pn = agg.ab.map(function (a, i) { return a ? +(100 * agg.mei_ab[i] / a).toFixed(1) : null; });
      P.grafico('g-meinasce', { type: 'line', data: { labels: rotulosAnos, datasets: [{ label: '% das aberturas que já nascem MEI', data: pn, borderColor: '#9a561c', backgroundColor: '#fae8d8', fill: true, tension: .25 }] },
        options: { plugins: { legend: { display: false } }, scales: { y: { beginAtZero: true, title: { display: true, text: '% das aberturas' } } } } });
      P.tabela('t-mei', [
        { t: 'Ano', esq: true, v: function (i) { return rotulosAnos[i]; } },
        { t: 'MEI ativos', v: function (i) { return agg.mei[i]; }, f: P.num },
        { t: 'Simples (não MEI)', v: function (i) { return agg.sn[i]; }, f: P.num },
        { t: '% MEI', v: function (i) { return agg.est[i] ? 100 * agg.mei[i] / agg.est[i] : null; }, f: P.pct },
        { t: 'Nascem MEI', v: function (i) { return agg.mei_ab[i]; }, f: P.num },
        { t: 'Saem do MEI', v: function (i) { return agg.mei_sai[i]; }, f: P.num }
      ], anos.map(function (a, i) { return i; }), { i: 0, d: -1 });
    },
    detalhe: function () {
      P.tabela('t-bairros', [
        { t: 'Bairro', esq: true, v: function (b) { return b.n; } },
        { t: 'Ativas', v: function (b) { return b.est[ULT]; }, f: P.num },
        { t: 'Cresc. ao ano', v: function (b) { return metBairro[b.c].cresc4; }, f: P.pct },
        { t: 'Aberturas ' + anos[COMPLETO], v: function (b) { return b.ab[COMPLETO]; }, f: P.num },
        { t: 'Saídas ' + anos[COMPLETO], v: function (b) { return b.sai[COMPLETO]; }, f: P.num },
        { t: 'Idade média', v: function (b) { return b.idade_media; }, f: function (v) { return v === null ? '–' : P.fmt1.format(v); } },
        { t: '% MEI', v: function (b) { return metBairro[b.c].mei; }, f: P.pct },
        { t: 'Capital mediano', v: function (b) { return b.cap_med; }, f: function (v) { return v === null ? '–' : P.reais.format(v); } },
        { t: 'Capital (média c/ teto)', v: function (b) { return b.cap_aj; }, f: function (v) { return v === null ? '–' : P.reais.format(v); } },
      ], sel, { i: 1, d: -1 });
      var maiores = sel.slice().sort(function (a, b) { return b.est[ULT] - a.est[ULT]; });
      var m15 = maiores.slice(0, 15);
      P.grafico('g-capital', { type: 'bar', data: { labels: m15.map(function (b) { return b.n; }), datasets: [
        { label: 'Mediana', data: m15.map(function (b) { return b.cap_med; }), backgroundColor: '#2458ba' },
        { label: 'Média com teto (R$ ' + P.fmt.format(T.cap_teto) + ')', data: m15.map(function (b) { return b.cap_aj; }), backgroundColor: '#9a561c' }] },
        options: { indexAxis: 'y', plugins: { legend: legendaBaixo() }, scales: { x: P.eixoNumero('R$') } } });
      var m10 = maiores.slice(0, 10), cods = {};
      m10.forEach(function (b) { Object.keys(b.secoes).sort(function (x, y) { return b.secoes[y] - b.secoes[x]; }).slice(0, 5).forEach(function (k) { cods[k] = 1; }); });
      var ks = Object.keys(cods);
      P.grafico('g-densidade', { type: 'bar', data: { labels: m10.map(function (b) { return b.n; }), datasets: ks.map(function (k, i) {
        return { label: SECOES[k] || k, data: m10.map(function (b) { return +(100 * (b.secoes[k] || 0) / b.est[ULT]).toFixed(1); }), backgroundColor: P.CORES[i % P.CORES.length] };
      }) }, options: { indexAxis: 'y', plugins: { legend: { position: 'bottom', labels: { boxWidth: 10, font: { size: 10 } } } }, scales: { x: { stacked: true, title: { display: true, text: '% das empresas do bairro' } }, y: { stacked: true } } } });
    },
    mapas: function () {
      var inds = {
        ativas: { r: 'Empresas ativas', v: function (c) { return metBairro[c].ativas; }, f: P.num },
        idade: { r: 'Idade média das empresas (anos)', v: function (c) { return metBairro[c].idade; }, f: P.fmt1.format.bind(P.fmt1) },
        mei: { r: '% de MEI', v: function (c) { return metBairro[c].mei; }, f: P.pct }
      };
      var s = document.getElementById('mapa-ind');
      if (!s.options.length) Object.keys(inds).forEach(function (k) { var o = document.createElement('option'); o.value = k; o.textContent = inds[k].r; s.appendChild(o); });
      var d = inds[s.value];
      P.mapa('mapa-pan', D.bairros, function (p) { return porCodigo[p.codigo] && porCodigo[p.codigo].est[ULT] >= 30 ? d.v(p.codigo) : null; }, d.f, d.r, D.mascara);
    }
  };
  document.getElementById('mapa-ind').addEventListener('change', function () { desenho.mapas(); });

  atualizarResumo();
  var abas = P.abas(desenho, 'visao');
  function tudo() { atualizarResumo(); abas.redesenhar(); }
  seletor.addEventListener('change', tudo);
  function marcarTodos(marcado) {
    opcoes.forEach(function (opcao) { opcao.caixa.checked = marcado; });
    tudo();
  }
  document.getElementById('todos').addEventListener('click', function () { marcarTodos(true); });
  document.getElementById('limpar').addEventListener('click', function () { marcarTodos(false); });
  document.getElementById('comp').textContent = mesEdicao();
  document.getElementById('gerado').textContent = T.gerado_em;
  P.sobre();
})();

document.addEventListener('click', function (e) {
  var d = document.querySelector('.seletor-bairros');
  if (d && d.open && !d.contains(e.target)) d.open = false;
});
document.addEventListener('keydown', function (e) {
  var d = document.querySelector('.seletor-bairros');
  if (e.key === 'Escape' && d && d.open) d.open = false;
});
