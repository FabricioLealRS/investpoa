(function () {
  'use strict';
  var E = window.EMPREGO, T = window.TERRITORIAL, D = window.DADOS, P = window.Painel;
  var ULT = T.anos.length - 1;
  var legenda = { position: 'bottom' };
  var nomesMes = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];
  function rotuloMes(m) { var p = m.split('-'); return nomesMes[+p[1] - 1] + '/' + p[0].slice(2); }

  var cnpj = {}, pop = {}, renda = {}, nomes = {};
  T.bairros.forEach(function (b) { cnpj[b.c] = b.est[ULT]; nomes[b.c] = b.n; });
  D.bairros.features.forEach(function (f) { pop[f.properties.codigo] = f.properties.populacao; renda[f.properties.codigo] = f.properties.renda_media; });
  var linhasBairro = Object.keys(E.bairros).map(function (c) {
    var b = E.bairros[c];
    return { c: c, n: nomes[c] || c, v: b.vinculos, e: b.estabelecimentos, m: b.media, p: b.privados === undefined ? null : b.privados,
             pop: pop[c] || null, epm: pop[c] >= 500 ? 100 * b.vinculos / pop[c] : null };
  });

  document.querySelectorAll('.ano-rais').forEach(function (el) { el.textContent = E.ano_rais; });
  document.getElementById('gerado').textContent = E.gerado_em;

  // ------------------------------------------------------------------ números principais
  var R = E.remuneracao.resumo, RP = E.remuneracao.resumo_privado, meses = E.caged.meses, ult12 = meses.slice(-12);
  var empregadores = E.empregadores || null;
  var adm12 = P.soma(ult12.map(function (m) { return m[1]; })), des12 = P.soma(ult12.map(function (m) { return m[2]; }));
  var totalCnpj = P.soma(T.bairros.map(function (b) { return b.est[ULT]; }));
  var MASSA = E.massa_salarial || { secoes: {}, bairros: {} };
  function milhoes(v) { return v === null || v === undefined ? '–' : v >= 1e9 ? 'R$ ' + P.fmt1.format(v / 1e9) + ' bi' : 'R$ ' + P.fmt1.format(v / 1e6) + ' mi'; }
  // Grandes grupos da CBO 2002 (primeiro dígito do código da ocupação).
  var CBO_GG = { '0': 'Forças armadas, policiais e bombeiros militares', '1': 'Dirigentes e gerentes', '2': 'Profissionais das ciências e das artes',
    '3': 'Técnicos de nível médio', '4': 'Trabalhadores de serviços administrativos', '5': 'Trabalhadores dos serviços e vendedores do comércio',
    '6': 'Trabalhadores agropecuários, florestais e da pesca', '7': 'Trabalhadores da produção industrial (sistemas discretos)',
    '8': 'Trabalhadores da produção industrial (sistemas contínuos)', '9': 'Trabalhadores de reparação e manutenção' };
  function cboFmt(c) { return c.length === 6 ? c.slice(0, 4) + '-' + c.slice(4) : c; }
  var Rk = RP || R;  // números do setor privado quando houver: a administração pública distorce média e desigualdade
  var sufixo = RP ? ' no setor privado' : '';
  var fRais = ' (RAIS ' + E.ano_rais + ')', fCaged = ' (CAGED, até ' + rotuloMes(meses[meses.length - 1][0]) + ')';
  var kpisPrincipais = P.numero(P.num(E.vinculos_ativos), 'vínculos formais ativos (RAIS ' + E.ano_rais + ', foto de 31/12)', '', 'vinculos') +
    P.numero(P.reais.format(Rk.p50), 'remuneração mediana' + sufixo + ' (metade ganha menos)' + fRais, '', 'remMediana') +
    P.numero((adm12 - des12 >= 0 ? '+' : '−') + P.num(Math.abs(adm12 - des12)), 'saldo de empregos nos últimos 12 meses' + fCaged + ': ' + P.num(adm12) + ' admissões, ' + P.num(des12) + ' desligamentos', '', 'saldo12') +
    (E.salario_admissao && E.salario_admissao.cidade ? P.numero(P.reais.format(E.salario_admissao.cidade), 'salário mediano de quem foi contratado com carteira nos últimos 12 meses' + fCaged, '', 'salarioAdmissao') : '');
  var kpisMais = (E.vinculos_publicos ? P.numero(P.pct(100 * E.vinculos_publicos / E.vinculos_ativos), 'dos vínculos na administração pública' + fRais, '', 'vinculosPublicos') : '') +
    P.numero(P.num(empregadores || E.estabelecimentos), empregadores ? 'empregadores (estabelecimentos com empregados)' + fRais : 'estabelecimentos na RAIS ' + E.ano_rais, '', 'empregadores') +
    P.numero(P.reais.format(Rk.media), 'remuneração média' + sufixo + fRais, '', 'remMediaCidade') +
    P.numero(P.fmt2.format(Rk.gini), 'índice de Gini da remuneração' + sufixo + fRais, '', 'gini') +
    P.numero(P.fmt1.format(Rk.razao_p90_p10) + '×', 'quanto ganham os 10% do topo frente aos 10% da base' + sufixo + fRais, '', 'p90p10') +
    (E.massa ? P.numero(milhoes(E.massa), 'massa salarial mensal dos empregos formais (RAIS ' + E.ano_rais + ')', '', 'massa') : '');
  document.getElementById('kpis').innerHTML = kpisPrincipais +
    '<div class="kpis-mais"><h3 class="kpis-mais-titulo">Mais indicadores: desigualdade, administração pública e massa salarial</h3><div class="kpis">' + kpisMais + '</div></div>';

  var cs0 = E.caged.setores_12m.map(function (x) { return [x[1], x[2] - x[3]]; }).sort(function (a, b) { return b[1] - a[1]; });
  var sa = E.salario_admissao && E.salario_admissao.cidade;
  if (P.sinais) P.sinais('sinais', 'Em resumo: o mercado de trabalho de Porto Alegre', [
    { pergunta: 'Quanto paga o mercado?', resposta: P.reais.format(Rk.p50) + ' por mês, na mediana',
      texto: 'Metade dos empregos com carteira' + sufixo + ' paga menos que isso (RAIS ' + E.ano_rais + ', foto de 31/12; sem informais).' + (sa ? ' Quem foi contratado agora com carteira (CAGED) recebe, na mediana, ' + P.reais.format(sa) + ', menos que o de quem já está empregado: o salário de entrada é o mais baixo.' : ''), tom: 'neutro', info: 'remMediana' },
    { pergunta: 'Qual o saldo de vagas com carteira?', resposta: (adm12 - des12 >= 0 ? '+' : '−') + P.num(Math.abs(adm12 - des12)) + ' vagas em 12 meses',
      texto: P.num(adm12) + ' admissões contra ' + P.num(des12) + ' desligamentos nos últimos 12 meses (CAGED, movimento mensal). É saldo de movimentações, não o total de empregos. Não mede informais, conta própria nem MEI.', tom: 'neutro', info: 'saldo12' },
    cs0.length < 2 ? null : { pergunta: 'Quem mais abre vagas?', resposta: cs0[0][0],
      texto: 'Saldo de ' + (cs0[0][1] >= 0 ? '+' : '−') + P.num(Math.abs(cs0[0][1])) + ' vagas em 12 meses. Quem mais cortou: ' + cs0[cs0.length - 1][0].toLowerCase() + '.', tom: 'neutro' },
    !E.vinculos_publicos ? null : { pergunta: 'Qual a parte da administração pública?', resposta: P.pct(100 * E.vinculos_publicos / E.vinculos_ativos) + ' dos vínculos',
      texto: 'Estão nos totais de empregos. Nas medidas de remuneração, a página mostra também os números só do setor privado.', tom: 'neutro', info: 'vinculosPublicos' }
  ]);

  function pares(lista) { return { labels: lista.map(function (x) { return x[0]; }), data: lista.map(function (x) { return x[1]; }) }; }
  function barraH(id, lista, cor, titulo) {
    var p = pares(lista);
    P.grafico(id, { type: 'bar', data: { labels: p.labels, datasets: [{ label: titulo, data: p.data, backgroundColor: cor }] },
      options: { indexAxis: 'y', plugins: { legend: { display: false } }, scales: { x: P.eixoNumero() } } });
  }
  function pct(lista) { var t = P.soma(lista.map(function (x) { return x[1]; })); return lista.map(function (x) { return [x[0], +(100 * x[1] / t).toFixed(1)]; }); }

  // ------------------------------------------------------------------ abas
  var desenho = {
    geral: function () {
      P.grafico('g-caged', { type: 'bar', data: { labels: meses.map(function (m) { return rotuloMes(m[0]); }), datasets: [
        { label: 'Admissões', data: meses.map(function (m) { return m[1]; }), backgroundColor: '#237d69' },
        { label: 'Desligamentos', data: meses.map(function (m) { return m[2]; }), backgroundColor: '#b83b56' }] },
        options: { plugins: { legend: legenda }, scales: { y: P.eixoNumero() } } });
      var saldo = meses.map(function (m) { return m[1] - m[2]; });
      P.grafico('g-saldo', { type: 'bar', data: { labels: meses.map(function (m) { return rotuloMes(m[0]); }), datasets: [{ label: 'Saldo', data: saldo, backgroundColor: saldo.map(function (v) { return v >= 0 ? '#4675c1' : '#b83b56'; }) }] },
        options: { plugins: { legend: { display: false } }, scales: { y: { title: { display: true, text: 'empregos' } } } } });
      P.tabela('t-caged', [
        { t: 'Mês', esq: true, v: function (m) { return m[0]; }, f: function (v) { return rotuloMes(v); } },
        { t: 'Admissões', v: function (m) { return m[1]; }, f: P.num },
        { t: 'Desligamentos', v: function (m) { return m[2]; }, f: P.num },
        { t: 'Saldo', v: function (m) { return m[1] - m[2]; }, f: function (v) { return (v >= 0 ? '+' : '−') + P.num(Math.abs(v)); } }
      ], meses, { i: 0, d: -1 });
      var O = E.ocupacoes;
      if (O && O.ocupacoes && O.ocupacoes.length) {
        document.getElementById('periodo-ocupacoes').textContent = rotuloMes(O.inicio) + ' a ' + rotuloMes(O.fim);
        P.tabela('t-ocupacoes', [
          { t: 'Ocupação (CBO 2002)', esq: true, v: function (x) { var n = O.nomes && O.nomes[x[0]]; return n ? n + ' (' + cboFmt(x[0]) + ')' : cboFmt(x[0]); } },
          { t: 'Grande grupo da CBO', esq: true, v: function (x) { return CBO_GG[x[0][0]] || '–'; } },
          { t: 'Admissões', v: function (x) { return x[1]; }, f: P.num },
          { t: 'Desligamentos', v: function (x) { return x[2]; }, f: P.num },
          { t: 'Saldo', v: function (x) { return x[1] - x[2]; }, f: function (v) { return (v >= 0 ? '+' : '−') + P.num(Math.abs(v)); } },
          { t: 'Salário mediano de admissão', v: function (x) { return x[3]; }, f: function (v) { return v === null || v === undefined ? '–' : P.reais.format(v); } }
        ], O.ocupacoes, { i: 2, d: -1 }, 'emprego-ocupacoes-12-meses');
      } else {
        document.getElementById('bloco-ocupacoes').hidden = true;
      }
    },
    bairros: function () {
      var top = linhasBairro.slice().sort(function (a, b) { return b.v - a.v; }).slice(0, 20);
      barraH('g-bairros', top.map(function (b) { return [b.n, b.v]; }), '#2458ba', 'Vínculos');
      var polos = linhasBairro.filter(function (b) { return b.epm !== null; }).sort(function (a, b) { return b.epm - a.epm; }).slice(0, 20);
      barraH('g-polos', polos.map(function (b) { return [b.n, +b.epm.toFixed(1)]; }), '#237d69', 'Empregos por 100 moradores');
      var rem = linhasBairro.filter(function (b) { return b.m && b.v >= 1000; }).sort(function (a, b) { return b.m - a.m; }).slice(0, 20);
      barraH('g-rembairro', rem.map(function (b) { return [b.n, b.m]; }), '#9a561c', 'Remuneração esperada (R$)');
      P.mapa('mapa-polos', D.bairros, function (p) { var b = E.bairros[p.codigo]; return b && p.populacao >= 500 ? 100 * b.vinculos / p.populacao : null; },
        function (v) { return P.fmt1.format(v); }, 'Empregos formais por 100 moradores', D.mascara);
      P.tabela('t-bairros', [
        { t: 'Bairro', esq: true, v: function (b) { return b.n; } },
        { t: 'Vínculos', v: function (b) { return b.v; }, f: P.num },
        { t: 'Estabelecimentos', v: function (b) { return b.e; }, f: P.num },
        { t: 'Vínculos por estabelecimento', v: function (b) { return b.e ? b.v / b.e : null; }, f: function (v) { return v === null ? '–' : P.fmt1.format(v); } },
        { t: 'Empregos por 100 moradores', v: function (b) { return b.epm; }, f: function (v) { return v === null ? '–' : P.fmt1.format(v); } },
        { t: '% fora da administração pública', v: function (b) { return b.p === null ? null : 100 * b.p / b.v; }, f: P.pct },
        { t: 'Remuneração esperada', v: function (b) { return b.m || null; }, f: function (v) { return v === null ? '–' : P.reais.format(v); } },
        { t: 'Empresas ativas (CNPJ)', v: function (b) { return cnpj[b.c] || null; }, f: P.num },
        { t: 'Vínculos por empresa ativa', v: function (b) { return cnpj[b.c] ? b.v / cnpj[b.c] : null; }, f: function (v) { return v === null ? '–' : P.fmt1.format(v); } }
      ], linhasBairro, { i: 1, d: -1 });
      // Massa salarial estimada por bairro, por seção da CNAE (mesmo modelo da remuneração esperada).
      var nomeSecao = {}; E.vinculos_setor.forEach(function (x) { nomeSecao[x[0]] = x[1]; });
      var mb = Object.keys(MASSA.bairros).map(function (c) {
        var s = MASSA.bairros[c], ks = Object.keys(s).sort(function (a, b) { return s[b] - s[a]; }), t = P.soma(ks.map(function (k) { return s[k]; }));
        return { c: c, n: nomes[c] || c, t: t, s1: ks[0], p1: t ? 100 * s[ks[0]] / t : null, v: E.bairros[c] ? E.bairros[c].vinculos : null };
      });
      var totalMb = P.soma(mb.map(function (r) { return r.t; }));
      if (mb.length) {
        P.tabela('t-massabairro', [
          { t: 'Bairro', esq: true, v: function (r) { return r.n; } },
          { t: 'Massa salarial mensal estimada', v: function (r) { return r.t; }, f: milhoes },
          { t: '% da massa localizada em bairros', v: function (r) { return totalMb ? 100 * r.t / totalMb : null; }, f: P.pct },
          { t: 'Seção com a maior massa', esq: true, v: function (r) { return nomeSecao[r.s1] || r.s1; } },
          { t: '% da massa do bairro nessa seção', v: function (r) { return r.p1; }, f: P.pct }
        ], mb, { i: 1, d: -1 }, 'emprego-massa-salarial-bairros');
      } else {
        document.getElementById('bloco-massabairro').hidden = true;
      }
    },
    perfil: function () {
      var pf = E.perfil;
      P.grafico('g-sexo', { type: 'doughnut', data: { labels: pf.sexo.map(function (x) { return x[0]; }), datasets: [{ data: pf.sexo.map(function (x) { return x[1]; }), backgroundColor: ['#2458ba', '#9a561c'] }] }, options: { plugins: { legend: legenda } } });
      var fe = pf.faixa_etaria.filter(function (x) { return x[1] > 0; });
      P.grafico('g-idade', { type: 'bar', data: { labels: fe.map(function (x) { return x[0]; }), datasets: [{ label: '% dos vínculos', data: pct(fe).map(function (x) { return x[1]; }), backgroundColor: '#4675c1' }] },
        options: { plugins: { legend: { display: false } }, scales: { y: { title: { display: true, text: '% dos vínculos' } } } } });
      var es = pf.escolaridade.filter(function (x) { return x[1] > 0; });
      P.grafico('g-escolaridade', { type: 'bar', data: { labels: es.map(function (x) { return x[0]; }), datasets: [{ label: '% dos vínculos', data: pct(es).map(function (x) { return x[1]; }), backgroundColor: '#2458ba' }] },
        options: { indexAxis: 'y', plugins: { legend: { display: false } }, scales: { x: { title: { display: true, text: '% dos vínculos' } } } } });
      P.grafico('g-tempo', { type: 'bar', data: { labels: pf.tempo_emprego.map(function (x) { return x[0]; }), datasets: [{ label: '% dos vínculos', data: pct(pf.tempo_emprego).map(function (x) { return x[1]; }), backgroundColor: '#344b87' }] },
        options: { plugins: { legend: { display: false } }, scales: { y: { title: { display: true, text: '% dos vínculos' } } } } });
    },
    remuneracao: function () {
      var rm = E.remuneracao;
      P.grafico('g-faixas', { type: 'bar', data: { labels: rm.faixas_sm.map(function (x) { return x[0]; }), datasets: [{ label: '% dos vínculos', data: pct(rm.faixas_sm).map(function (x) { return x[1]; }), backgroundColor: '#2458ba' }] },
        options: { plugins: { legend: { display: false } }, scales: { y: { title: { display: true, text: '% dos vínculos' } } } } });
      P.grafico('g-remsexo', { type: 'bar', data: { labels: rm.por_sexo.map(function (x) { return x[0]; }), datasets: [
        { label: 'Média', data: rm.por_sexo.map(function (x) { return x[1]; }), backgroundColor: '#2458ba' },
        { label: 'Mediana', data: rm.por_sexo.map(function (x) { return x[2]; }), backgroundColor: '#9a561c' }] },
        options: { plugins: { legend: legenda }, scales: { y: P.eixoNumero('R$') } } });
      P.grafico('g-remtempo', { type: 'line', data: { labels: rm.por_tempo.map(function (x) { return x[0]; }), datasets: [{ label: 'Remuneração média (R$)', data: rm.por_tempo.map(function (x) { return x[1]; }), borderColor: '#344b87', tension: .25 }] },
        options: { plugins: { legend: { display: false } }, scales: { y: P.eixoNumero('R$') } } });
      var linhasComp = [['Todos os vínculos', R]];
      if (RP) linhasComp.push(['Sem a administração pública', RP]);
      P.tabela('t-remcomp', [
        { t: 'Recorte', esq: true, v: function (x) { return x[0]; } },
        { t: 'Mediana', v: function (x) { return x[1].p50; }, f: function (v) { return P.reais.format(v); } },
        { t: 'Média', v: function (x) { return x[1].media; }, f: function (v) { return P.reais.format(v); } },
        { t: '10% que menos ganham (até)', v: function (x) { return x[1].p10; }, f: function (v) { return P.reais.format(v); } },
        { t: '10% que mais ganham (a partir de)', v: function (x) { return x[1].p90; }, f: function (v) { return P.reais.format(v); } },
        { t: 'Gini', v: function (x) { return x[1].gini; }, f: function (v) { return v === null || v === undefined ? '–' : P.fmt2.format(v); } }
      ], linhasComp, { i: 0, d: 1 });
      var st = rm.por_setor.slice().sort(function (a, b) { return b[3] - a[3]; });
      barraH('g-remsetor', st.map(function (x) { return [x[1], x[3]]; }), '#9a561c', 'Remuneração média (R$)');
      P.tabela('t-remsetor', [
        { t: 'Setor', esq: true, v: function (x) { return x[1]; } },
        { t: 'Vínculos com remuneração', v: function (x) { return x[2]; }, f: P.num },
        { t: 'Média', v: function (x) { return x[3]; }, f: function (v) { return P.reais.format(v); } },
        { t: 'Mediana', v: function (x) { return x[4]; }, f: function (v) { return P.reais.format(v); } }
      ], rm.por_setor, { i: 3, d: -1 });
    },
    setores: function () {
      var vs = E.vinculos_setor.slice().sort(function (a, b) { return b[2] - a[2]; });
      barraH('g-vinsetor', vs.map(function (x) { return [x[1], x[2]]; }), '#2458ba', 'Vínculos');
      var cs = E.caged.setores_12m.map(function (x) { return [x[1], x[2] - x[3]]; }).sort(function (a, b) { return b[1] - a[1]; });
      P.grafico('g-cagedsetor', { type: 'bar', data: { labels: cs.map(function (x) { return x[0]; }), datasets: [{ label: 'Saldo em 12 meses', data: cs.map(function (x) { return x[1]; }), backgroundColor: cs.map(function (x) { return x[1] >= 0 ? '#4675c1' : '#b83b56'; }) }] },
        options: { indexAxis: 'y', plugins: { legend: { display: false } }, scales: { x: { title: { display: true, text: 'empregos' } } } } });
      var cag = {}; E.caged.setores_12m.forEach(function (x) { cag[x[0]] = x; });
      var rem = {}; E.remuneracao.por_setor.forEach(function (x) { rem[x[0]] = x; });
      P.tabela('t-setores', [
        { t: 'Setor', esq: true, v: function (x) { return x[1]; } },
        { t: 'Vínculos', v: function (x) { return x[2]; }, f: P.num },
        { t: '% do total', v: function (x) { return 100 * x[2] / E.vinculos_ativos; }, f: P.pct },
        { t: 'Admissões 12 meses', v: function (x) { return cag[x[0]] ? cag[x[0]][2] : null; }, f: P.num },
        { t: 'Desligamentos 12 meses', v: function (x) { return cag[x[0]] ? cag[x[0]][3] : null; }, f: P.num },
        { t: 'Saldo 12 meses', v: function (x) { return cag[x[0]] ? cag[x[0]][2] - cag[x[0]][3] : null; }, f: function (v) { return v === null ? '–' : (v >= 0 ? '+' : '−') + P.num(Math.abs(v)); } },
        { t: 'Remuneração média', v: function (x) { return rem[x[0]] ? rem[x[0]][3] : null; }, f: function (v) { return v === null ? '–' : P.reais.format(v); } },
        { t: 'Salário de admissão (mediana, 12 meses)', v: function (x) { var sa = E.salario_admissao && E.salario_admissao.secoes; return sa && sa[x[0]] ? sa[x[0]] : null; }, f: function (v) { return v === null ? '–' : P.reais.format(v); } }
      ], E.vinculos_setor, { i: 1, d: -1 });
      var ms = E.vinculos_setor.filter(function (x) { return MASSA.secoes[x[0]]; }).map(function (x) { return [x[1], +(MASSA.secoes[x[0]] / 1e6).toFixed(1)]; })
        .sort(function (a, b) { return b[1] - a[1]; });
      if (ms.length) barraH('g-massasetor', ms, '#237d69', 'R$ milhões por mês');
      else document.getElementById('bloco-massasetor').hidden = true;
    },
    cruzamento: function () {
      var a = linhasBairro.filter(function (b) { return cnpj[b.c] > 0 && b.v > 0; });
      var r1 = P.pearson(a.map(function (b) { return Math.log(cnpj[b.c]); }), a.map(function (b) { return Math.log(b.v); }));
      var r1b = P.pearson(a.map(function (b) { return cnpj[b.c]; }), a.map(function (b) { return b.v; }));
      var c = linhasBairro.filter(function (b) { return b.m && renda[b.c] && b.v >= 1000; });
      var r2 = P.pearson(c.map(function (b) { return renda[b.c]; }), c.map(function (b) { return b.m; }));
      var estRais = empregadores || E.estabelecimentos;
      document.getElementById('kpis-cruz').innerHTML =
        P.numero(P.num(totalCnpj), 'empresas ativas no cadastro de CNPJ', '', 'empresas') +
        P.numero(P.num(estRais), empregadores ? 'empregadores na RAIS (estabelecimentos com empregados)' : 'estabelecimentos na RAIS', '', 'empregadores') +
        P.numero(P.pct(100 * Math.max(0, totalCnpj - estRais) / totalCnpj), 'das empresas sem empregado declarado (ordem de grandeza)', '', 'semEmpregado') +
        P.numero(r1b === null ? '–' : P.fmt2.format(r1b), 'correlação entre empresas e empregos formais (' + a.length + ' bairros)', '', 'correlacao') +
        P.numero(r2 === null ? '–' : P.fmt2.format(r2), 'correlação entre renda dos moradores e remuneração dos empregos (' + c.length + ' bairros)', '', 'correlacao');
      function disp(id, pts, tx, ty, log, rx, ry) {
        var esc = { x: { title: { display: true, text: tx } }, y: { title: { display: true, text: ty } } };
        if (log) { esc.x.type = 'logarithmic'; esc.y.type = 'logarithmic'; }
        P.grafico(id, { type: 'scatter', data: { datasets: [{ data: pts, backgroundColor: 'rgba(0,109,128,.65)', pointRadius: 5 }] },
          options: { plugins: { legend: { display: false }, tooltip: { callbacks: { label: function (q) { return q.raw.n + ': ' + rx(q.raw.x) + ' e ' + ry(q.raw.y); } } } }, scales: esc } });
      }
      disp('g-cruz1', a.map(function (b) { return { x: cnpj[b.c], y: b.v, n: b.n }; }), 'Empresas ativas (CNPJ)', 'Vínculos formais (RAIS)', true, P.num, P.num);
      disp('g-cruz2', c.map(function (b) { return { x: renda[b.c], y: b.m, n: b.n }; }), 'Renda média do responsável (R$, Censo 2022)', 'Remuneração esperada dos empregos (R$)', false,
        function (v) { return P.reais.format(v); }, function (v) { return P.reais.format(v); });
    }
  };
  P.abas(desenho, 'geral');
  P.sobre();
})();
