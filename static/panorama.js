(function () {
  'use strict';
  var T = window.TERRITORIAL, D = window.DADOS, P = window.Painel;
  var anos = T.anos, n = anos.length, ULT = n - 1, COMPLETO = n - 2;   // o último ano vai só até a edição do cadastro
  var I22 = anos.indexOf(2022);
  var SECOES = D.secoes;
  var PORTES = ['Não informado', 'MEI', 'Microempresa', 'Empresa de pequeno porte', 'Demais portes'];
  var MESES_CURTOS = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];
  function rotuloMesCurto(m) { var p = m.split('-'); return MESES_CURTOS[+p[1] - 1] + '/' + p[0].slice(2); }
  function mesEdicao() {
    var m = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];
    var p = T.competencia.split('-');
    return m[+p[1] - 1] + '/' + p[0];
  }
  var rotulosAnos = anos.map(function (a, i) { return i === ULT ? a + '*' : String(a); });
  // Séries novas (tipos de negócio e saídas por motivo) só existem depois da recarga das fontes; até lá, "sem informação".
  var temNovo = T.bairros.some(function (b) { return b.sai_enc && b.sai_enc.length && b.sai_enc[0] !== null; });

  // ------------------------------------------------------------------ bairros e seleção
  var porCodigo = {};
  T.bairros.forEach(function (b) { porCodigo[b.c] = b; });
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
    var r = new Array(n).fill(0), algum = false;
    lista.forEach(function (b) {
      var s = b[chave];
      if (!s) return;
      for (var i = 0; i < n; i++) if (s[i] !== null && s[i] !== undefined) { r[i] += s[i]; algum = true; }
    });
    return algum ? r : new Array(n).fill(null);
  }
  function somarVetor(lista, chave, tam) {
    var r = new Array(tam).fill(0);
    lista.forEach(function (b) { for (var i = 0; i < tam; i++) r[i] += b[chave][i]; });
    return r;
  }
  var SERIES = ['est', 'ab', 'sai', 'sai_enc', 'sai_adm', 'sai_reorg', 'outros'];
  // Junta vários bairros num só conjunto de números.
  function juntar(lista) {
    var secoes = {}, ativas = P.soma(lista.map(function (b) { return b.est[ULT]; }));
    lista.forEach(function (b) { Object.keys(b.secoes).forEach(function (k) { secoes[k] = (secoes[k] || 0) + b.secoes[k]; }); });
    var somaIdade = 0;
    lista.forEach(function (b) { if (b.idade_media !== null) somaIdade += b.idade_media * b.est[ULT]; });
    var o = { n: lista.length, idade: somarVetor(lista, 'idade', 4), portes: somarVetor(lista, 'portes', 5), secoes: secoes,
              idade_media: ativas ? somaIdade / ativas : null };
    SERIES.forEach(function (k) { o[k] = somarSerie(lista, k); });
    return o;
  }
  function pctDe(a, b) { return a === null || a === undefined || !b ? null : 100 * a / b; }
  function metricas(o) {
    var est = o.est;
    return {
      ativas: est[ULT], cresc: est[I22] > 0 ? 100 * (Math.pow(est[COMPLETO] / est[I22], 1 / (COMPLETO - I22)) - 1) : null,
      ab: o.ab[COMPLETO], sai: o.sai[COMPLETO], saldo: o.ab[COMPLETO] - o.sai[COMPLETO],
      enc: o.sai_enc[COMPLETO], adm: o.sai_adm[COMPLETO],
      taxaEnc: pctDe(o.sai_enc[COMPLETO], est[COMPLETO - 1]),
      outros: o.outros[ULT], idade: o.idade_media
    };
  }
  var metBairro = {};
  T.bairros.forEach(function (b) { metBairro[b.c] = metricas(juntar([b])); });

  // Série mensal (aberturas, encerramentos declarados, saídas administrativas) do recorte de bairros; null se a carga ainda não a traz.
  function mensalDoRecorte() {
    var M = T.mensal; if (!M || !M.meses || !M.meses.length) return null;
    if (sel.length === T.bairros.length) return { ab: M.ab, enc: M.sai_enc, adm: M.sai_adm };
    if (!M.bairros) return null;
    var r = { ab: [], enc: [], adm: [] }; M.meses.forEach(function () { r.ab.push(0); r.enc.push(0); r.adm.push(0); });
    sel.forEach(function (b) {
      var x = M.bairros[b.c]; if (!x) return;
      for (var i = 0; i < M.meses.length; i++) { r.ab[i] += x.ab[i]; r.enc[i] += x.sai_enc[i]; r.adm[i] += x.sai_adm[i]; }
    });
    return r;
  }
  function janelaMes(v, fim, tam) { if (fim - tam + 1 < 0) return null; var t = 0; for (var i = fim - tam + 1; i <= fim; i++) t += v[i]; return t; }

  // ------------------------------------------------------------------ cabeçalho: resumo e KPIs
  var sel, agg, met;
  function sinal(v) { return v === null || v === undefined ? '–' : (v >= 0 ? '+' : '−') + P.num(Math.abs(v)); }
  function indicadoresMensais() {
    var ms = mensalDoRecorte(), meses = T.mensal ? T.mensal.meses : [];
    if (!ms) return P.numero('–', 'aberturas nos últimos 12 meses (sem informação nesta carga)') + P.numero('–', 'aberturas frente aos 12 meses anteriores (sem informação nesta carga)');
    var fim = meses.length - 2;   // o mês da edição do cadastro vem incompleto
    var a = janelaMes(ms.ab, fim, 12), ant = janelaMes(ms.ab, fim - 12, 12), v = a !== null && ant ? 100 * (a / ant - 1) : null;
    return P.numero(P.num(a), 'aberturas nos 12 meses até ' + rotuloMesCurto(meses[fim]) + ' (inclui MEI)') +
      P.numero(v === null ? '–' : (v >= 0 ? '+' : '−') + P.pct(Math.abs(v)), 'aberturas frente aos 12 meses anteriores');
  }
  function atualizarResumo() {
    sel = selecionados(); agg = juntar(sel); met = metricas(agg);
    var todos = sel.length === T.bairros.length;
    document.getElementById('resumo-filtro').innerHTML = todos
      ? '<strong>Porto Alegre</strong> · ' + sel.length + ' bairros'
      : '<strong>' + sel.length + ' bairro' + (sel.length > 1 ? 's' : '') + '</strong> · ' + P.esc(sel.slice(0, 6).map(function (b) { return b.n; }).join(', ')) +
        (sel.length > 6 ? ' e mais ' + (sel.length - 6) : '');
    var k = P.numero(P.num(met.ativas), 'empresas ativas (' + mesEdicao() + ')', '', 'empresas') +
      P.numero(P.num(met.ab), 'aberturas em ' + anos[COMPLETO], '', 'aberturasAno') +
      P.numero(P.num(met.enc), 'encerramentos declarados em ' + anos[COMPLETO], '', 'encerramentos') +
      P.numero(P.pct(met.cresc), 'crescimento médio por ano, ' + anos[I22] + ' a ' + anos[COMPLETO], '', 'cresc') +
      '<div class="kpis-mais"><h3 class="kpis-mais-titulo">Mais indicadores: saídas administrativas, idade e ritmo de aberturas</h3><div class="kpis">' + P.numero(P.num(met.adm), 'saídas administrativas em ' + anos[COMPLETO] + ' (baixa de ofício, inaptidão)', '', 'saidasAdm') +
      P.numero(met.idade === null ? '–' : P.fmt1.format(met.idade) + ' anos', 'idade média das empresas', '', 'idadeMedia') + indicadoresMensais() + '</div></div>';
    var topSec = Object.keys(agg.secoes).map(function (k) { return [k, agg.secoes[k]]; }).sort(function (a, b) { return b[1] - a[1]; })[0];
    if (P.sinais) P.sinais('sinais', 'Em resumo: como está o empreendedorismo' + (todos ? ' em Porto Alegre' : ' no recorte escolhido'), [
      { pergunta: 'Quantas empresas abrem e quantas pedem baixa?', resposta: P.num(met.ab) + ' aberturas e ' + P.num(met.enc) + ' baixas pedidas em ' + anos[COMPLETO],
        texto: 'Aberturas incluem MEI. As baixas pedidas pela própria empresa não são o total de saídas: outras ' + P.num(met.adm) + ' saíram do cadastro por ação da Receita (de ofício, inaptidão), em geral anos depois de o negócio parar. As duas contagens não são comparáveis, então não dá para concluir se abrem mais do que fecham.', tom: 'neutro', info: 'aberturasAno' },
      met.cresc === null ? null : { pergunta: 'Como variou o número de empresas no cadastro?', resposta: P.pct(met.cresc) + ' ao ano',
        texto: 'Média anual de ' + anos[I22] + ' a ' + anos[COMPLETO] + ', com ' + P.num(met.ativas) + ' CNPJs ativos de empresas (inclui MEI). É variação do cadastro, não da atividade econômica: empresa parada segue ativa até a Receita agir, e a Receita limpa o cadastro em lotes, o que distorce o resultado conforme o ano escolhido.',
        tom: 'neutro', info: 'cresc' },
      !topSec ? null : { pergunta: 'Em que setor há mais empresas?', resposta: SECOES[topSec[0]] || 'Não informado',
        texto: P.num(topSec[1]) + ' empresas ativas (' + P.pct(100 * topSec[1] / agg.est[ULT]) + ' do total). Condomínios, associações, igrejas, órgãos públicos e holdings ficam fora.', tom: 'neutro' }
    ]);
    document.getElementById('kpis').innerHTML = k;
    document.getElementById('nota-outros').innerHTML = met.outros === null ? '' :
      'Fora desses números: <strong>' + P.num(met.outros) + '</strong> CNPJs ativos de condomínios, associações, igrejas, órgãos públicos e holdings, que não são empresas em atividade no bairro.';
  }

  // ------------------------------------------------------------------ abas
  function legendaBaixo() { return { position: 'bottom' }; }
  function semNovo(id) {
    var el = document.getElementById(id);
    if (el) el.closest('.cartao').querySelector('.g').innerHTML = '<p class="dica">Sem informação nesta carga: aparece depois da próxima atualização do cadastro.</p>';
  }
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
      document.getElementById('aviso-anos').innerHTML = '<strong>Como ler:</strong> uma saída do cadastro não é o dia em que o negócio fechou. ' +
        'O <strong>encerramento declarado</strong> é quando a própria empresa pede a baixa; a <strong>saída administrativa</strong> é a Receita baixando ou declarando inaptas, em lote, empresas que já estavam paradas havia anos, e por isso aparece em picos. ' +
        'As saídas de ' + anos[0] + ' e ' + anos[1] + ' estão subestimadas (a Receita guarda só parte das empresas que fecharam há muito tempo). O ano marcado com * vai até ' + mesEdicao() + '.';
      P.grafico('g-estoque', { type: 'line', data: { labels: rotulosAnos, datasets: [{ label: 'Empresas ativas', data: agg.est, borderColor: '#2458ba', backgroundColor: '#e6effe', fill: true, tension: .25 }] },
        options: { plugins: { legend: { display: false } }, scales: { y: P.eixoNumero() } } });
      var ds = [{ type: 'bar', label: 'Aberturas', data: agg.ab, backgroundColor: '#237d69', stack: 'ab' }];
      if (temNovo) {
        ds.push({ type: 'bar', label: 'Encerramento declarado', data: agg.sai_enc, backgroundColor: '#b83b56', stack: 'sai' });
        ds.push({ type: 'bar', label: 'Saída administrativa', data: agg.sai_adm, backgroundColor: '#e3a3b1', stack: 'sai' });
        ds.push({ type: 'bar', label: 'Reorganização', data: agg.sai_reorg, backgroundColor: '#b9c7da', stack: 'sai' });
      } else {
        ds.push({ type: 'bar', label: 'Saídas do cadastro', data: agg.sai, backgroundColor: '#b83b56', stack: 'sai' });
      }
      P.grafico('g-fluxo', { data: { labels: rotulosAnos, datasets: ds },
        options: { plugins: { legend: legendaBaixo() }, scales: { x: { stacked: true }, y: Object.assign(P.eixoNumero(), { stacked: true }) } } });
      var nat = [], enc = [], cad = [];
      for (var i = 0; i < n; i++) {
        var base = i ? agg.est[i - 1] : 0;
        nat.push(base ? +(100 * agg.ab[i] / base).toFixed(1) : null);
        enc.push(base && temNovo ? +(100 * agg.sai_enc[i] / base).toFixed(1) : null);
        cad.push(i >= I22 && base ? +(100 * agg.sai[i] / base).toFixed(1) : null);
      }
      var tx = [{ label: 'Aberturas (%)', data: nat, borderColor: '#237d69', tension: .25 }];
      if (temNovo) tx.push({ label: 'Encerramentos declarados (%)', data: enc, borderColor: '#b83b56', tension: .25 });
      tx.push({ label: 'Todas as saídas do cadastro (%)', data: cad, borderColor: '#e3a3b1', borderDash: [5, 4], tension: .25 });
      P.grafico('g-taxas', { type: 'line', data: { labels: rotulosAnos, datasets: tx },
        options: { plugins: { legend: legendaBaixo() }, scales: { y: { beginAtZero: true, title: { display: true, text: '% das empresas do ano anterior' } } } } });
      var vr = agg.est.map(function (e, i) { return i && agg.est[i - 1] ? +(100 * (e / agg.est[i - 1] - 1)).toFixed(1) : null; });
      P.grafico('g-variacao', { type: 'bar', data: { labels: rotulosAnos, datasets: [{ label: 'Variação (%)', data: vr, backgroundColor: vr.map(function (v) { return v >= 0 ? '#4675c1' : '#b83b56'; }) }] },
        options: { plugins: { legend: { display: false } }, scales: { y: { title: { display: true, text: '%' } } } } });
      var linhas = anos.map(function (a, i) { return i; });
      P.tabela('t-evolucao', [
        { t: 'Ano', esq: true, v: function (i) { return rotulosAnos[i]; } },
        { t: 'Ativas', v: function (i) { return agg.est[i]; }, f: P.num },
        { t: 'Aberturas', v: function (i) { return agg.ab[i]; }, f: P.num },
        { t: 'Encerramento declarado', v: function (i) { return agg.sai_enc[i]; }, f: P.num },
        { t: 'Saída administrativa', v: function (i) { return agg.sai_adm[i]; }, f: P.num },
        { t: 'Reorganização', v: function (i) { return agg.sai_reorg[i]; }, f: P.num },
        { t: 'Todas as saídas', v: function (i) { return agg.sai[i]; }, f: P.num },
        { t: 'Aberturas (% do ano anterior)', v: function (i) { return i && agg.est[i - 1] ? 100 * agg.ab[i] / agg.est[i - 1] : null; }, f: P.pct },
        { t: 'Variação do estoque', v: function (i) { return i && agg.est[i - 1] ? 100 * (agg.est[i] / agg.est[i - 1] - 1) : null; }, f: P.pct }
      ], linhas, { i: 0, d: -1 });
    },
    mensal: function () {
      var M = T.mensal, meses = M ? M.meses : [];
      var aviso = document.getElementById('aviso-mensal'), resumo = document.getElementById('resumo-mensal');
      var seletorTipo = document.getElementById('mensal-tipo');
      if (!seletorTipo.options.length) {
        var o = document.createElement('option'); o.value = ''; o.textContent = 'Todas as empresas'; seletorTipo.appendChild(o);
        var gs = document.createElement('optgroup'); gs.label = 'Por setor';
        Object.keys(SECOES).forEach(function (k) { var x = document.createElement('option'); x.value = 's:' + k; x.textContent = SECOES[k]; gs.appendChild(x); });
        var gp = document.createElement('optgroup'); gp.label = 'Por porte';
        PORTES.forEach(function (nome, i) { var x = document.createElement('option'); x.value = 'p:' + i; x.textContent = nome; gp.appendChild(x); });
        seletorTipo.append(gs, gp);
      }
      var vazio = function (texto) {
        aviso.innerHTML = texto; aviso.hidden = false; resumo.innerHTML = '';
        ['g-mes-ab', 'g-mes-sai'].forEach(semNovo);
        document.getElementById('t-mensal-emp').innerHTML = '<p class="dica">Sem informação nesta carga.</p>';
      };
      if (!M || !meses.length) return vazio('A série mensal de empresas aparece depois da próxima atualização do cadastro.');
      var tipo = seletorTipo.value, todosBairros = sel.length === T.bairros.length, zero = function () { return new Array(meses.length).fill(0); };
      var serie, quem;
      if (tipo) {
        var fonte = tipo.charAt(0) === 's' ? M.secoes : M.portes, chave = tipo.slice(2);
        if (!fonte) return vazio('O mês a mês por tipo de empresa aparece depois da próxima atualização do cadastro.');
        var f = fonte[chave] || { ab: zero(), sai_enc: zero(), sai_adm: zero() };
        serie = { ab: f.ab, enc: f.sai_enc, adm: f.sai_adm };
        quem = seletorTipo.options[seletorTipo.selectedIndex].text + ', cidade inteira';
        aviso.hidden = todosBairros; if (!todosBairros) aviso.innerHTML = 'O recorte por tipo vale para <strong>Porto Alegre inteira</strong>: o filtro de bairros não se combina com ele. Para ver um bairro, volte para “Todas as empresas”.';
      } else if (!todosBairros) {
        serie = mensalDoRecorte();
        if (!serie) return vazio('O mês a mês por bairro aparece depois da próxima atualização do cadastro.');
        quem = sel.length === 1 ? sel[0].n : sel.length + ' bairros';
        aviso.hidden = true;
      } else {
        serie = { ab: M.ab, enc: M.sai_enc, adm: M.sai_adm }; quem = 'Porto Alegre'; aviso.hidden = true;
      }
      var parcial = meses.length - 1;   // o mês da edição do cadastro vem incompleto
      var janela = janelaMes;
      var rot = function (i) { return rotuloMesCurto(meses[i]) + (i === parcial ? '*' : ''); };
      var ab12 = janela(serie.ab, parcial - 1, 12), ab12ant = janela(serie.ab, parcial - 13, 12), enc12 = janela(serie.enc, parcial - 1, 12);
      var v = ab12 !== null && ab12ant ? 100 * (ab12 / ab12ant - 1) : null;
      resumo.innerHTML = '<div class="kpis">' + P.numero(P.num(ab12), 'aberturas nos 12 meses até ' + rotuloMesCurto(meses[parcial - 1]) + ' · ' + P.esc(quem), '', '') +
        P.numero(P.num(enc12), 'encerramentos declarados nos mesmos 12 meses', '', '') +
        P.numero(v === null ? '–' : (v >= 0 ? '+' : '−') + P.pct(Math.abs(v)), 'aberturas frente aos 12 meses anteriores', '', '') + '</div>';
      var por = +document.getElementById('mensal-periodo').value, ini = por ? Math.max(0, meses.length - por) : 0, idx = [];
      for (var i = ini; i < meses.length; i++) idx.push(i);
      var rotulos = idx.map(rot);
      P.grafico('g-mes-ab', { type: 'bar', data: { labels: rotulos, datasets: [{ label: 'Aberturas', data: idx.map(function (i) { return serie.ab[i]; }),
        backgroundColor: idx.map(function (i) { return i === parcial ? '#a7d3c8' : '#237d69'; }) }] },
        options: { plugins: { legend: { display: false } }, scales: { y: P.eixoNumero() } } });
      P.grafico('g-mes-sai', { type: 'bar', data: { labels: rotulos, datasets: [
        { label: 'Encerramento declarado', data: idx.map(function (i) { return serie.enc[i]; }), backgroundColor: '#b83b56', stack: 'sai' },
        { label: 'Saída administrativa', data: idx.map(function (i) { return serie.adm[i]; }), backgroundColor: '#e3a3b1', stack: 'sai' }] },
        options: { plugins: { legend: legendaBaixo() }, scales: { x: { stacked: true }, y: Object.assign(P.eixoNumero(), { stacked: true }) } } });
      P.tabela('t-mensal-emp', [
        { t: 'Mês', esq: true, v: function (i) { return meses[i]; }, f: function (x) { return rot(meses.indexOf(x)); } },
        { t: 'Aberturas', v: function (i) { return serie.ab[i]; }, f: P.num },
        { t: 'Frente ao mesmo mês do ano anterior', v: function (i) { return i >= 12 && serie.ab[i - 12] ? 100 * (serie.ab[i] / serie.ab[i - 12] - 1) : null; }, f: function (x) { return x === null ? '–' : (x >= 0 ? '+' : '−') + P.pct(Math.abs(x)); } },
        { t: 'Encerramento declarado', v: function (i) { return serie.enc[i]; }, f: P.num },
        { t: 'Saída administrativa', v: function (i) { return serie.adm[i]; }, f: P.num },
        { t: 'Aberturas em 12 meses', v: function (i) { return janela(serie.ab, i, 12); }, f: P.num },
        { t: 'Encerramentos em 12 meses', v: function (i) { return janela(serie.enc, i, 12); }, f: P.num }
      ], idx, { i: 0, d: -1 });
    },
    sobrevivencia: function () {
      var S = T.sobrevivencia;
      if (!S || !S.linhas || !S.linhas.length) {
        ['g-sobrev'].forEach(semNovo);
        document.getElementById('t-sobrev').innerHTML = '<p class="dica">Sem informação nesta carga.</p>';
        return;
      }
      var H = S.horizontes, col = function (k) { return 3 + 2 * H.indexOf(k); };
      function taxa(filtro, k) {
        var nn = 0, v = 0;
        S.linhas.forEach(function (l) { if (filtro(l)) { nn += l[col(k)]; v += l[col(k) + 1]; } });
        return nn >= 30 ? 100 * v / nn : null;
      }
      var coortes = [];
      S.linhas.forEach(function (l) { if (coortes.indexOf(l[0]) < 0) coortes.push(l[0]); });
      coortes.sort();
      var cores = ['#2458ba', '#237d69', '#9a561c', '#b83b56'];
      P.grafico('g-sobrev', { type: 'bar', data: { labels: coortes.map(String), datasets: H.map(function (k, j) {
        return { label: 'ativas após ' + k + (k > 1 ? ' anos' : ' ano'), data: coortes.map(function (c) { var t = taxa(function (l) { return l[0] === c; }, k); return t === null ? null : +t.toFixed(1); }), backgroundColor: cores[j] };
      }) }, options: { plugins: { legend: legendaBaixo() }, scales: { y: { beginAtZero: true, max: 100, title: { display: true, text: '% das empresas abertas no ano' } } } } });
      var secoes = Object.keys(SECOES).filter(function (s) { return taxa(function (l) { return l[1] === s; }, H[0]) !== null; });
      P.tabela('t-sobrev', [{ t: 'Setor', esq: true, v: function (s) { return SECOES[s]; } }].concat(H.map(function (k) {
        return { t: 'Ativas após ' + k + (k > 1 ? ' anos' : ' ano'), v: function (s) { return taxa(function (l) { return l[1] === s; }, k); }, f: P.pct };
      })).concat([{ t: 'Empresas acompanhadas', v: function (s) { var nn = 0; S.linhas.forEach(function (l) { if (l[1] === s) nn += l[3]; }); return nn; }, f: P.num }]),
      secoes, { i: 1, d: -1 });
    },
    detalhe: function () {
      P.tabela('t-bairros', [
        { t: 'Bairro', esq: true, v: function (b) { return b.n; } },
        { t: 'Empresas ativas', v: function (b) { return b.est[ULT]; }, f: P.num },
        { t: 'Cresc. ao ano desde ' + anos[I22], v: function (b) { return metBairro[b.c].cresc; }, f: P.pct },
        { t: 'Aberturas ' + anos[COMPLETO], v: function (b) { return b.ab[COMPLETO]; }, f: P.num },
        { t: 'Encerramentos declarados ' + anos[COMPLETO], v: function (b) { return metBairro[b.c].enc; }, f: P.num },
        { t: 'Encerramentos (% das empresas)', v: function (b) { return metBairro[b.c].taxaEnc; }, f: P.pct },
        { t: 'Idade média', v: function (b) { return b.idade_media; }, f: function (v) { return v === null ? '–' : P.fmt1.format(v); } },
        { t: 'Outros CNPJs (condomínios, entidades)', v: function (b) { return metBairro[b.c].outros; }, f: P.num }
      ], sel, { i: 1, d: -1 });
      var maiores = sel.slice().sort(function (a, b) { return b.est[ULT] - a.est[ULT]; });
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
        cresc: { r: 'Crescimento médio por ano desde ' + anos[I22], v: function (c) { return metBairro[c].cresc; }, f: P.pct },
        taxaEnc: { r: 'Encerramentos declarados (% das empresas)', v: function (c) { return metBairro[c].taxaEnc; }, f: P.pct },
        idade: { r: 'Idade média das empresas (anos)', v: function (c) { return metBairro[c].idade; }, f: P.fmt1.format.bind(P.fmt1) }
      };
      var s = document.getElementById('mapa-ind');
      if (!s.options.length) Object.keys(inds).forEach(function (k) { var o = document.createElement('option'); o.value = k; o.textContent = inds[k].r; s.appendChild(o); });
      var d = inds[s.value];
      P.mapa('mapa-pan', D.bairros, function (p) { return porCodigo[p.codigo] && porCodigo[p.codigo].est[ULT] >= 30 ? d.v(p.codigo) : null; }, d.f, d.r, D.mascara);
    }
  };
  document.getElementById('mapa-ind').addEventListener('change', function () { desenho.mapas(); });
  ['mensal-tipo', 'mensal-periodo'].forEach(function (id) { document.getElementById(id).addEventListener('change', function () { desenho.mensal(); }); });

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
