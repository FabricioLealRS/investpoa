// Setores: retrato de cada grupo da CNAE na cidade (empresas, crescimento, sobrevivência, empregos, remuneração e bairros).
(function () {
  'use strict';
  var S = window.SETORES, D = window.DADOS, P = window.Painel;
  if (!S || !P) return;
  P.sobre();
  var MIN_EMPRESAS = 30;
  var anos = S.anos, H = S.horizontes, nAnos = anos.length;
  // Último ano completo e a janela de 5 anos antes dele (o ano corrente ainda está em curso).
  var iFim = nAnos - 2, iIni = Math.max(0, iFim - 5);
  var grupos = Object.keys(S.grupos).map(function (c) { var g = S.grupos[c]; g.c = c; return g; });
  var nomesMes = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];
  function rotuloMes(m) { if (!m) return '–'; var p = m.split('-'); return nomesMes[+p[1] - 1] + '/' + p[0]; }
  function sinal(v) { return v === null || v === undefined || isNaN(v) ? '–' : (v >= 0 ? '+' : '−') + P.num(Math.abs(v)); }
  function reais(v) { return v === null || v === undefined ? '–' : P.reais.format(v); }
  function semAcento(t) { return String(t).normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase(); }

  // ------------------------------------------------------------------ medidas de um setor
  function ativas(g) { return g.est[nAnos - 1]; }
  function crescimento(g) {
    var a = g.est[iIni], b = g.est[iFim];
    return a >= MIN_EMPRESAS ? 100 * (Math.pow(b / a, 1 / (iFim - iIni)) - 1) : null;
  }
  function sobrev(sv, k) {  // sv = [n1, v1, n2, v2, ...] na ordem dos horizontes
    var i = H.indexOf(k);
    return sv && sv[2 * i] >= 20 ? 100 * sv[2 * i + 1] / sv[2 * i] : null;
  }
  function svTotal(g) {  // MEI e não MEI juntos
    return g.sv['0'].map(function (x, i) { return x + g.sv['1'][i]; });
  }
  function saldo12(g) { return g.caged ? g.caged[0] - g.caged[1] : null; }
  function vinculos(g) { return g.rais ? g.rais[0] : null; }
  function tamanhoMedio(g) { return g.rais && g.rais[4] ? g.rais[0] / g.rais[4] : null; }
  function aberturasMedias(g) { return P.media(g.ab.slice(iIni + 1, iFim + 1)); }
  function massa(g) { return g.rais && g.rais[5] ? g.rais[5] : null; }
  function milhoes(v) { return v === null || v === undefined ? '–' : v >= 1e9 ? 'R$ ' + P.fmt1.format(v / 1e9) + ' bi' : 'R$ ' + P.fmt1.format(v / 1e6) + ' mi'; }
  // Porte: [não informado, MEI, micro, pequeno porte, demais], só empresas ativas.
  var PORTES = ['Não informado', 'MEI', 'Microempresa', 'Pequeno porte', 'Demais portes'];
  function pctMicroPequena(g) { var a = ativas(g); return g.portes && a ? 100 * (g.portes[2] + g.portes[3]) / a : null; }

  // Cidade (soma dos setores), para comparação.
  var cidade = { est: new Array(nAnos).fill(0), sv: { '0': new Array(2 * H.length).fill(0), '1': new Array(2 * H.length).fill(0) }, portes: [0, 0, 0, 0, 0] };
  grupos.forEach(function (g) {
    g.est.forEach(function (x, i) { cidade.est[i] += x; });
    if (g.portes) g.portes.forEach(function (x, i) { cidade.portes[i] += x; });
    ['0', '1'].forEach(function (k) { g.sv[k].forEach(function (x, i) { cidade.sv[k][i] += x; }); });
  });
  var cidadeCresc = crescimento(cidade), cidadeSv3 = sobrev(svTotal(cidade), 3), cidadeSv3Neg = sobrev(cidade.sv['0'], 3);
  var totalAtivas = ativas(cidade);

  // ------------------------------------------------------------------ busca do setor
  var entrada = document.getElementById('buscar-setor'), lista = document.getElementById('lista-setores');
  var visiveis = grupos.filter(function (g) { return ativas(g) > 0; }).sort(function (a, b) { return ativas(b) - ativas(a); });
  var sugestoes = [], marcada = -1;
  function sugerir() {
    var q = semAcento(entrada.value.trim());
    sugestoes = visiveis.filter(function (g) {
      return !q || g.c.indexOf(q) === 0 || semAcento(g.n).indexOf(q) >= 0 || semAcento(S.secoes[g.s] || '').indexOf(q) >= 0;
    }).slice(0, 12);
    marcada = -1;
    lista.innerHTML = sugestoes.map(function (g, i) {
      return '<li role="option" id="op-' + i + '" data-i="' + i + '" aria-selected="false"><span>' + P.esc(g.n) + '</span>' +
        '<span class="busca-codigo">Grupo ' + g.c + ' · ' + P.num(ativas(g)) + ' empresas</span></li>';
    }).join('') || '<li aria-disabled="true">Nenhum setor encontrado.</li>';
    lista.hidden = false;
    entrada.setAttribute('aria-expanded', 'true');
  }
  function fechar() { lista.hidden = true; entrada.setAttribute('aria-expanded', 'false'); entrada.removeAttribute('aria-activedescendant'); }
  function marcar(i) {
    marcada = Math.max(0, Math.min(sugestoes.length - 1, i));
    lista.querySelectorAll('[role=option]').forEach(function (li, j) { li.setAttribute('aria-selected', j === marcada); });
    entrada.setAttribute('aria-activedescendant', 'op-' + marcada);
    var li = document.getElementById('op-' + marcada); if (li) li.scrollIntoView({ block: 'nearest' });
  }
  entrada.addEventListener('input', sugerir);
  entrada.addEventListener('focus', sugerir);
  entrada.addEventListener('keydown', function (e) {
    if (e.key === 'ArrowDown') { e.preventDefault(); if (lista.hidden) sugerir(); marcar(marcada + 1); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); marcar(marcada - 1); }
    else if (e.key === 'Enter') { e.preventDefault(); var g = sugestoes[marcada >= 0 ? marcada : 0]; if (g) escolher(g.c); }
    else if (e.key === 'Escape') fechar();
  });
  lista.addEventListener('mousedown', function (e) {
    var li = e.target.closest('[data-i]'); if (!li) return;
    e.preventDefault(); escolher(sugestoes[+li.getAttribute('data-i')].c);
  });
  entrada.addEventListener('blur', function () { setTimeout(fechar, 120); });

  // ------------------------------------------------------------------ retrato do setor
  var populacao = {};
  Object.keys(S.bairros).forEach(function (c) { populacao[c] = S.bairros[c][1]; });

  function escolher(codigo, rolar) {
    var g = S.grupos[codigo]; if (!g) return;
    entrada.value = g.n;
    fechar();
    history.replaceState(null, '', location.pathname + '#' + codigo);
    desenhar(g);
    if (rolar) document.getElementById('sinais').scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  function desenhar(g) {
    var at = ativas(g), cr = crescimento(g), sv = svTotal(g), sv3 = sobrev(sv, 3), sv3neg = sobrev(g.sv['0'], 3);
    var mei = at ? 100 * g.mei / at : null, srv = at ? 100 * g.mei_srv / at : null;
    var v = vinculos(g), tam = tamanhoMedio(g), s12 = saldo12(g);
    document.getElementById('setor-resumo').innerHTML = '<strong>' + P.esc(g.n) + '</strong><br><span class="nota">Grupo ' + g.c + ' da CNAE · ' + P.esc(S.secoes[g.s] || '') + '</span>';
    var kP = P.numero(P.num(at), 'empresas ativas (' + P.fmt1.format(100 * at / totalAtivas) + '% da cidade)', '', 'setorAtivas') +
      P.numero(cr === null ? '–' : (cr >= 0 ? '+' : '−') + P.fmt1.format(Math.abs(cr)) + '%', 'crescimento médio por ano, ' + anos[iIni] + ' a ' + anos[iFim] + ' (cidade: ' + P.pct(cidadeCresc) + ')', '', 'setorCresc') +
      P.numero(sv3 === null ? '–' : P.fmt.format(Math.round(sv3)) + ' de 100', 'seguiam ativas 3 anos após abrir (cidade: ' + Math.round(cidadeSv3) + ')', '', 'setorSv3') +
      P.numero(g.rais && g.rais[3] ? reais(g.rais[3]) : '–', 'remuneração mediana mensal (RAIS ' + S.ano_rais + ')', '', 'setorRem');
    var kM = P.numero(P.num(aberturasMedias(g)), 'aberturas por ano, em média (' + anos[iIni + 1] + ' a ' + anos[iFim] + ')', '', 'setorAberturas') +
      P.numero(g.idade_media === null ? '–' : P.fmt1.format(g.idade_media) + ' anos', 'idade média das empresas ativas', '', 'setorIdade') +
      P.numero(P.pct(mei), 'são MEI' + (srv >= 1 ? ' (' + P.pct(srv) + ' em atividades de serviço a empresas, estimativa pela CNAE)' : ''), '', 'mei') +
      P.numero(P.num(v), 'empregos formais (RAIS ' + S.ano_rais + ')' + (tam ? ', ' + P.fmt1.format(tam) + ' por empregador' : ''), '', 'setorEmpregos') +
      P.numero(sinal(s12), 'saldo de empregos em 12 meses até ' + rotuloMes(S.caged_periodo[1]), '', 'setorSaldo') +
      P.numero(g.caged && g.caged[2] ? reais(g.caged[2]) : '–', 'salário mediano de admissão (12 meses)', '', 'salarioAdmissao') +
      P.numero(g.cap_med_nm ? reais(g.cap_med_nm) : '–', 'capital social mediano das empresas fora do MEI' + (g.cap_med ? ' (com MEI: ' + reais(g.cap_med) + ')' : ''), '', 'setorCapital') +
      P.numero(milhoes(massa(g)), 'massa salarial mensal dos empregos formais (RAIS ' + S.ano_rais + ')' +
        (massa(g) && S.massa_cidade ? ', ' + P.fmt1.format(100 * massa(g) / S.massa_cidade) + '% da cidade' : ''), '', 'setorMassa');
    document.getElementById('kpis').innerHTML = kP +
      '<div class="kpis-mais"><h3 class="kpis-mais-titulo">Mais indicadores do setor: aberturas, idade, MEI, empregos, capital e massa salarial</h3><div class="kpis">' + kM + '</div></div>';

    if (P.sinais) P.sinais('sinais', 'Em resumo: ' + g.n, [
      cr === null ? null : { pergunta: 'Como variou o número de empresas do setor?', resposta: (cr >= 0 ? '+' : '−') + P.pct(Math.abs(cr)) + ' ao ano no cadastro',
        texto: 'Empresas ativas no cadastro de ' + anos[iIni] + ' a ' + anos[iFim] + ', contando o MEI' + (mei !== null ? ' (' + P.pct(mei) + ' do setor' + (srv >= 1 ? ', ' + P.pct(srv) + ' em atividades de serviço a empresas, estimativa pela CNAE' : '') + ')' : '') + '. A cidade, no mesmo período: ' + P.pct(cidadeCresc) + ' ao ano. É variação do cadastro, não da atividade: pesa a limpeza feita pela Receita e, em setores pequenos, poucas empresas bastam para mudar o número.', tom: 'neutro', info: 'setorCresc' },
      sv3 === null ? null : { pergunta: 'Quantas empresas seguem ativas após 3 anos?', resposta: Math.round(sv3) + ' de cada 100 abertas',
        texto: 'Parcela das empresas abertas que continua ativa no cadastro três anos depois. Média da cidade: ' + Math.round(cidadeSv3) + '. Quem sai por ação da Receita conta como saída, e a Receita pode demorar anos para agir, então é um número aproximado.', tom: 'neutro', info: 'setorSv3' },
      { pergunta: 'Qual o tamanho do setor?', resposta: P.num(at) + ' empresas ativas',
        texto: P.pct(100 * at / totalAtivas) + ' das empresas da cidade' + (v ? ', com ' + P.num(v) + ' empregos formais (RAIS, sem informais).' : '.'), tom: 'neutro', info: 'setorAtivas' },
      s12 === null ? null : { pergunta: 'Qual o saldo de vagas do setor?', resposta: sinal(s12) + ' vagas em 12 meses',
        texto: 'Saldo de empregos com carteira em 12 meses (sem informais nem MEI)' + (g.caged && g.caged[2] ? '. Quem foi contratado agora recebe, na mediana, ' + reais(g.caged[2]) + '.' : '.'), tom: 'neutro', info: 'setorSaldo' }
    ]);

    // Porte das empresas: o setor ao lado da cidade, em % das empresas ativas.
    if (g.portes) {
      var pctPorte = function (arr) { var t = P.soma(arr); return arr.map(function (x) { return t ? Math.round(1000 * x / t) / 10 : null; }); };
      var ps = pctPorte(g.portes), pc = pctPorte(cidade.portes);
      var CORES_PORTE = ['#c9d2e3', '#9a561c', '#4675c1', '#2458ba', '#14213a'];
      P.grafico('g-porte', { type: 'bar', data: { labels: ['Setor', 'Cidade'], datasets: PORTES.map(function (r, i) {
        return { label: r, data: [ps[i], pc[i]], backgroundColor: CORES_PORTE[i] };
      }) }, options: { indexAxis: 'y', plugins: { legend: { position: 'bottom' }, tooltip: { callbacks: { label: function (c) { return c.dataset.label + ': ' + P.fmt1.format(c.raw) + '%'; } } } },
        scales: { x: { stacked: true, max: 100, title: { display: true, text: '% das empresas ativas' } }, y: { stacked: true } } } });
      document.getElementById('nota-porte').textContent = P.num(g.portes[2]) + ' microempresas, ' + P.num(g.portes[3]) + ' de pequeno porte, ' +
        P.num(g.portes[4]) + ' dos demais portes e ' + P.num(g.portes[1]) + ' MEI.';
    }

    // Leitura automática: só descreve, com comparação à cidade.
    var f = [];
    if (cr !== null) {
      var ritmo = function (x) { return (x >= 0 ? 'cresceu ' : 'diminuiu ') + P.fmt1.format(Math.abs(x)) + '% ao ano'; };
      var comparacao = Math.abs(cr - cidadeCresc) < 0.5 ? ', no mesmo ritmo da cidade' :
        (cr >= 0) === (cidadeCresc >= 0) ? (Math.abs(cr) > Math.abs(cidadeCresc) ? ', mais rápido que a cidade (' : ', mais devagar que a cidade (') + P.pct(cidadeCresc) + ' ao ano)' :
          ', enquanto o total de empresas da cidade ' + ritmo(cidadeCresc);
      f.push('Entre ' + anos[iIni] + ' e ' + anos[iFim] + ', o número de empresas do setor ' + ritmo(cr) + comparacao + '.');
    }
    if (sv3 !== null) {
      f.push('De cada 100 empresas que abriram, ' + Math.round(sv3) + ' seguiam ativas três anos depois' +
        (sv3neg !== null ? '; entre as que não abriram como MEI, ' + Math.round(sv3neg) + ' (cidade: ' + Math.round(cidadeSv3Neg) + ')' : '') + '.');
    }
    if (mei !== null && at >= MIN_EMPRESAS) {
      f.push(g.mei === 0 ? 'Não há MEI entre as empresas ativas do setor.' : mei >= 60 ? 'É um setor de pequenos: ' + Math.round(mei) + '% das empresas são MEI.' :
        mei <= 20 ? 'Predominam empresas fora do MEI (' + Math.round(100 - mei) + '%).' :
          Math.round(mei) + '% das empresas são MEI.');
    }
    if (v && g.rais[4]) {
      f.push('Na RAIS ' + S.ano_rais + ', ' + P.num(g.rais[4]) + ' estabelecimentos do setor tinham empregados com carteira, ' + P.num(v) + ' vínculos no total (' +
        P.fmt1.format(tam) + ' por estabelecimento).' + (g.rais[1] > v / 2 ? ' A maior parte está no setor público.' : ''));
    }
    if (g.caged) {
      f.push('Nos 12 meses até ' + rotuloMes(S.caged_periodo[1]) + ', foram ' + P.num(g.caged[0]) + ' admissões e ' + P.num(g.caged[1]) + ' desligamentos (saldo ' + sinal(s12) + ')' +
        (g.caged[2] && S.salario_admissao_cidade ? '; o salário mediano de quem foi contratado foi ' + reais(g.caged[2]) + ' (cidade: ' + reais(S.salario_admissao_cidade) + ').' : '.'));
    }
    var bs = g.bairros.slice(0, 3).map(function (x) { return S.bairros[x[0]] ? S.bairros[x[0]][0] : x[0]; });
    var noTop = g.bairros.slice(0, 3).reduce(function (s, x) { return s + x[1]; }, 0), localizadas = P.soma(g.bairros.map(function (x) { return x[1]; }));
    if (bs.length && localizadas) f.push('Bairros com mais empresas do setor: ' + bs.join(', ') + ' (' + Math.round(100 * noTop / localizadas) + '% das localizadas).');
    document.getElementById('leitura').innerHTML = f.map(function (x) { return '<li>' + P.esc(x) + '</li>'; }).join('');

    // Evolução
    var rotulos = anos.map(function (a, i) { return i === nAnos - 1 ? rotuloMes(S.competencia) : String(a); });
    P.grafico('g-estoque', { type: 'line', data: { labels: rotulos, datasets: [{ label: 'Empresas ativas', data: g.est, borderColor: '#2458ba', backgroundColor: '#e6effe', fill: true, tension: .25 }] },
      options: { plugins: { legend: { display: false } }, scales: { y: P.eixoNumero() } } });
    P.grafico('g-fluxo', { type: 'bar', data: { labels: rotulos, datasets: [
      { label: 'Aberturas', data: g.ab, backgroundColor: '#4675c1' },
      { label: 'Encerramentos declarados', data: g.enc, backgroundColor: '#b83b56' },
      { label: 'Saídas administrativas', data: g.adm, backgroundColor: '#d9a3b0' }] },
      options: { plugins: { legend: { position: 'bottom' } }, scales: { y: P.eixoNumero() } } });

    // Sobrevivência
    var rotH = H.map(function (k) { return k + (k === 1 ? ' ano' : ' anos'); });
    var serie = function (arr) { return H.map(function (k) { var x = sobrev(arr, k); return x === null ? null : Math.round(10 * x) / 10; }); };
    P.grafico('g-sobrev', { type: 'bar', data: { labels: rotH, datasets: [
      { label: 'Abriram fora do MEI', data: serie(g.sv['0']), backgroundColor: '#2458ba' },
      { label: 'Abriram como MEI', data: serie(g.sv['1']), backgroundColor: '#9a561c' },
      { type: 'line', label: 'Cidade (todas)', data: serie(svTotal(cidade)), borderColor: '#14213a', borderDash: [5, 4], pointRadius: 2, fill: false }] },
      options: { plugins: { legend: { position: 'bottom' }, tooltip: { callbacks: { label: function (c) { return c.dataset.label + ': ' + (c.raw === null ? 'poucos casos' : P.fmt1.format(c.raw) + ' de 100'); } } } },
        scales: { y: { beginAtZero: true, max: 100, title: { display: true, text: 'de cada 100' } } } } });

    // Bairros
    var porBairro = {};
    g.bairros.forEach(function (x) { porBairro[x[0]] = x[1]; });
    if (D && window.L) {
      P.mapa('mapa-setor', D.bairros, function (p) {
        var n = porBairro[p.codigo] || 0, pop = populacao[p.codigo];
        return pop ? 1000 * n / pop : null;
      }, function (x) { return P.fmt1.format(x); }, 'Empresas por mil moradores', D.mascara);
    }
    var linhas = g.bairros.map(function (x) { return { c: x[0], n: S.bairros[x[0]] ? S.bairros[x[0]][0] : x[0], v: x[1], pop: populacao[x[0]] }; });
    P.tabela('t-bairros', [
      { t: 'Bairro', v: function (r) { return r.n; }, f: function (x, r) { return '<a href="bairros#' + encodeURIComponent(r.c) + '">' + P.esc(x) + '</a>'; }, esq: true },
      { t: 'Empresas do setor', v: function (r) { return r.v; }, f: P.num },
      { t: '% das empresas do setor com bairro', v: function (r) { return localizadas ? 100 * r.v / localizadas : null; }, f: P.pct },
      { t: 'Por mil moradores', v: function (r) { return r.pop ? 1000 * r.v / r.pop : null; }, f: function (x) { return x === null ? '–' : P.fmt1.format(x); } }
    ], linhas, { i: 1, d: -1 }, 'setor-' + g.c + '-bairros');
  }

  // ------------------------------------------------------------------ tabela de comparação
  var selSecao = document.getElementById('filtro-secao');
  Object.keys(S.secoes).forEach(function (l) {
    if (grupos.some(function (g) { return g.s === l && ativas(g) >= MIN_EMPRESAS; })) {
      selSecao.insertAdjacentHTML('beforeend', '<option value="' + l + '">' + P.esc(S.secoes[l]) + '</option>');
    }
  });
  var colunas = [
    { t: 'Setor', v: function (g) { return g.n; }, f: function (x, g) { return '<a href="#' + g.c + '" data-setor="' + g.c + '">' + P.esc(x) + '</a>'; }, esq: true },
    { t: 'Empresas', v: ativas, f: P.num },
    { t: 'Cresc./ano ' + anos[iIni] + '–' + anos[iFim], v: crescimento, f: function (x) { return x === null ? '–' : (x >= 0 ? '+' : '−') + P.fmt1.format(Math.abs(x)) + '%'; } },
    { t: 'Aberturas/ano', v: aberturasMedias, f: P.num },
    { t: 'Ativas após 3 anos (de 100)', v: function (g) { return sobrev(svTotal(g), 3); }, f: function (x) { return x === null ? '–' : P.fmt.format(Math.round(x)); } },
    { t: '% MEI', v: function (g) { return ativas(g) ? 100 * g.mei / ativas(g) : null; }, f: P.pct },
    { t: 'Empregos (RAIS)', v: vinculos, f: P.num },
    { t: 'Remuneração mediana', v: function (g) { return g.rais ? g.rais[3] || null : null; }, f: reais },
    { t: 'Saldo 12 meses', v: saldo12, f: sinal },
    { t: 'Salário de admissão', v: function (g) { return g.caged ? g.caged[2] || null : null; }, f: reais },
    { t: '% micro e pequenas', v: pctMicroPequena, f: P.pct },
    { t: 'Capital social mediano (fora do MEI)', v: function (g) { return g.cap_med_nm || null; }, f: reais },
    { t: 'Massa salarial mensal (RAIS)', v: massa, f: milhoes }
  ];
  function tabelaSetores() {
    var l = selSecao.value;
    P.tabela('t-setores', colunas, grupos.filter(function (g) { return ativas(g) >= MIN_EMPRESAS && (!l || g.s === l); }), { i: 1, d: -1 }, 'setores-porto-alegre');
  }
  selSecao.addEventListener('change', tabelaSetores);
  document.getElementById('t-setores').addEventListener('click', function (e) {
    var a = e.target.closest('a[data-setor]'); if (!a) return;
    e.preventDefault(); escolher(a.getAttribute('data-setor'), true);
  });
  tabelaSetores();

  document.getElementById('comp').textContent = rotuloMes(S.competencia);
  document.getElementById('ano-rais').textContent = S.ano_rais || '–';
  document.getElementById('gerado').textContent = (D && D.resumo && D.resumo.gerado_em) ? D.resumo.gerado_em.split('-').reverse().join('/') : '–';

  var inicial = location.hash.slice(1);
  escolher(S.grupos[inicial] ? inicial : '561');
  window.addEventListener('hashchange', function () { var c = location.hash.slice(1); if (S.grupos[c]) escolher(c); });
})();
