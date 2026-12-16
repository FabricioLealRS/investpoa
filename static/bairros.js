// Retrato dos bairros: quem mora, quem circula e como anda a economia de cada bairro, sempre comparado com a cidade.
// Só descreve o bairro como um todo (sem ruas, pontos ou recomendação de atividade).
(function () {
  'use strict';
  var D = window.DADOS, E = window.EMPREGO || {}, T = window.TERRITORIAL || {}, PT = window.POTENCIAL || {}, P = window.Painel;
  if (!D || !P) return;
  var dadosIss = document.getElementById('dados-iss');
  var iss = dadosIss ? JSON.parse(dadosIss.textContent) : null;
  P.sobre();
  var MIN_MORADORES = 500;  // abaixo disso as taxas por morador ficam instáveis
  var empB = E.bairros || {}, potB = PT.bairros || {}, faixas = PT.faixas_idade || [];
  var terr = {};
  (T.bairros || []).forEach(function (b) { terr[b.c] = b; });
  var anos = T.anos || [], nAnos = anos.length, iFim = nAnos - 2, iIni = Math.max(0, iFim - 5);
  var nomesMes = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];
  function rotuloMes(m) { if (!m) return '–'; var p = m.split('-'); return nomesMes[+p[1] - 1] + '/' + p[0]; }
  function reais(v) { return v === null || v === undefined ? '–' : P.reais.format(v); }
  function milhoes(v) { return v === null || v === undefined ? '–' : 'R$ ' + P.fmt1.format(v / 1e6) + ' mi'; }
  function dec(v) { return v === null || v === undefined || isNaN(v) ? '–' : P.fmt1.format(v); }
  function ok(x) { return x !== null && x !== undefined && !isNaN(x) && isFinite(x); }

  // ------------------------------------------------------------------ medidas de cada bairro
  var bairros = D.bairros.features.map(function (f) {
    var p = f.properties, e = empB[p.codigo], t = terr[p.codigo], x = potB[p.codigo] || {};
    var end = x.enderecos || null, pop = p.populacao, area = p.area_km2;
    var emp = e ? (e.privados !== undefined ? e.privados : (e.vinculos !== undefined ? e.vinculos : null)) : null;
    var r = {
      c: p.codigo, n: p.nome, p: p, pop: pop, area: area, renda: p.renda_media, massa: x.massa_renda || null, idade: x.idade || null,
      emp: emp, empSecoes: e ? e.secoes : null, end: end, ativas: p.ativas, ab12: p.aberturas_12m, t: t
    };
    r.iss = iss && Object.hasOwn(iss.valores, r.c) ? iss.valores[r.c] : null;
    var popOk = pop >= MIN_MORADORES;
    r.dens = pop && area ? pop / area : null;
    r.empPor100 = popOk && emp !== null ? 100 * emp / pop : null;
    r.comKm2 = end && area ? (end.comercio || 0) / area : null;
    r.equipKm2 = end && area ? ((end.ensino || 0) + (end.saude || 0)) / area : null;
    r.empresasMil = popOk && ok(p.ativas) ? 1000 * p.ativas / pop : null;
    r.abMil = popOk && ok(p.aberturas_12m) ? 1000 * p.aberturas_12m / pop : null;
    r.cresc = t && t.est && t.est[iIni] >= 30 ? 100 * (Math.pow(t.est[iFim] / t.est[iIni], 1 / (iFim - iIni)) - 1) : null;
    r.idosos = r.idade && P.soma(r.idade) ? 100 * r.idade[3] / P.soma(r.idade) : null;
    return r;
  });
  var porCodigo = {};
  bairros.forEach(function (b) { porCodigo[b.c] = b; });

  // Cidade: somas dos bairros (as taxas usam só os bairros que têm o dado nas duas pontas).
  function razao(num, den) {
    var a = 0, b = 0;
    bairros.forEach(function (x) { var n = num(x), d = den(x); if (ok(n) && ok(d)) { a += n; b += d; } });
    return b ? a / b : null;
  }
  var cidade = {
    pop: P.soma(bairros.map(function (b) { return b.pop; })),
    dens: razao(function (b) { return b.pop; }, function (b) { return b.area; }),
    renda: D.resumo.renda_media_cidade || null,
    massa: P.soma(bairros.map(function (b) { return b.massa; })) || null,
    empPor100: razao(function (b) { return b.emp === null ? null : 100 * b.emp; }, function (b) { return b.emp === null ? null : b.pop; }),
    comKm2: razao(function (b) { return b.end ? b.end.comercio || 0 : null; }, function (b) { return b.end ? b.area : null; }),
    equipKm2: razao(function (b) { return b.end ? (b.end.ensino || 0) + (b.end.saude || 0) : null; }, function (b) { return b.end ? b.area : null; }),
    empresasMil: razao(function (b) { return ok(b.ativas) ? 1000 * b.ativas : null; }, function (b) { return b.pop; }),
    abMil: razao(function (b) { return ok(b.ab12) ? 1000 * b.ab12 : null; }, function (b) { return b.pop; }),
    idade: faixas.map(function (_, i) { return P.soma(bairros.map(function (b) { return b.idade ? b.idade[i] : 0; })); })
  };
  var tEst = new Array(nAnos).fill(0);
  bairros.forEach(function (b) { if (b.t) b.t.est.forEach(function (v, i) { tEst[i] += v || 0; }); });
  cidade.cresc = tEst[iIni] ? 100 * (Math.pow(tEst[iFim] / tEst[iIni], 1 / (iFim - iIni)) - 1) : null;
  cidade.idosos = P.soma(cidade.idade) ? 100 * cidade.idade[3] / P.soma(cidade.idade) : null;

  // Posição do bairro entre os que têm o dado (1 = maior valor).
  function txtPos(b, campo) {
    var v = b[campo]; if (!ok(v)) return '';
    var com = bairros.filter(function (x) { return ok(x[campo]); });
    return (1 + com.filter(function (x) { return x[campo] > v; }).length) + 'º de ' + com.length + ' bairros';
  }
  function vezes(v, ref) {
    if (!ok(v) || !ok(ref) || !ref) return null;
    var k = v / ref;
    if (k >= 1.15) return P.fmt1.format(k) + ' vezes a média da cidade';
    if (k <= 0.87) return P.fmt.format(Math.round(100 * (1 - k))) + '% abaixo da média da cidade';
    return 'perto da média da cidade';
  }

  // Indicadores do perfil (índice cidade = 100) e do mapa.
  var INDICADORES = [
    { k: 'dens', i: 'densidade', t: 'Moradores por km²', f: P.num },
    { k: 'renda', i: 'renda', t: 'Renda média do responsável', f: reais },
    { k: 'empPor100', i: 'empregosMorador', t: 'Empregos formais por 100 moradores', f: dec },
    { k: 'comKm2', i: 'comercioKm2', t: 'Comércio e serviços por km²', f: dec },
    { k: 'equipKm2', i: 'equipKm2', t: 'Escolas e unidades de saúde por km²', f: dec },
    { k: 'empresasMil', i: 'empresasMil', t: 'Empresas ativas por mil moradores', f: dec },
    { k: 'abMil', i: 'aberturasMil', t: 'Empresas abertas em 12 meses por mil moradores', f: dec },
    { k: 'idosos', i: 'idosos', t: '% de moradores com 60 anos ou mais', f: P.pct }
  ];

  // ------------------------------------------------------------------ escolha do bairro
  var sel = document.getElementById('escolher-bairro');
  bairros.slice().sort(function (a, b) { return a.n.localeCompare(b.n, 'pt-BR'); }).forEach(function (b) {
    sel.insertAdjacentHTML('beforeend', '<option value="' + b.c + '">' + P.esc(b.n) + '</option>');
  });
  sel.addEventListener('change', function () { escolher(sel.value); });

  var atual = null;
  function escolher(codigo, rolar) {
    var b = porCodigo[codigo]; if (!b) return;
    if (window.medir && (!atual || atual.c !== codigo)) medir('bairro', codigo);
    atual = b;
    sel.value = codigo;
    history.replaceState(null, '', location.pathname + '#' + codigo);
    desenhar(b);
    destacar();
    if (rolar) document.getElementById('kpis').scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  function desenhar(b) {
    var anoRais = E.ano_rais || '';
    document.getElementById('bairro-resumo').innerHTML = '<strong>' + P.esc(b.n) + '</strong><br><span class="nota">' +
      dec(b.area) + ' km² · ' + P.num(b.pop) + ' moradores (Censo 2022)</span>';

    var mov = movimento(b);
    function dif(v, ref) { return ok(v) && ok(ref) && ref ? 100 * (v / ref - 1) : null; }
    var dRenda = dif(b.renda, cidade.renda), dMil = dif(b.empresasMil, cidade.empresasMil), dAb = dif(b.abMil, cidade.abMil);
    function mais(d) { return d === null ? '' : (d >= 0 ? P.fmt1.format(d) + '% acima' : P.fmt1.format(-d) + '% abaixo') + ' da cidade'; }
    if (P.sinais) P.sinais('sinais', 'Em resumo: ' + b.n, [
      mov ? { pergunta: 'Tem movimento de gente durante o dia?', resposta: mov.tipo, texto: mov.frase, tom: 'neutro', info: 'empregosMorador' } : null,
      !ok(b.renda) ? null : { pergunta: 'Quanto ganha quem mora aqui?', resposta: reais(b.renda) + ' por mês', texto: 'Renda média do responsável pelo domicílio' + (dRenda === null ? '.' : ', ' + mais(dRenda) + ' (' + reais(cidade.renda) + ').'), tom: 'neutro', info: 'renda' },
      !ok(b.empresasMil) ? null : { pergunta: 'Quantas empresas há por morador?', resposta: dec(b.empresasMil) + ' por mil moradores', texto: (dMil === null ? '' : mais(dMil) + '. ') + 'Bairro de comércio e escritórios tem muita empresa por morador sem que isso diga algo sobre quem mora lá, e parte dos CNPJs usa o endereço do contador ou de casa. Conta empresas ativas no cadastro, com MEI.', tom: 'neutro' },
      !ok(b.abMil) ? null : { pergunta: 'Quantos CNPJs abriram por aqui?', resposta: P.num(b.ab12) + ' aberturas em 12 meses', texto: dec(b.abMil) + ' por mil moradores' + (dAb === null ? '' : ', ' + mais(dAb)) + '. Aberturas de CNPJ, com MEI: o MEI costuma registrar o endereço de casa e parte dele é trabalho individual, não negócio no bairro.', tom: 'neutro' }
    ]);
    document.getElementById('kpis').innerHTML =
      P.numero(P.num(b.pop), 'moradores (' + (b.pop ? P.fmt1.format(100 * b.pop / cidade.pop) : '–') + '% da cidade)', '', 'pop') +
      P.numero(P.num(b.dens), 'moradores por km² (cidade: ' + P.num(cidade.dens) + ')', '', 'densidade') +
      P.numero(reais(b.renda), 'renda média do responsável pelo domicílio (cidade: ' + reais(cidade.renda) + ')', '', 'renda') +
      P.numero(milhoes(b.massa), 'renda mensal somada dos responsáveis pelos domicílios' + (b.massa && cidade.massa ? ' (' + P.fmt1.format(100 * b.massa / cidade.massa) + '% da cidade)' : ''), '', 'massaRenda') +
      P.numero(P.num(b.emp), 'empregos formais privados no bairro (RAIS ' + anoRais + ')', '', 'bairroEmpregos') +
      P.numero(dec(b.empPor100), 'empregos por 100 moradores (cidade: ' + dec(cidade.empPor100) + ')', '', 'empregosMorador') +
      P.numero(P.num(b.end ? b.end.comercio : null), 'endereços de comércio e serviços (Censo 2022)', '', 'enderecosComercio') +
      P.numero(P.num(b.ativas), 'empresas ativas', '', 'empresas') +
      P.numero(P.num(b.ab12), 'empresas abertas nos últimos 12 meses', '', 'aberturas') +
      P.numero(ok(b.cresc) ? (b.cresc >= 0 ? '+' : '−') + P.fmt1.format(Math.abs(b.cresc)) + '%' : '–',
        'crescimento das empresas por ano, ' + (anos[iIni] || '') + ' a ' + (anos[iFim] || '') + ' (cidade: ' + P.pct(cidade.cresc) + ')', '', 'cresc') +
      (iss ? P.numero(reais(b.iss), 'ISS de ' + rotuloMes(iss.inicio) + ' a ' + rotuloMes(iss.competencia) +
        (b.iss === null ? ' · sem informação' : (iss.total ? ' · ' + P.pct(100 * b.iss / iss.total) + ' do total da cidade' : ''))) : '');

    // Leitura automática: só descreve e compara com a cidade.
    var f = [];
    if (b.pop) {
      var v = vezes(b.dens, cidade.dens);
      f.push(P.num(b.pop) + ' moradores em ' + dec(b.area) + ' km², ' + P.num(b.dens) + ' por km²' + (v ? ' (' + v + '; ' + txtPos(b, 'dens') + ')' : '') + '.');
    }
    if (ok(b.renda) && cidade.renda) {
      var d = 100 * (b.renda / cidade.renda - 1);
      f.push('A renda média do responsável pelo domicílio é ' + reais(b.renda) + ', ' +
        (Math.abs(d) < 5 ? 'próxima da média da cidade' : P.fmt.format(Math.round(Math.abs(d))) + '% ' + (d > 0 ? 'acima' : 'abaixo') + ' da média da cidade') +
        (b.massa && cidade.massa ? '. Somada, a renda mensal dos responsáveis pelos domicílios do bairro chega a ' + milhoes(b.massa) + ' (' + P.fmt1.format(100 * b.massa / cidade.massa) + '% da cidade)' : '') + '.');
    }
    if (b.idade && P.soma(b.idade) && P.soma(cidade.idade)) {
      var tb = P.soma(b.idade), tc = P.soma(cidade.idade), maior = null;
      faixas.forEach(function (nome, i) {
        var pb = 100 * b.idade[i] / tb, pc = 100 * cidade.idade[i] / tc, dif = pb - pc;
        if (!maior || Math.abs(dif) > Math.abs(maior.dif)) maior = { nome: nome, pb: pb, pc: pc, dif: dif };
      });
      f.push(Math.abs(maior.dif) < 2.5 ? 'A distribuição de idade dos moradores é parecida com a da cidade.' :
        'Em relação à cidade, o bairro tem ' + (maior.dif > 0 ? 'mais' : 'menos') + ' moradores de ' + maior.nome + ': ' +
        P.fmt1.format(maior.pb) + '% (cidade: ' + P.fmt1.format(maior.pc) + '%).');
    }
    var mov = movimento(b);
    if (mov) f.push(mov.frase);
    if (b.end && b.area) {
      f.push('O Censo registrou ' + P.num(b.end.comercio || 0) + ' endereços de comércio e serviços no bairro (' + dec(b.comKm2) + ' por km²; cidade: ' + dec(cidade.comKm2) + '), ' +
        P.num(b.end.ensino || 0) + ' de escolas e ' + P.num(b.end.saude || 0) + ' de saúde.');
    }
    if (ok(b.ab12) && ok(b.abMil)) {
      f.push('Nos últimos 12 meses abriram ' + P.num(b.ab12) + ' empresas no bairro, ' + dec(b.abMil) + ' por mil moradores (cidade: ' + dec(cidade.abMil) + ')' +
        (ok(b.cresc) ? '; entre ' + anos[iIni] + ' e ' + anos[iFim] + ', o total de empresas ativas ' + (b.cresc >= 0 ? 'cresceu ' : 'diminuiu ') + P.fmt1.format(Math.abs(b.cresc)) + '% ao ano (cidade: ' + P.pct(cidade.cresc) + ')' : '') + '.');
    }
    var se = b.p.secoes || {};
    var sec = Object.keys(se).sort(function (x, y) { return se[y] - se[x]; }).slice(0, 3);
    if (sec.length) f.push('Grandes áreas com mais empresas: ' + sec.map(function (l) { return (D.secoes[l] || l).toLowerCase(); }).join(', ') + '.');
    document.getElementById('leitura').innerHTML = f.map(function (x) { return '<li>' + P.esc(x) + '</li>'; }).join('');

    perfil(b);
    painelMovimento(b, mov);
    graficoIdade(b);
    graficoEconomia(b);
    graficoEmpresas(b);
  }

  // ------------------------------------------------------------------ movimento de pessoas
  function movimento(b) {
    if (!ok(b.empPor100) || !cidade.empPor100) return null;
    var k = b.empPor100 / cidade.empPor100, tipo, frase;
    var base = P.fmt1.format(b.empPor100) + ' empregos formais para cada 100 moradores (cidade: ' + P.fmt1.format(cidade.empPor100) + ')';
    if (k >= 2) { tipo = 'Polo de trabalho'; frase = 'Polo de trabalho: o bairro recebe gente de outros bairros durante o dia, com ' + base + '.'; }
    else if (k >= 0.8) { tipo = 'Misto'; frase = 'Bairro misto, com equilíbrio entre quem mora e quem trabalha nele: ' + base + '.'; }
    else { tipo = 'Mais residencial'; frase = 'Bairro mais residencial: boa parte dos moradores trabalha em outros bairros, então o movimento tende a ser maior à noite e nos fins de semana (' + base + ').'; }
    return { tipo: tipo, k: k, frase: frase };
  }
  function painelMovimento(b, mov) {
    var el = document.getElementById('movimento');
    if (!mov) { el.innerHTML = '<p class="nota">Sem empregos localizados neste bairro na RAIS, ou poucos moradores para calcular a taxa.</p>'; return; }
    // Escala logarítmica de 1/4 a 4 vezes a cidade: a cidade fica no meio.
    var pos = 50 + 50 * Math.max(-1, Math.min(1, Math.log(mov.k) / Math.log(4)));
    el.innerHTML = '<div class="movimento-tipo">' + P.esc(mov.tipo) + '</div>' +
      '<div class="movimento-escala" role="img" aria-label="' + P.esc(mov.frase) + '">' +
      '<span class="movimento-cidade"><em>cidade</em></span>' +
      '<span class="movimento-marca" style="left:' + pos + '%"></span></div>' +
      '<div class="movimento-rotulos"><span>mais residencial</span><span>misto</span><span>polo de trabalho</span></div>' +
      '<ul class="lista">' +
      '<li><span>Moradores</span><span>' + P.num(b.pop) + '</span></li>' +
      '<li><span>Empregos formais privados no bairro</span><span>' + P.num(b.emp) + '</span></li>' +
      '<li><span>Escolas e unidades de saúde (endereços)</span><span>' + P.num(b.end ? (b.end.ensino || 0) + (b.end.saude || 0) : null) + '</span></li>' +
      '<li><span>Templos e locais religiosos (endereços)</span><span>' + P.num(b.end ? b.end.religioso || 0 : null) + '</span></li>' +
      '</ul><p class="nota">Escolas, unidades de saúde e templos também atraem pessoas de fora do bairro. A RAIS não localiza todos os empregos; use o número para comparar bairros.</p>';
  }

  // ------------------------------------------------------------------ perfil (cidade = 100)
  function perfil(b) {
    var h = INDICADORES.map(function (ind) {
      var v = b[ind.k], ref = cidade[ind.k];
      if (!ok(v) || !ok(ref) || !ref) return '<div class="perfil-linha"><span class="perfil-rotulo">' + P.esc(ind.t) + '</span><span class="perfil-barra"></span><span class="perfil-valor">sem dado</span></div>';
      var idx = 100 * v / ref, larg = Math.min(idx, 300) / 3;
      return '<div class="perfil-linha" title="' + P.esc(ind.t + ': ' + ind.f(v) + ' (cidade: ' + ind.f(ref) + ')') + '">' +
        '<span class="perfil-rotulo">' + P.esc(ind.t) + '</span>' +
        '<span class="perfil-barra"><i class="' + (idx >= 100 ? 'acima' : 'abaixo') + '" style="width:' + larg + '%"></i><b></b></span>' +
        '<span class="perfil-valor">' + P.fmt.format(Math.round(idx)) + (idx > 300 ? '+' : '') + '</span></div>';
    }).join('');
    document.getElementById('perfil').innerHTML = h + '<p class="nota">Traço vertical: a cidade (100); a barra vai até 300. Passe o mouse sobre uma linha para ver os valores.</p>';
  }

  // ------------------------------------------------------------------ gráficos
  function graficoIdade(b) {
    if (!b.idade || !faixas.length) { P.grafico('g-idade', { type: 'bar', data: { labels: [], datasets: [] } }); return; }
    var tb = P.soma(b.idade), tc = P.soma(cidade.idade);
    P.grafico('g-idade', { type: 'bar', data: { labels: faixas, datasets: [
      { label: b.n, data: b.idade.map(function (x) { return Math.round(1000 * x / tb) / 10; }), backgroundColor: '#2458ba' },
      { type: 'line', label: 'Cidade', data: cidade.idade.map(function (x) { return Math.round(1000 * x / tc) / 10; }), borderColor: '#14213a', borderDash: [5, 4], pointRadius: 3, fill: false }] },
      options: { plugins: { legend: { position: 'bottom' }, tooltip: { callbacks: { label: function (c) { return c.dataset.label + ': ' + P.fmt1.format(c.raw) + '%'; } } } },
        scales: { y: { beginAtZero: true, title: { display: true, text: '% dos moradores' } } } } });
  }
  function graficoEconomia(b) {
    var se = b.p.secoes || {}, sv = b.empSecoes || {}, te = P.soma(Object.values(se)), tv = P.soma(Object.values(sv));
    var peso = function (l) { return (te ? (se[l] || 0) / te : 0) + (tv ? (sv[l] || 0) / tv : 0); };
    var letras = Object.keys(D.secoes).filter(function (l) { return (se[l] || 0) + (sv[l] || 0) > 0; })
      .sort(function (x, y) { return peso(y) - peso(x); }).slice(0, 8);
    var ds = [{ label: 'Empresas ativas', data: letras.map(function (l) { return te ? Math.round(1000 * (se[l] || 0) / te) / 10 : null; }), backgroundColor: '#2458ba' }];
    if (tv) ds.push({ label: 'Empregos formais', data: letras.map(function (l) { return Math.round(1000 * (sv[l] || 0) / tv) / 10; }), backgroundColor: '#9a561c' });
    P.grafico('g-economia', { type: 'bar', data: { labels: letras.map(function (l) { return D.secoes[l] || l; }), datasets: ds },
      options: { indexAxis: 'y', plugins: { legend: { position: 'bottom' }, tooltip: { callbacks: { label: function (c) { return c.dataset.label + ': ' + P.fmt1.format(c.raw) + '% do bairro'; } } } },
        scales: { x: { beginAtZero: true, title: { display: true, text: '% do bairro' } },
          y: { ticks: { autoSkip: false, callback: function (v) { var t = this.getLabelForValue(v); return t.length > 34 ? t.slice(0, 33) + '…' : t; } } } } } });
  }
  function graficoEmpresas(b) {
    if (!b.t) { P.grafico('g-empresas', { type: 'bar', data: { labels: [], datasets: [] } }); return; }
    var rot = anos.map(function (a, i) { return i === nAnos - 1 ? rotuloMes(T.competencia) : String(a); });
    var y1 = P.eixoNumero('aberturas'); y1.position = 'right'; y1.grid = { drawOnChartArea: false };
    P.grafico('g-empresas', { type: 'bar', data: { labels: rot, datasets: [
      { type: 'line', label: 'Empresas ativas', data: b.t.est, borderColor: '#2458ba', backgroundColor: '#2458ba', tension: .25, yAxisID: 'y' },
      { label: 'Aberturas no ano', data: b.t.ab, backgroundColor: '#c6d8f5', yAxisID: 'y1' }] },
      options: { plugins: { legend: { position: 'bottom' } }, scales: { y: P.eixoNumero('ativas'), y1: y1 } } });
  }

  // ------------------------------------------------------------------ mapa de comparação
  var selInd = document.getElementById('indicador-mapa'), mapa = null, camada = null, legenda = null;
  INDICADORES.forEach(function (ind) { selInd.insertAdjacentHTML('beforeend', '<option value="' + ind.i + '">' + P.esc(ind.t) + '</option>'); });
  selInd.value = 'empregosMorador';
  function desenharMapa() {
    if (!window.L) return;
    var ind = INDICADORES.filter(function (x) { return x.i === selInd.value; })[0] || INDICADORES[2];
    if (!mapa) {
      mapa = L.map('mapa-bairros', { preferCanvas: true, zoomSnap: 0.25, maxZoom: 14 });
      L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 14, attribution: '© colaboradores do <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>' }).addTo(mapa);
      mapa.createPane('mascara').style.zIndex = 350;
      mapa.getPane('mascara').style.pointerEvents = 'none';
      if (D.mascara) L.geoJSON(D.mascara, { pane: 'mascara', interactive: false, style: { stroke: false, fillColor: '#ebeff7', fillOpacity: 0.94 } }).addTo(mapa);
      legenda = L.control({ position: 'bottomright' });
      legenda.onAdd = function () { this._div = L.DomUtil.create('div', 'legenda'); return this._div; };
      legenda.addTo(mapa);
    }
    var vals = bairros.map(function (b) { return b[ind.k]; }).filter(ok).sort(function (a, b) { return a - b; });
    var cortes = vals.length ? [1, 2, 3, 4].map(function (k) { return vals[Math.floor(k * (vals.length - 1) / 5)]; }) : [];
    var cor = function (x) { if (!ok(x)) return '#ffffff'; var i = 0; while (i < cortes.length && x > cortes[i]) i++; return P.ESCALA[i]; };
    if (camada) camada.remove();
    camada = L.geoJSON(D.bairros, {
      style: function (f) { return { color: '#204f9d', weight: 1, opacity: 0.8, fillColor: cor(porCodigo[f.properties.codigo][ind.k]), fillOpacity: 0.75 }; },
      onEachFeature: function (f, l) {
        var b = porCodigo[f.properties.codigo];
        l.bindTooltip(function () { return '<strong>' + P.esc(b.n) + '</strong><br>' + P.esc(ind.t) + ': ' + (ok(b[ind.k]) ? ind.f(b[ind.k]) : 'sem dado'); }, { sticky: true, direction: 'top' });
        l.on('click', function () { escolher(b.c, true); });
      }
    }).addTo(mapa);
    var h = '<strong>' + P.esc(ind.t) + '</strong>';
    P.ESCALA.forEach(function (c, i) {
      var t = i < cortes.length ? 'até ' + ind.f(cortes[i]) : 'acima de ' + ind.f(cortes[cortes.length - 1]);
      h += '<div><i style="background:' + c + '"></i>' + t + '</div>';
    });
    legenda._div.innerHTML = h + '<div><i style="background:#fff"></i>sem dado</div>';
    mapa.invalidateSize();
    mapa.fitBounds(camada.getBounds(), { padding: [8, 8] });
    destacar();
  }
  function destacar() {
    if (!camada) return;
    camada.eachLayer(function (l) {
      var sim = atual && l.feature.properties.codigo === atual.c;
      l.setStyle({ weight: sim ? 3 : 1, color: sim ? '#14213a' : '#204f9d' });
      if (sim) l.bringToFront();
    });
  }
  selInd.addEventListener('change', desenharMapa);

  // ------------------------------------------------------------------ tabela
  var colunasBairros = [
    { t: 'Bairro', v: function (b) { return b.n; }, f: function (x, b) { return '<a href="#' + b.c + '" data-bairro="' + b.c + '">' + P.esc(x) + '</a>'; }, esq: true },
    { t: 'Moradores', v: function (b) { return b.pop; }, f: P.num },
    { t: 'Moradores/km²', v: function (b) { return b.dens; }, f: P.num },
    { t: 'Renda média', v: function (b) { return b.renda; }, f: reais },
    { t: 'Empregos por 100 moradores', v: function (b) { return b.empPor100; }, f: dec },
    { t: 'Comércio e serviços/km²', v: function (b) { return b.comKm2; }, f: dec },
    { t: 'Empresas ativas', v: function (b) { return b.ativas; }, f: P.num },
    { t: 'Abertas em 12 meses', v: function (b) { return b.ab12; }, f: P.num },
    { t: 'Cresc./ano ' + (anos[iIni] || '') + '–' + (anos[iFim] || ''), v: function (b) { return b.cresc; }, f: function (x) { return ok(x) ? (x >= 0 ? '+' : '−') + P.fmt1.format(Math.abs(x)) + '%' : '–'; } }
  ];
  if (iss) colunasBairros.push({
    t: 'ISS acumulado em R$ (' + rotuloMes(iss.inicio) + ' a ' + rotuloMes(iss.competencia) + ')',
    v: function (b) { return b.iss; }, f: reais
  });
  P.tabela('t-bairros', colunasBairros, bairros, { i: 1, d: -1 });
  document.getElementById('t-bairros').addEventListener('click', function (e) {
    var a = e.target.closest('a[data-bairro]'); if (!a) return;
    e.preventDefault(); escolher(a.getAttribute('data-bairro'), true);
  });

  document.getElementById('comp').textContent = rotuloMes(T.competencia || (D.resumo && D.resumo.competencia_cnpj));
  document.getElementById('ano-rais').textContent = E.ano_rais || '–';
  document.getElementById('gerado').textContent = D.resumo && D.resumo.gerado_em ? D.resumo.gerado_em.split('-').reverse().join('/') : '–';

  var inicial = location.hash.slice(1);
  escolher(porCodigo[inicial] ? inicial : (porCodigo['4314902008'] ? '4314902008' : bairros[0].c));
  desenharMapa();
  window.addEventListener('hashchange', function () { var c = location.hash.slice(1); if (porCodigo[c] && (!atual || atual.c !== c)) escolher(c); });
})();
