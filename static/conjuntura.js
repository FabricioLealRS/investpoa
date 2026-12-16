(function () {
  'use strict';
  var E = window.EMPREGO, T = window.TERRITORIAL, D = window.DADOS, P = window.Painel;
  var nomesMes = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];
  var mesesExtenso = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro'];
  function rotuloMes(m) { var p = m.split('-'); return nomesMes[+p[1] - 1] + '/' + p[0].slice(2); }
  function extenso(m) { var p = m.split('-'); return mesesExtenso[+p[1] - 1] + ' de ' + p[0]; }
  function sinal(v) { return v === null || v === undefined || isNaN(v) ? '–' : (v >= 0 ? '+' : '−') + P.num(Math.abs(v)); }
  function variacao(a, b) { return a === null || b === null || !b ? null : 100 * (a / b - 1); }
  function somaJanela(lista, fim, tam) {
    if (fim - tam + 1 < 0) return null;
    var s = 0;
    for (var i = fim - tam + 1; i <= fim; i++) { if (lista[i] === null || lista[i] === undefined) return null; s += lista[i]; }
    return s;
  }
  var legenda = { position: 'bottom' };
  var dadosIss = document.getElementById('dados-iss');
  var iss = dadosIss ? JSON.parse(dadosIss.textContent) : null;

  // ------------------------------------------------------------------ empregos (CAGED)
  var meses = E.caged.meses;
  var saldoMes = meses.map(function (m) { return m[1] - m[2]; });
  var saldo12 = saldoMes.map(function (x, i) { return somaJanela(saldoMes, i, 12); });
  var u = meses.length - 1;
  var adm12 = somaJanela(meses.map(function (m) { return m[1]; }), u, 12);
  var des12 = somaJanela(meses.map(function (m) { return m[2]; }), u, 12);
  var s12 = saldo12[u], s12ant = u >= 12 ? saldo12[u - 12] : null;
  var estoque = E.vinculos_ativos - (E.vinculos_publicos || 0);

  // ------------------------------------------------------------------ empresas (série mensal do cadastro)
  var M = T.mensal || null;
  var mm = M ? M.meses : [];
  // O mês da edição do cadastro costuma vir incompleto: o recorte para comparação para no mês anterior.
  var um = mm.length - 2;
  var ab12 = M ? somaJanela(M.ab, um, 12) : null, ab12ant = M ? somaJanela(M.ab, um - 12, 12) : null;
  var enc12 = M ? somaJanela(M.sai_enc, um, 12) : null, enc12ant = M ? somaJanela(M.sai_enc, um - 12, 12) : null;
  var adm12c = M ? somaJanela(M.sai_adm, um, 12) : null;

  var kP = P.numero(sinal(s12), 'saldo de empregos em 12 meses até ' + rotuloMes(meses[u][0]), '', 'saldo12') +
    P.numero(estoque ? P.pct(100 * s12 / estoque) : '–', 'crescimento do emprego privado em 12 meses (sobre o estoque da RAIS ' + E.ano_rais + ')', '', 'crescEmprego') +
    P.numero(P.num(ab12), 'empresas abertas em 12 meses' + (M ? ' até ' + rotuloMes(mm[um]) : ''), '', 'aberturas12') +
    P.numero(P.num(enc12), 'encerramentos declarados em 12 meses', '', 'encerramentos');
  var kM = P.numero(sinal(saldoMes[u]), 'saldo de empregos com carteira em ' + rotuloMes(meses[u][0]), '', 'saldoMes') +
    P.numero(P.pct(variacao(ab12, ab12ant)), 'aberturas frente aos 12 meses anteriores', '', 'aberturasVar');
  if (iss && iss.acumulado !== null) {
    kP += P.numero(P.reais.format(iss.acumulado), 'ISS acumulado em 12 meses até ' + rotuloMes(iss.competencia));
  }
  document.getElementById('kpis').innerHTML = kP +
    '<div class="kpis-mais"><h3 class="kpis-mais-titulo">Mais indicadores: saldo do mês, variação das aberturas</h3><div class="kpis">' + kM + '</div></div>';

  var topoSetor = E.caged.setores_12m.map(function (x) { return [x[1], x[2] - x[3]]; }).sort(function (a, b) { return b[1] - a[1]; });
  function vp(v) { return v === null ? '' : (v >= 0 ? '+' : '−') + P.pct(Math.abs(v)); }
  var vAb = variacao(ab12, ab12ant), vEnc = variacao(enc12, enc12ant);
  if (P.sinais) P.sinais('sinais', 'A economia de Porto Alegre agora', [
    s12 === null ? null : { pergunta: 'O que mostra o emprego com carteira?', resposta: 'Saldo de ' + sinal(s12) + ' vagas em 12 meses',
      texto: 'Admissões menos desligamentos com carteira até ' + rotuloMes(meses[u][0]) + (s12ant !== null ? ' (nos 12 meses anteriores: ' + sinal(s12ant) + ').' : '.') + ' É saldo de movimentações, não o total de empregos: informais, MEI sem empregado e estatutários ficam de fora.',
      tom: 'neutro', info: 'saldo12' },
    ab12 === null ? null : { pergunta: 'Quantas empresas abriram?', resposta: P.num(ab12) + ' aberturas em 12 meses',
      texto: (vAb === null ? '' : vp(vAb) + ' frente aos 12 meses anteriores (inclui MEI). ') + 'É abertura de CNPJ, não início de operação.', tom: 'neutro', info: 'aberturas12' },
    enc12 === null ? null : { pergunta: 'Quantas empresas pediram baixa?', resposta: P.num(enc12) + ' encerramentos declarados em 12 meses',
      texto: (vEnc === null ? '' : vp(vEnc) + ' frente aos 12 meses anteriores. ') + 'Só conta quem pediu a baixa. Quem para sem pedir sai do cadastro depois, por ação da Receita (saída administrativa), então este número não é o total de fechamentos nem serve para comparar com as aberturas.', tom: 'neutro', info: 'encerramentos' },
    topoSetor.length < 2 ? null : { pergunta: 'Quem está contratando?', resposta: topoSetor[0][0] + ' lidera',
      texto: 'Saldo de ' + sinal(topoSetor[0][1]) + ' vagas em 12 meses. No outro extremo, ' + topoSetor[topoSetor.length - 1][0].toLowerCase() + ' (' + sinal(topoSetor[topoSetor.length - 1][1]) + ').', tom: 'neutro' }
  ]);

  // ------------------------------------------------------------------ leitura automática
  var frases = [];
  if (iss && iss.variacao !== null) {
    frases.push('O ISS somou ' + P.reais.format(iss.acumulado) + ' nos 12 meses até ' + extenso(iss.competencia) +
      ' (' + vp(iss.variacao) + ' em valores nominais frente aos 12 meses anteriores).');
  }
  if (s12 !== null) {
    frases.push('Nos 12 meses até ' + extenso(meses[u][0]) + ', Porto Alegre ' + (s12 >= 0 ? 'criou' : 'perdeu') + ' ' + P.num(Math.abs(s12)) +
      ' empregos com carteira (' + P.num(adm12) + ' admissões e ' + P.num(des12) + ' desligamentos)' +
      (s12ant !== null ? ', ' + (s12 >= s12ant ? 'acima' : 'abaixo') + ' do saldo dos 12 meses anteriores (' + sinal(s12ant) + ').' : '.'));
  }
  var setores = E.caged.setores_12m.map(function (x) { return [x[1], x[2] - x[3]]; }).sort(function (a, b) { return b[1] - a[1]; });
  if (setores.length >= 2) {
    var pos = setores.filter(function (x) { return x[1] > 0; }).slice(0, 2), neg = setores.filter(function (x) { return x[1] < 0; }).slice(-2).reverse();
    if (pos.length) frases.push('Quem mais contratou: ' + pos.map(function (x) { return x[0].toLowerCase() + ' (' + sinal(x[1]) + ')'; }).join(' e ') + '.');
    if (neg.length) frases.push('Quem mais cortou: ' + neg.map(function (x) { return x[0].toLowerCase() + ' (' + sinal(x[1]) + ')'; }).join(' e ') + '.');
  }
  if (ab12 !== null) {
    var v = variacao(ab12, ab12ant);
    frases.push('Abriram ' + P.num(ab12) + ' empresas nos 12 meses até ' + extenso(mm[um]) + (v !== null ? ', ' + P.fmt1.format(Math.abs(v)) + '% ' + (v >= 0 ? 'a mais' : 'a menos') + ' que nos 12 meses anteriores' : '') + '.');
  }
  if (enc12 !== null && enc12ant !== null) {
    var ve = variacao(enc12, enc12ant);
    frases.push('Os encerramentos pedidos pelas próprias empresas somaram ' + P.num(enc12) + (ve !== null ? ' (' + (ve >= 0 ? '+' : '−') + P.fmt1.format(Math.abs(ve)) + '% em 12 meses)' : '') +
      '. As saídas administrativas da Receita, que limpam o cadastro de empresas já paradas, foram ' + P.num(adm12c) + '.');
  } else if (!M || enc12 === null) {
    frases.push('A separação das saídas por motivo e a série mensal de empresas aparecem depois da próxima atualização do cadastro.');
  }
  document.getElementById('leitura').innerHTML = frases.map(function (f) { return '<li>' + P.esc(f) + '</li>'; }).join('');

  // ------------------------------------------------------------------ gráficos
  P.grafico('g-caged12', { type: 'line', data: { labels: meses.map(function (m) { return rotuloMes(m[0]); }), datasets: [
    { label: 'Saldo em 12 meses', data: saldo12, borderColor: '#2458ba', backgroundColor: '#e6effe', fill: true, tension: .25, spanGaps: false },
    { type: 'bar', label: 'Saldo do mês', data: saldoMes, backgroundColor: saldoMes.map(function (x) { return x >= 0 ? 'rgba(70,117,193,.35)' : 'rgba(184,59,86,.35)'; }) }] },
    options: { plugins: { legend: legenda }, scales: { y: { title: { display: true, text: 'empregos' } } } } });

  function semDado(id) {
    document.getElementById(id).closest('.g').innerHTML = '<p class="dica">Sem informação nesta carga: aparece depois da próxima atualização do cadastro.</p>';
  }
  if (M) {
    var ini = Math.max(0, mm.length - 48);
    var rot = mm.slice(ini).map(rotuloMes);
    var media12 = M.ab.map(function (x, i) { var s = somaJanela(M.ab, i, 12); return s === null ? null : +(s / 12).toFixed(0); });
    P.grafico('g-aberturas', { data: { labels: rot, datasets: [
      { type: 'bar', label: 'Empresas abertas', data: M.ab.slice(ini), backgroundColor: '#204f9d' },
      { type: 'line', label: 'Média de 12 meses', data: media12.slice(ini), borderColor: '#14213a', tension: .25, pointRadius: 0 }] },
      options: { plugins: { legend: legenda }, scales: { y: P.eixoNumero() } } });
    P.grafico('g-saidas', { type: 'bar', data: { labels: rot, datasets: [
      { label: 'Encerramento declarado', data: M.sai_enc.slice(ini), backgroundColor: '#b83b56' },
      { label: 'Saída administrativa', data: M.sai_adm.slice(ini), backgroundColor: '#e3a3b1' },
      { label: 'Reorganização', data: M.sai_reorg.slice(ini), backgroundColor: '#b9c7da' }] },
      options: { plugins: { legend: legenda }, scales: { x: { stacked: true }, y: Object.assign(P.eixoNumero(), { stacked: true }) } } });
  } else {
    semDado('g-aberturas');
    semDado('g-saidas');
  }
  P.grafico('g-setores12', { type: 'bar', data: { labels: setores.map(function (x) { return x[0]; }), datasets: [{ label: 'Saldo em 12 meses', data: setores.map(function (x) { return x[1]; }), backgroundColor: setores.map(function (x) { return x[1] >= 0 ? '#4675c1' : '#b83b56'; }) }] },
    options: { indexAxis: 'y', plugins: { legend: { display: false } }, scales: { x: { title: { display: true, text: 'empregos' } } } } });

  if (iss) {
    var serieIss = document.getElementById('serie-iss');
    var inicioAcumulado = iss.serie.findIndex(function (linha) { return linha[2] !== null; });
    serieIss.options[1].disabled = inicioAcumulado === -1;
    function desenharIss() {
      var coluna = Number(serieIss.value);
      var serie = coluna === 1 ? iss.serie : iss.serie.slice(inicioAcumulado);
      P.grafico('g-iss', {
        type: 'line',
        data: {
          labels: serie.map(function (linha) { return rotuloMes(linha[0]); }),
          datasets: [{
            label: coluna === 1 ? 'ISS mensal' : 'ISS em 12 meses',
            data: serie.map(function (linha) { return linha[coluna] === null ? null : linha[coluna] / 1e6; }),
            borderColor: P.CORES[0], pointRadius: 0, spanGaps: false
          }]
        },
        options: { plugins: { legend: { display: false }, tooltip: { callbacks: {
          label: function (item) { return P.reais.format(item.raw * 1e6); }
        } } }, scales: { y: P.eixoNumero('R$ milhões') } }
      });
    }
    serieIss.addEventListener('change', desenharIss);
    desenharIss();
  }

  // ------------------------------------------------------------------ Porto Alegre, RS e Brasil
  // Emprego: saldo do CAGED em 12 meses sobre os vínculos CLT da RAIS. Aberturas: todos os estabelecimentos do CNPJ (qualquer natureza),
  // a mesma regra nos três recortes; por isso Porto Alegre aqui não bate com as "empresas" do resto do site.
  var C = E.comparacao, A = T.comparacao;
  var RECORTES = [['poa', 'Porto Alegre'], ['rs', 'Rio Grande do Sul'], ['br', 'Brasil']];
  var CORES_REC = { poa: '#2458ba', rs: '#9a561c', br: '#14213a' };
  if (C && C.meses && C.meses.length >= 12) {
    var nc = C.meses.length - 1, ua = A ? A.meses.length - 2 : -1;
    var linhasComp = RECORTES.map(function (r) {
      var k = r[0], s = somaJanela(C[k], nc, 12), est = C.estoque ? C.estoque[k] : null;
      var a12 = A ? somaJanela(A.aberturas[k], ua, 12) : null, a12ant = A ? somaJanela(A.aberturas[k], ua - 12, 12) : null;
      return { n: r[1], saldo: s, taxa: est && s !== null ? 100 * s / est : null, ab: a12, abVar: variacao(a12, a12ant),
               abPor100: A && A.ativos && A.ativos[k] && a12 !== null ? 100 * a12 / A.ativos[k] : null };
    });
    var pct2 = function (x) { return x === null || x === undefined ? '–' : (x >= 0 ? '+' : '−') + P.fmt2.format(Math.abs(x)) + '%'; };
    P.tabela('t-comparacao', [
      { t: 'Recorte', esq: true, v: function (r) { return r.n; } },
      { t: 'Saldo de empregos em 12 meses (até ' + rotuloMes(C.meses[nc]) + ')', v: function (r) { return r.saldo; }, f: sinal },
      { t: 'Saldo em % dos empregos com carteira (RAIS ' + (C.estoque ? C.estoque.ano : '') + ')', v: function (r) { return r.taxa; }, f: pct2 },
      { t: 'Estabelecimentos abertos em 12 meses' + (A ? ' (até ' + rotuloMes(A.meses[ua]) + ')' : ''), v: function (r) { return r.ab; }, f: P.num },
      { t: 'Aberturas frente aos 12 meses anteriores', v: function (r) { return r.abVar; }, f: pct2 },
      { t: 'Aberturas por 100 estabelecimentos ativos', v: function (r) { return r.abPor100; }, f: function (x) { return x === null ? '–' : P.fmt1.format(x); } }
    ], linhasComp, { i: 0, d: 1 }, 'conjuntura-poa-rs-brasil');
    if (C.estoque) {
      var ini12 = 11;
      P.grafico('g-comparacao', { type: 'line', data: { labels: C.meses.slice(ini12).map(rotuloMes), datasets: RECORTES.map(function (r) {
        var k = r[0];
        return { label: r[1], borderColor: CORES_REC[k], backgroundColor: CORES_REC[k], tension: .25, pointRadius: 2,
                 data: C.meses.slice(ini12).map(function (_, j) { var s = somaJanela(C[k], j + ini12, 12); return s === null ? null : +(100 * s / C.estoque[k]).toFixed(2); }) };
      }) }, options: { plugins: { legend: legenda, tooltip: { callbacks: { label: function (c) { return c.dataset.label + ': ' + pct2(c.raw); } } } },
        scales: { y: { title: { display: true, text: '% dos empregos com carteira' } } } } });
    }
    if (!A) document.getElementById('nota-comparacao').textContent = 'A comparação das aberturas aparece depois de rodar comparar_aberturas com os arquivos nacionais do CNPJ.';
  } else {
    document.getElementById('bloco-comparacao').hidden = true;
  }

  // ------------------------------------------------------------------ tabela mensal (CAGED e cadastro no mesmo mês)
  var porMes = {};
  meses.forEach(function (m, i) { porMes[m[0]] = { mes: m[0], adm: m[1], des: m[2], saldo: saldoMes[i], saldo12: saldo12[i] }; });
  if (M) mm.forEach(function (x, i) {
    var r = porMes[x] || (porMes[x] = { mes: x });
    r.ab = M.ab[i]; r.enc = M.sai_enc[i]; r.sadm = M.sai_adm[i];
  });
  if (iss) iss.serie.forEach(function (linha) {
    var r = porMes[linha[0]] || (porMes[linha[0]] = { mes: linha[0] });
    r.iss = linha[1];
  });
  var linhas = Object.keys(porMes).sort().slice(-36).map(function (k) { return porMes[k]; });
  var campo = function (k, f) { return { v: function (r) { return r[k] === undefined ? null : r[k]; }, f: f || P.num }; };
  var colunasMensais = [
    Object.assign({ t: 'Mês', esq: true, f: function (v) { return rotuloMes(v); } }, { v: function (r) { return r.mes; } }),
    Object.assign({ t: 'Admissões' }, campo('adm')),
    Object.assign({ t: 'Desligamentos' }, campo('des')),
    Object.assign({ t: 'Saldo' }, campo('saldo', sinal)),
    Object.assign({ t: 'Saldo em 12 meses' }, campo('saldo12', sinal)),
    Object.assign({ t: 'Empresas abertas' }, campo('ab')),
    Object.assign({ t: 'Encerramentos declarados' }, campo('enc')),
    Object.assign({ t: 'Saídas administrativas' }, campo('sadm'))
  ];
  if (iss) colunasMensais.push(Object.assign({ t: 'Arrecadação de ISS (R$)' }, campo('iss', function (v) {
    return v === null ? '–' : P.reais.format(v);
  })));
  P.tabela('t-mensal', colunasMensais, linhas, { i: 0, d: -1 });

  document.getElementById('comp').textContent = T.competencia;
  document.getElementById('gerado').textContent = T.gerado_em;
  P.sobre();
})();
