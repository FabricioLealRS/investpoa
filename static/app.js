(function () {
  'use strict';
  var D = window.DADOS, T = window.TERRITORIAL, E = window.EMPREGO;
  var dadosIss = document.getElementById('dados-iss-mapa');
  var iss = dadosIss ? JSON.parse(dadosIss.textContent) : null;
  var filtroIss = document.getElementById('filtro-iss');
  var seletorIss = document.getElementById('servico-iss');
  var gruposIss = new Map(iss ? iss.servicos.map(function (g) { return [g.codigo, g]; }) : []);
  var R = D.resumo;
  var fmt = new Intl.NumberFormat('pt-BR');
  var fmt1 = new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 1 });
  var reais = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL', maximumFractionDigits: 0 });
  var ESCALA_COR = ['#e6effe', '#c6d8f5', '#8daee6', '#4e78c0', '#204f9d'];
  var COR_SELECAO = '#9c4e21';

  function esc(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function codigoFmt(c) { return c.length === 7 ? c.slice(0, 4) + '-' + c[4] + '/' + c.slice(5) : c; }
  function nomeCnae(c) { return D.cnaes[c] || 'Atividade ' + codigoFmt(c); }
  function competenciaTexto(c) {
    var p = (c || '').split('-');
    var meses = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro'];
    return p.length === 2 ? meses[+p[1] - 1] + ' de ' + p[0] : c;
  }

  // ------------------------------------------------------------------ dados de empresas (CNPJ) e de emprego (RAIS) por bairro
  var N = T.anos.length, ULT = N - 1, COMPLETO = N - 2, I22 = T.anos.indexOf(2022);
  var terr = {};
  T.bairros.forEach(function (b) { terr[b.c] = b; });
  function soma(a) { return a.reduce(function (s, x) { return s + (x || 0); }, 0); }
  function pctDe(parte, todo) { return todo ? 100 * parte / todo : null; }
  // Medidas de empresas de um bairro (ou de toda a cidade, somando os bairros).
  // Séries novas (tipos de negócio, saídas por motivo) existem só depois da recarga do cadastro; antes disso, null = sem informação.
  function valorNovo(b, chave, i) { return b[chave] && b[chave][i] !== null && b[chave][i] !== undefined ? b[chave][i] : null; }
  function medidasEmpresas(lista) {
    var est = new Array(N).fill(0), ab = new Array(N).fill(0), sai = new Array(N).fill(0);
    var sn = 0, enc = null, idade = [0, 0, 0, 0];
    lista.forEach(function (b) {
      for (var i = 0; i < N; i++) { est[i] += b.est[i]; ab[i] += b.ab[i]; sai[i] += b.sai[i]; }
      sn += b.sn[ULT];
      var e = valorNovo(b, 'sai_enc', COMPLETO); if (e !== null) enc = (enc || 0) + e;
      for (var k = 0; k < 4; k++) idade[k] += b.idade[k];
    });
    return {
      simples: pctDe(sn, est[ULT]), idade: idade,
      cresc: est[I22] > 0 ? 100 * (Math.pow(est[COMPLETO] / est[I22], 1 / (COMPLETO - I22)) - 1) : null,
      saldo: ab[COMPLETO] - sai[COMPLETO], ab: ab[COMPLETO], sai: sai[COMPLETO],
      encerramentos: enc, taxaEnc: enc === null || !est[COMPLETO - 1] ? null : 100 * enc / est[COMPLETO - 1]
    };
  }
  var cidadeEmp = medidasEmpresas(T.bairros);
  var popCidade = R.populacao || soma(D.bairros.features.map(function (f) { return f.properties.populacao; }));
  var vinculosCidade = E ? soma(Object.keys(E.bairros).map(function (c) { return E.bairros[c].vinculos; })) : 0;
  var popComEmprego = E ? soma(D.bairros.features.filter(function (f) { return E.bairros[f.properties.codigo]; }).map(function (f) { return f.properties.populacao; })) : 0;
  function medidasTrabalho(codigo) { return (E && E.bairros[codigo]) || null; }
  var ROTULO_IDADE = ['Menos de 2 anos', '2 a 5 anos', '5 a 10 anos', '10 anos ou mais'];
  function sinal(v) { return (v >= 0 ? '+' : '−') + fmt.format(Math.abs(Math.round(v))); }

  // ------------------------------------------------------------------ indicadores (painel, cores e comparação)
  var INDICADORES = [
    { id: 'pop', rotulo: 'Moradores (Censo 2022)', fmt: function (v) { return fmt.format(v); } },
    { id: 'dom', rotulo: 'Domicílios ocupados', semComparar: true, fmt: function (v) { return fmt.format(v); } },
    { id: 'empresas', rotulo: 'Empresas ativas', fmt: function (v) { return fmt.format(v); } },
    { id: 'empresasMil', rotulo: 'Empresas por mil moradores', fmt: function (v) { return fmt1.format(v); },
      cidade: function () { return fmt1.format(1000 * R.total_ativas / popCidade); } },
    { id: 'aberturas', rotulo: 'Aberturas nos últimos 12 meses', fmt: function (v) { return fmt.format(v); } },
    { id: 'idadeMedia', rotulo: 'Idade média das empresas', fmt: function (v) { return fmt1.format(v) + ' anos'; },
      cidade: function () { return fmt1.format(R.idade_media_empresas_cidade) + ' anos'; } },
    { id: 'simples', rotulo: 'Micro e pequenas no Simples', fmt: function (v) { return fmt1.format(v) + '%'; },
      cidade: function () { return fmt1.format(cidadeEmp.simples) + '%'; } },
    { id: 'cresc', rotulo: 'Crescimento médio das empresas por ano (' + T.anos[I22] + ' a ' + T.anos[COMPLETO] + ')', fmt: function (v) { return fmt1.format(v) + '%'; },
      cidade: function () { return fmt1.format(cidadeEmp.cresc) + '%'; } },
    { id: 'taxaEnc', rotulo: 'Encerramentos declarados em ' + T.anos[COMPLETO] + ' (% das empresas)', fmt: function (v) { return fmt1.format(v) + '%'; },
      cidade: function () { return cidadeEmp.taxaEnc === null ? '–' : fmt1.format(cidadeEmp.taxaEnc) + '%'; } },
    { id: 'saldo', rotulo: 'Saldo do cadastro em ' + T.anos[COMPLETO] + ' (aberturas menos todas as saídas)', fmt: sinal,
      cidade: function () { return sinal(cidadeEmp.saldo); } },
    { id: 'vinculos', rotulo: 'Empregos formais (RAIS ' + (E ? E.ano_rais : '') + ')', fmt: function (v) { return fmt.format(v); } },
    { id: 'empregosMorador', rotulo: 'Empregos formais por 100 moradores', fmt: function (v) { return fmt1.format(v); },
      cidade: function () { return popComEmprego ? fmt1.format(100 * vinculosCidade / popComEmprego) : '–'; } },
    { id: 'remMedia', rotulo: 'Remuneração esperada dos empregos do bairro', fmt: function (v) { return reais.format(v); },
      cidade: function () { return reais.format(E.remuneracao.resumo.media); } }
  ];
  function indicadorPor(id) { return INDICADORES.filter(function (i) { return i.id === id; })[0]; }
  function valorInd(m, id) { var v = m[id]; return v === null || v === undefined || isNaN(v) ? null : v; }
  function numeroInd(m, id, comCidade) {
    var ind = indicadorPor(id), v = valorInd(m, id);
    var r = ind.rotulo + (comCidade && ind.cidade ? ' (cidade: ' + ind.cidade() + ')' : '');
    return numero(v === null ? '–' : ind.fmt(v), r, '', id);
  }

  // ------------------------------------------------------------------ busca de atividades econômicas (até 4, para comparar lado a lado)
  var campoAtividade = document.getElementById('atividade');
  var lista = document.getElementById('lista-cnaes');
  var avisoAtividade = document.getElementById('atividade-escolhida');
  var limparAtividade = document.getElementById('limpar-atividade');
  var chipsAtv = document.getElementById('chips-atividades');
  var botaoCompararAtv = document.getElementById('abrir-comparar-atividades');
  var limiteSugestoes = 5;
  var MAX_ATIVIDADES = 4;
  var CORES_ATV = ['#ac304e', '#1f7a5a', '#8a5a00', '#6b3fa0'];
  var atividades = Object.keys(D.cnaes).map(function (codigo) {
    var nome = nomeCnae(codigo);
    return { codigo: codigo, nome: nome, busca: normalizar(nome) };
  });
  var escolhidas = [];  // subclasses CNAE escolhidas, na ordem da escolha
  var selecionada = -1;

  function normalizar(texto) {
    return texto.normalize('NFD').replace(/\p{Diacritic}/gu, '').toLocaleLowerCase('pt-BR').trim();
  }
  function corAtv(c) { return CORES_ATV[escolhidas.indexOf(c)] || '#5b6b88'; }
  function selo(c) { return '<span class="selo-atv" style="background:' + corAtv(c) + '" aria-hidden="true">' + (escolhidas.indexOf(c) + 1) + '</span>'; }
  function nomeCurto(c) { var n = nomeCnae(c); return n.length > 42 ? n.slice(0, 40).trim() + '…' : n; }
  function restantesTexto() {
    var r = MAX_ATIVIDADES - escolhidas.length;
    return r > 0 ? 'Você pode incluir mais ' + r + (r === 1 ? ' atividade' : ' atividades') + ' para comparar.' : 'Limite de 4 atividades atingido.';
  }
  function avisoLimite() {
    avisoAtividade.textContent = 'Você já escolheu 4 atividades, o máximo para comparar lado a lado. Tire uma delas (×) para incluir outra.';
    avisoAtividade.classList.add('aviso-limite');
  }
  function fecharSugestoes() {
    selecionada = -1;
    lista.hidden = true;
    campoAtividade.setAttribute('aria-expanded', 'false');
    campoAtividade.removeAttribute('aria-activedescendant');
    lista.replaceChildren();
  }
  function escolherAtividade(codigo) {
    fecharSugestoes();
    avisoAtividade.classList.remove('aviso-limite');
    if (escolhidas.indexOf(codigo) >= 0) {
      avisoAtividade.textContent = codigoFmt(codigo) + ' ' + nomeCnae(codigo) + ' já está entre as atividades escolhidas.';
      return;
    }
    if (escolhidas.length >= MAX_ATIVIDADES) { avisoLimite(); return; }
    escolhidas.push(codigo);
    if (window.medir) medir('atividade', codigo);
    campoAtividade.value = '';
    limparAtividade.hidden = true;
    avisoAtividade.textContent = 'CNAE ' + codigoFmt(codigo) + ' incluído. ' + restantesTexto();
    if (colorirPor === 'iss' || colorirPor.indexOf('iss_') === 0) {
      var relacionado = grupoIssRelacionado(codigo);
      colorirPor = relacionado ? 'iss_' + codigo : 'iss';
      if (!relacionado && seletorIss) seletorIss.value = '';
    } else {
      colorirPor = 'atvIgual_' + codigo;
    }
    aoMudarAtividades();
  }
  function removerAtividade(codigo) {
    escolhidas = escolhidas.filter(function (c) { return c !== codigo; });
    avisoAtividade.classList.remove('aviso-limite');
    avisoAtividade.textContent = 'CNAE ' + codigoFmt(codigo) + ' retirado. ' + (escolhidas.length ? restantesTexto() : 'Digite pelo menos 2 caracteres.');
    aoMudarAtividades();
  }
  function sugerirAtividades() {
    fecharSugestoes();
    avisoAtividade.classList.remove('aviso-limite');
    var busca = normalizar(campoAtividade.value);
    limparAtividade.hidden = !campoAtividade.value;
    if (escolhidas.length >= MAX_ATIVIDADES) { avisoLimite(); return; }
    if (busca.length < 2) {
      avisoAtividade.textContent = escolhidas.length ? restantesTexto() : 'Digite pelo menos 2 caracteres.';
      return;
    }
    var completo = busca.match(/^(\d{4})\s*-?\s*(\d)\s*\/?\s*(\d{2})(?=\s|$)/);
    var codigoCompleto = completo ? completo.slice(1).join('') : '';
    if (Object.hasOwn(D.cnaes, codigoCompleto)) {
      escolherAtividade(codigoCompleto);
      return;
    }
    var codigo = /^[\d\s/-]+$/.test(busca) ? busca.replace(/\D/g, '') : '';
    var termos = busca.split(/\s+/);
    var resultados = atividades.filter(function (item) {
      if (escolhidas.indexOf(item.codigo) >= 0) return false;
      return codigo ? item.codigo.startsWith(codigo) : termos.every(function (termo) { return item.busca.includes(termo); });
    });
    resultados.sort(function (a, b) {
      return Number(b.busca.startsWith(busca)) - Number(a.busca.startsWith(busca));
    });
    if (!resultados.length) {
      avisoAtividade.textContent = 'Nenhuma atividade encontrada.';
      return;
    }
    resultados.slice(0, limiteSugestoes).forEach(function (item, indice) {
      var opcao = document.createElement('li');
      var nome = document.createElement('span');
      var cnae = document.createElement('span');
      opcao.id = 'sugestao-cnae-' + indice;
      opcao.dataset.codigo = item.codigo;
      opcao.setAttribute('role', 'option');
      opcao.setAttribute('aria-selected', 'false');
      nome.textContent = item.nome;
      cnae.className = 'busca-codigo';
      cnae.textContent = codigoFmt(item.codigo);
      opcao.append(nome, cnae);
      lista.append(opcao);
    });
    lista.hidden = false;
    campoAtividade.setAttribute('aria-expanded', 'true');
    avisoAtividade.textContent = resultados.length > limiteSugestoes ? 'Refine a busca para ver outras atividades.' : 'Selecione uma sugestão.';
  }
  campoAtividade.addEventListener('input', sugerirAtividades);
  campoAtividade.addEventListener('focus', sugerirAtividades);
  campoAtividade.addEventListener('blur', fecharSugestoes);
  campoAtividade.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && !lista.hidden) {
      e.preventDefault();
      fecharSugestoes();
    } else if (e.key === 'Enter' && selecionada >= 0) {
      e.preventDefault();
      escolherAtividade(lista.children[selecionada].dataset.codigo);
    } else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      if (lista.hidden) sugerirAtividades();
      if (lista.hidden) return;
      e.preventDefault();
      var direcao = e.key === 'ArrowDown' ? 1 : -1;
      if (selecionada >= 0) lista.children[selecionada].setAttribute('aria-selected', 'false');
      selecionada = (selecionada < 0 && direcao < 0) ? lista.children.length - 1 :
        (selecionada + direcao + lista.children.length) % lista.children.length;
      var opcao = lista.children[selecionada];
      opcao.setAttribute('aria-selected', 'true');
      campoAtividade.setAttribute('aria-activedescendant', opcao.id);
      opcao.scrollIntoView({ block: 'nearest' });
    }
  });
  lista.addEventListener('mousedown', function (e) { e.preventDefault(); });
  lista.addEventListener('click', function (e) {
    var opcao = e.target.closest('[data-codigo]');
    if (opcao) escolherAtividade(opcao.dataset.codigo);
  });
  limparAtividade.addEventListener('click', function () {
    campoAtividade.value = '';
    sugerirAtividades();
    campoAtividade.focus();
  });
  chipsAtv.addEventListener('click', function (e) {
    var b = e.target.closest('[data-remover-atv]');
    if (!b) return;
    removerAtividade(b.getAttribute('data-remover-atv'));
    campoAtividade.focus();
  });
  function desenharChipsAtividades() {
    chipsAtv.innerHTML = escolhidas.map(function (c) {
      return '<span class="chip chip-atv">' + selo(c) + '<span class="chip-nome" title="' + esc(codigoFmt(c) + ' ' + nomeCnae(c)) + '"><span>' + esc(nomeCnae(c)) +
        '</span><small>' + esc(codigoFmt(c)) + '</small></span><button type="button" data-remover-atv="' + c + '" aria-label="Tirar ' + esc(nomeCnae(c)) + ' da comparação">×</button></span>';
    }).join('');
    botaoCompararAtv.disabled = !escolhidas.length;
    botaoCompararAtv.textContent = escolhidas.length > 1 ? 'Comparar as ' + escolhidas.length + ' atividades na cidade' : 'Ver a atividade na cidade';
    document.getElementById('contador-atividades').textContent = escolhidas.length + ' de 4';
  }
  function aoMudarAtividades() {
    desenharChipsAtividades();
    sincronizarAtividadeNoMapa();
    atualizar();
    if (escolhidas.length) carregarSetores();
  }

  // Empresas ativas de uma atividade num bairro: com a mesma subclasse e parecidas (mesmo grupo, 3 primeiros dígitos).
  var cacheAtividade = {};
  function contagemAtividade(bairro, c) {
    var k = bairro + ':' + c;
    if (cacheAtividade[k]) return cacheAtividade[k];
    var cont = D.atividades_bairro[bairro] || {}, r = { igual: cont[c] || 0, parecida: 0, parecidas: {} };
    Object.keys(cont).forEach(function (x) {
      if (x !== c && x.slice(0, 3) === c.slice(0, 3)) { r.parecida += cont[x]; r.parecidas[x] = cont[x]; }
    });
    return (cacheAtividade[k] = r);
  }

  // ------------------------------------------------------------------ mapa
  var mapa = L.map('mapa', { preferCanvas: true, zoomSnap: 0.25, zoomControl: false });
  window.mapaInvestPOA = mapa;
  L.control.zoom({ position: 'bottomleft' }).addTo(mapa);
  // Mapa base: OpenStreetMap quando a página é servida por um site; aberta direto do disco (file://), o
  // OpenStreetMap recusa os pedidos (sem endereço de origem), e então se usa o mapa de ruas da Esri.
  var camadaImagem;
  if (location.protocol === 'file:') {
    camadaImagem = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}', {
      maxZoom: 19, attribution: 'Mapa base © Esri e colaboradores'
    });
  } else {
    camadaImagem = L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19, attribution: '© colaboradores do <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
    });
  }
  // Tudo o que não é Porto Alegre fica coberto por uma máscara.
  mapa.createPane('mascara').style.zIndex = 350;
  mapa.getPane('mascara').style.pointerEvents = 'none';
  var camadaMascara = L.geoJSON(D.mascara, { pane: 'mascara', interactive: false,
    style: { stroke: false, fillColor: '#ebeff7', fillOpacity: 0.94 } }).addTo(mapa);

  // Fundo do mapa: azul com detalhes (padrão) ou imagem do mapa ao redor dos bairros.
  var fundo = 'azul';
  try { fundo = localStorage.getItem('investpoa-fundo') === 'imagem' ? 'imagem' : 'azul'; } catch (e) {}
  var controleFundo = L.control({ position: 'topright' });
  controleFundo.onAdd = function () {
    var div = L.DomUtil.create('div', 'fundo-ctl');
    div.setAttribute('role', 'group');
    div.setAttribute('aria-label', 'Fundo do mapa');
    div.innerHTML = '<button type="button" data-fundo="azul">Azul</button><button type="button" data-fundo="imagem">Imagem</button>';
    L.DomEvent.disableClickPropagation(div);
    div.addEventListener('click', function (e) {
      var b = e.target.closest('button');
      if (b) aplicarFundo(b.dataset.fundo);
    });
    return div;
  };
  controleFundo.addTo(mapa);
  function aplicarFundo(modo) {
    fundo = modo;
    try { localStorage.setItem('investpoa-fundo', modo); } catch (e) {}
    var imagem = modo === 'imagem';
    if (imagem) camadaImagem.addTo(mapa); else mapa.removeLayer(camadaImagem);
    // No modo imagem, fora de Porto Alegre fica coberto por completo: nem contornos nem nomes de outros municípios.
    camadaMascara.setStyle(imagem ? { fillColor: '#e3e9f5', fillOpacity: 1 } : { fillOpacity: 0 });
    mapa.getContainer().classList.toggle('fundo-azul', !imagem);
    mapa.getContainer().parentNode.classList.toggle('fundo-azul', !imagem);
    controleFundo.getContainer().querySelectorAll('button').forEach(function (b) {
      b.setAttribute('aria-pressed', b.dataset.fundo === modo);
    });
  }
  aplicarFundo(fundo);

  var colorirPor = 'empresasMil';
  var cortes = [];
  var DADOS_COR = {
    densidade: { rotulo: 'Moradores por km²', valor: function (p) { return p.area_km2 ? p.populacao / p.area_km2 : null; }, fmt: function (v) { return fmt.format(Math.round(v)); } },
    empresasMil: { rotulo: 'Empresas por mil moradores', valor: function (p) { return p.populacao ? 1000 * p.ativas / p.populacao : null; }, fmt: function (v) { return fmt1.format(v); } },
    idadeMedia: { rotulo: 'Idade média das empresas', valor: function (p) { return p.idade_media_empresas; }, fmt: function (v) { return fmt1.format(v) + ' anos'; } },
    ativas: { rotulo: 'Empresas ativas', valor: function (p) { return p.ativas; }, fmt: function (v) { return fmt.format(v); } },
    simples: { rotulo: '% micro e pequenas no Simples', valor: function (p) { return terr[p.codigo] ? medidasEmpresas([terr[p.codigo]]).simples : null; }, fmt: function (v) { return fmt1.format(v) + '%'; } },
    cresc: { rotulo: 'Crescimento médio por ano desde ' + T.anos[I22], valor: function (p) { return terr[p.codigo] && terr[p.codigo].est[ULT] >= 30 ? medidasEmpresas([terr[p.codigo]]).cresc : null; }, fmt: function (v) { return fmt1.format(v) + '%'; } },
    taxaEnc: { rotulo: 'Encerramentos declarados (% das empresas)', valor: function (p) { return terr[p.codigo] && terr[p.codigo].est[ULT] >= 30 ? medidasEmpresas([terr[p.codigo]]).taxaEnc : null; }, fmt: function (v) { return fmt1.format(v) + '%'; } },
    empregosMorador: { rotulo: 'Empregos formais por 100 moradores', valor: function (p) { var t = medidasTrabalho(p.codigo); return t && p.populacao >= 500 ? 100 * t.vinculos / p.populacao : null; }, fmt: function (v) { return fmt1.format(v); } },
    remMedia: { rotulo: 'Remuneração esperada dos empregos', valor: function (p) { var t = medidasTrabalho(p.codigo); return t && t.vinculos >= 100 ? t.media : null; }, fmt: function (v) { return reais.format(v); } },
    nenhum: { rotulo: 'Sem cores', valor: function () { return null; } }
  };
  var seletorCor = document.getElementById('colorir');
  function camadaIss(grupo) {
    var dados = grupo || iss;
    return {
      rotulo: grupo ? 'ISS · ' + grupo.codigo + ' · ' + grupo.nome : 'Arrecadação de ISS',
      periodo: competenciaTexto(iss.inicio) + ' a ' + competenciaTexto(iss.competencia),
      valor: function (p) { return dados.valores[p.codigo] ?? null; },
      fmt: function (v) { return reais.format(v); }
    };
  }
  function grupoIssRelacionado(cnae) {
    if (!iss) return null;
    for (var tamanho = 4; tamanho >= 2; tamanho--) {
      var grupo = gruposIss.get(iss.grupos_relacionados[cnae.slice(0, tamanho)]);
      if (grupo) return grupo;
    }
    return null;
  }
  [['empresasMil', 'Empresas por mil moradores'], ['densidade', 'Moradores por km²'],
   ['ativas', 'Empresas ativas'], ['idadeMedia', 'Idade média das empresas'], ['cresc', 'Crescimento médio por ano'],
   ['taxaEnc', 'Encerramentos declarados (% das empresas)'], ['simples', '% micro e pequenas no Simples'],
   ['empregosMorador', 'Empregos formais por 100 moradores'], ['remMedia', 'Remuneração esperada dos empregos'], ['nenhum', 'Sem cores']].forEach(function (o) {
    var op = document.createElement('option'); op.value = o[0]; op.textContent = o[1]; seletorCor.appendChild(op);
  });
  if (iss) {
    DADOS_COR.iss = camadaIss();
    seletorCor.add(new Option('Arrecadação de ISS', 'iss'), seletorCor.options[seletorCor.options.length - 1]);
  }
  // Com atividades escolhidas, o seletor ganha, para cada uma, as empresas com a mesma atividade e as parecidas em cada bairro;
  // o mapa passa a ser pintado pela última atividade incluída.
  function sincronizarAtividadeNoMapa() {
    Object.keys(DADOS_COR).forEach(function (k) {
      if (k.indexOf('atv') === 0 || k.indexOf('iss_') === 0) delete DADOS_COR[k];
    });
    var grupo = seletorCor.querySelector('optgroup[data-atv]');
    if (grupo) grupo.remove();
    if (escolhidas.length) {
      grupo = document.createElement('optgroup');
      grupo.label = 'Atividades escolhidas';
      grupo.setAttribute('data-atv', '');
      escolhidas.forEach(function (c, i) {
        var nome = (i + 1) + '. ' + nomeCurto(c);
        DADOS_COR['atvIgual_' + c] = { rotulo: nome + ': empresas com a mesma atividade', cor: corAtv(c),
          valor: function (p) { return contagemAtividade(p.codigo, c).igual; }, fmt: function (v) { return fmt.format(v); } };
        DADOS_COR['atvParecida_' + c] = { rotulo: nome + ': parecidas (mesmo grupo da CNAE)', cor: corAtv(c),
          valor: function (p) { return contagemAtividade(p.codigo, c).parecida; }, fmt: function (v) { return fmt.format(v); } };
        grupo.appendChild(new Option(nome + ': mesma atividade', 'atvIgual_' + c));
        grupo.appendChild(new Option(nome + ': parecidas', 'atvParecida_' + c));
        var relacionado = grupoIssRelacionado(c);
        if (relacionado) {
          DADOS_COR['iss_' + c] = camadaIss(relacionado);
          grupo.appendChild(new Option(nome + ': ISS do grupo relacionado', 'iss_' + c));
        }
      });
      seletorCor.insertBefore(grupo, seletorCor.firstChild);
    }
    if (!DADOS_COR[colorirPor]) {
      if (colorirPor.indexOf('iss_') === 0) {
        colorirPor = 'iss';
        if (seletorIss) seletorIss.value = '';
      } else {
        colorirPor = escolhidas.length ? 'atvIgual_' + escolhidas[escolhidas.length - 1] : 'empresasMil';
      }
    }
    seletorCor.value = colorirPor;
    recolorir();
  }
  function calcularCortes() {
    var def = DADOS_COR[colorirPor];
    var v = D.bairros.features.map(function (f) { return def.valor(f.properties); })
      .filter(function (x) { return x !== null && !isNaN(x); }).sort(function (a, b) { return a - b; });
    cortes = v.length ? [1, 2, 3, 4].map(function (k) { return v[Math.floor(k * (v.length - 1) / 5)]; }) : [];
  }
  function corDe(x) {
    if (x === null || isNaN(x)) return '#ffffff';
    var i = 0;
    while (i < cortes.length && x > cortes[i]) i++;
    return ESCALA_COR[i];
  }
  function estiloBairro(f) {
    var sem = colorirPor === 'nenhum';
    return { color: '#204f9d', weight: 1, opacity: 0.8, fillColor: sem ? '#ffffff' : corDe(DADOS_COR[colorirPor].valor(f.properties)),
             fillOpacity: sem ? 0.05 : 0.7 };
  }
  var camadaBairros = L.geoJSON(D.bairros, {
    style: estiloBairro,
    onEachFeature: function (f, l) {
      l.on('mouseover', function () { l.setStyle({ weight: 2.5, color: '#14213a', opacity: 1 }); });
      l.on('mouseout', function () { camadaBairros.resetStyle(l); });
      l.bindTooltip(function () {
        var p = f.properties, def = DADOS_COR[colorirPor], v = def.valor(p);
        var valor = v !== null && def.fmt ? def.fmt(v) : (def.periodo ? 'Sem informação' : '');
        return '<strong>' + esc(p.nome) + '</strong>' + (valor ? '<br>' + esc(def.rotulo) + ': ' + valor : '') +
          (def.periodo ? '<br>' + esc(def.periodo) : '');
      }, { sticky: true, direction: 'top' });
    }
  }).addTo(mapa);
  var limitesPoa = camadaBairros.getBounds();
  var limitesMapa = L.latLngBounds([-30.36, -51.45], [-29.84, -50.92]);
  mapa.setMaxBounds(limitesMapa);
  function ajustarZoomMinimo() {
    mapa.invalidateSize();
    mapa.setMinZoom(Math.min(Math.max(mapa.getBoundsZoom(limitesMapa, true), 9), 13));
  }
  ajustarZoomMinimo();
  mapa.fitBounds(limitesPoa, { padding: [10, 10] });
  window.addEventListener('load', function () {
    ajustarZoomMinimo();
    if (!selecao) mapa.fitBounds(limitesPoa, { padding: [10, 10] });
  });
  window.addEventListener('resize', ajustarZoomMinimo);

  var legendaCtl = L.control({ position: 'bottomright' });
  legendaCtl.onAdd = function () { this._div = L.DomUtil.create('div', 'legenda'); return this._div; };
  legendaCtl.addTo(mapa);
  function desenharLegenda() {
    var div = legendaCtl._div, def = DADOS_COR[colorirPor];
    if (colorirPor === 'nenhum') { div.style.display = 'none'; return; }
    div.style.display = '';
    var f = def.fmt;
    var h = '<strong>' + (def.cor ? '<span class="bolinha" style="background:' + def.cor + '"></span>' : '') + esc(def.rotulo) + '</strong>';
    if (def.periodo) h += '<div>' + esc(def.periodo) + '</div>';
    if (!cortes.length) { div.innerHTML = h + '<div>Sem informação</div>'; return; }
    ESCALA_COR.forEach(function (c, i) {
      var txt = i === 0 ? 'até ' + f(cortes[0]) : (i < cortes.length ? 'até ' + f(cortes[i]) : 'acima de ' + f(cortes[cortes.length - 1]));
      h += '<div><i style="background:' + c + '"></i>' + txt + '</div>';
    });
    div.innerHTML = h;
  }
  function recolorir() {
    if (filtroIss) {
      var relacionado = colorirPor.indexOf('iss_') === 0 ? grupoIssRelacionado(colorirPor.slice(4)) : null;
      filtroIss.hidden = colorirPor !== 'iss' && !relacionado;
      if (relacionado) seletorIss.value = relacionado.codigo;
      if (!filtroIss.hidden) {
        DADOS_COR.iss = camadaIss(gruposIss.get(seletorIss.value));
        document.getElementById('nota-filtro-iss').textContent =
          'Valor acumulado de ' + DADOS_COR.iss.periodo + '. ' +
          (relacionado ? 'Grupo de serviços sugerido pela atividade escolhida. O valor corresponde ao grupo inteiro.' : 'Localização pelo bairro do prestador.');
      }
    }
    calcularCortes(); camadaBairros.setStyle(estiloBairro); desenharLegenda();
  }
  seletorCor.addEventListener('change', function () {
    colorirPor = seletorCor.value;
    if (colorirPor === 'iss' && seletorIss) seletorIss.value = '';
    recolorir();
    cartaoDoMapa(atual);
    if (podeGravarUrl) gravarUrl();
  });
  if (seletorIss) seletorIss.addEventListener('change', function () {
    colorirPor = seletorCor.value = 'iss';
    recolorir();
    cartaoDoMapa(atual);
    if (podeGravarUrl) gravarUrl();
  });
  recolorir();

  var camadaSelecao = L.featureGroup().addTo(mapa);
  var camadaComparacao = L.layerGroup().addTo(mapa);

  // ------------------------------------------------------------------ geometria
  function noAnel(x, y, anel) {
    var dentro = false;
    for (var i = 0, j = anel.length - 1; i < anel.length; j = i++) {
      var xi = anel[i][0], yi = anel[i][1], xj = anel[j][0], yj = anel[j][1];
      if (((yi > y) !== (yj > y)) && (x < (xj - xi) * (y - yi) / (yj - yi) + xi)) dentro = !dentro;
    }
    return dentro;
  }
  function naFeicao(lon, lat, f) {
    var g = f.geometry;
    var polis = g.type === 'Polygon' ? [g.coordinates] : g.coordinates;
    return polis.some(function (p) {
      return noAnel(lon, lat, p[0]) && !p.slice(1).some(function (furo) { return noAnel(lon, lat, furo); });
    });
  }
  function bairroEm(lon, lat) {
    for (var i = 0; i < D.bairros.features.length; i++) {
      if (naFeicao(lon, lat, D.bairros.features[i])) return D.bairros.features[i];
    }
    return null;
  }
  // ------------------------------------------------------------------ medidas de um bairro
  function medidasBairro(f) {
    var b = f.properties;
    var m = { tipo: 'bairro', titulo: b.nome, sub: 'Bairro', pop: b.populacao, dom: b.domicilios,
              empresas: b.ativas, empresasMil: b.populacao ? 1000 * b.ativas / b.populacao : null,
              aberturas: b.aberturas_12m, idadeMedia: b.idade_media_empresas, area: b.area_km2,
              portes: b.portes, secoes: b.secoes, atividades: b.atividades, onde: 'no bairro' };
    var te = terr[b.codigo], tr = medidasTrabalho(b.codigo);
    if (te) {
      var me = medidasEmpresas([te]);
      m.emp = true; m.simples = me.simples;
      m.cresc = te.est[I22] > 0 ? me.cresc : null; m.saldo = me.saldo; m.taxaEnc = me.taxaEnc; m.encerramentos = me.encerramentos;
      m.ab = me.ab; m.sai = me.sai; m.faixasIdade = me.idade;
    }
    m.outros = b.outros_cadastros;
    if (tr) {
      m.vinculos = tr.vinculos; m.estabRais = tr.estabelecimentos; m.remMedia = tr.media || null;
      m.empregosMorador = b.populacao >= 500 ? 100 * tr.vinculos / b.populacao : null;
      m.privados = tr.privados === undefined ? null : tr.privados; m.secoesEmprego = tr.secoes || null;
    }
    m.r = escolhidas.map(function (c) { return { c: c, n: contagemAtividade(b.codigo, c) }; });
    return m;
  }

  // ------------------------------------------------------------------ painel de resultado
  function info(chave) { return chave && window.Info ? ' ' + window.Info.b(chave) : ''; }
  function numero(valor, rotulo, classe, chave) {
    return '<div class="numero ' + (classe || '') + '"><div class="v">' + valor + '</div><div class="r">' + rotulo + info(chave) + '</div></div>';
  }
  function listaHtml(pares, total) {
    var max = Math.max.apply(null, pares.map(function (p) { return p[1] || 0; })) || 1;
    return '<ul class="barras">' + pares.map(function (p) {
      return '<li><span class="b-nome">' + esc(p[0]) + '</span><span class="b-trilho"><i style="--w:' + Math.max(2, 100 * p[1] / max).toFixed(1) + '%"></i></span><span class="b-valor">' + fmt.format(p[1]) +
        (total ? ' <small>' + fmt1.format(100 * p[1] / total) + '%</small>' : '') + '</span></li>';
    }).join('') + '</ul>';
  }
  function maiores(obj, n) {
    return Object.keys(obj).map(function (k) { return [k, obj[k]]; })
      .sort(function (a, b) { return b[1] - a[1]; }).slice(0, n);
  }
  function portesHtml(portes, total) {
    return listaHtml(Object.keys(D.portes).filter(function (k) { return portes[k]; })
      .map(function (k) { return [D.portes[k], portes[k]]; }), total);
  }
  function blocoAtividade(m) {
    if (!escolhidas.length) return '<section class="cartao-ficha larga dica-atividade"><h4>Atividades econômicas</h4><p class="dica">Informe até 4 atividades na barra acima para ver quantas empresas com o mesmo CNAE ou do mesmo grupo existem ' + m.onde + ' e comparar as atividades na cidade.</p></section>';
    var h = '<section class="cartao-ficha larga"><h4>' + (escolhidas.length > 1 ? 'Atividades escolhidas ' : 'Atividade escolhida ') + m.onde + '</h4>' +
      '<div class="rolagem"><table class="comp comp-atv"><thead><tr><th>Atividade</th><th>Mesma atividade' + info('atvIgual') + '</th><th>Parecidas (mesmo grupo)' + info('atvParecida') + '</th></tr></thead><tbody>';
    m.r.forEach(function (x) {
      h += '<tr><td>' + selo(x.c) + ' ' + esc(nomeCnae(x.c)) + ' <small class="cod-atv">' + esc(codigoFmt(x.c)) + ' · <a href="setores#' + esc(x.c.slice(0, 3)) + '">ver o setor</a></small></td>' +
        '<td>' + fmt.format(x.n.igual) + '</td><td>' + fmt.format(x.n.parecida) + '</td></tr>';
    });
    h += '</tbody></table></div>';
    if (m.r.length === 1) {
      var par = maiores(m.r[0].n.parecidas, 6);
      if (par.length) h += '<h5>Parecidas ' + m.onde + '</h5>' + listaHtml(par.map(function (p) { return [nomeCnae(p[0]), p[1]]; }));
    }
    h += '<p class="nota">Descreve onde as atividades estão; não é recomendação de onde abrir. ' +
      '<button type="button" class="link-botao" data-acao="comparar-atividades">' + (escolhidas.length > 1 ? 'Comparar as atividades na cidade' : 'Ver a atividade na cidade') + '</button></p></section>';
    return h;
  }
  function cartao(titulo, corpo, cls) {
    return '<section class="cartao-ficha ' + (cls || '') + '"><h4>' + titulo + '</h4>' + corpo + '</section>';
  }
  function tecnico(html) { return html ? '<div class="tecnico"><h4>Como ler estes números</h4>' + html + '</div>' : ''; }
  function sinaisBairro(m) {
    var seta = { bom: '▲', atencao: '▼', neutro: '●' };
    var itens = [];
    var cidMil = 1000 * R.total_ativas / popCidade, cidEmp = popComEmprego ? 100 * vinculosCidade / popComEmprego : null;
    if (m.empregosMorador !== null && m.empregosMorador !== undefined && cidEmp) {
      var e = m.empregosMorador, nome = e > 100 ? 'Polo de trabalho' : e >= cidEmp ? 'Mistura moradia e trabalho' : e < cidEmp / 2 ? 'Bairro residencial' : 'Mais residencial que a cidade';
      itens.push({ p: 'Tem movimento de gente durante o dia?', r: nome, t: fmt1.format(e) + ' empregos formais para cada 100 moradores (cidade: ' + fmt1.format(cidEmp) + '). Bairros com muitos empregos recebem gente de fora para trabalhar.', tom: 'neutro', i: 'empregosMorador' });
    }
    if (m.empresasMil !== null && m.empresasMil !== undefined) {
      itens.push({ p: 'Quantas empresas há por morador?', r: fmt1.format(m.empresasMil) + ' por mil moradores',
        t: 'Cidade: ' + fmt1.format(cidMil) + '. Bairro de comércio e escritórios tem muita empresa por morador sem que isso diga algo sobre quem mora lá, e parte dos CNPJs usa o endereço do contador ou de casa. Conta empresas ativas no cadastro (inclui MEI).', tom: 'neutro', i: 'empresasMil' });
    }
    if (m.cresc !== null && m.cresc !== undefined && cidadeEmp.cresc !== null) {
      itens.push({ p: 'Como variou o número de empresas no cadastro?', r: fmt1.format(m.cresc) + '% ao ano',
        t: 'Média anual das empresas ativas no cadastro desde ' + T.anos[I22] + '. Cidade: ' + fmt1.format(cidadeEmp.cresc) + '%.' + '' + ' É variação do cadastro, não da atividade: empresa parada segue ativa até a Receita agir.', tom: 'neutro', i: 'cresc' });
    }
    if (m.aberturas !== null && m.aberturas !== undefined && m.pop) {
      var ab = 1000 * m.aberturas / m.pop, abCid = 1000 * soma(T.bairros.map(function (b) { return b.ab ? b.ab[b.ab.length - 1] : 0; })) / popCidade;
      itens.push({ p: 'Quantos CNPJs abriram por aqui?', r: fmt.format(m.aberturas) + ' aberturas em 12 meses',
        t: fmt1.format(ab) + ' por mil moradores. Aberturas de CNPJ, incluindo MEI; muitos registram o endereço de casa.', tom: 'neutro', i: 'aberturas' });
    }
    if (!itens.length) return '';
    return '<section class="sinais"><h2 class="sinais-titulo">Em resumo</h2><div class="sinais-grade">' + itens.map(function (x) {
      return '<article class="sinal tom-' + x.tom + '"><span class="sinal-ico" aria-hidden="true">' + seta[x.tom] + '</span><h3>' + esc(x.p) + info(x.i) + '</h3><b class="sinal-resp">' + esc(x.r) + '</b><p>' + esc(x.t) + '</p></article>';
    }).join('') + '</div></section>';
  }
  function htmlMedidas(m) {
    var h = '<div class="ficha-topo"><div><h3>' + esc(m.titulo) + '</h3><p class="nota">' + esc(m.sub) + '</p></div>' +
      '<div class="ficha-acoes"><button type="button" class="leve" data-acao="comparar">Adicionar à comparação</button><button type="button" class="leve" data-acao="voltar">↑ Voltar ao mapa</button></div></div>';
    h += sinaisBairro(m);
    h += '<div class="numeros destaque">';
    ['pop', 'empresas', 'empresasMil', 'aberturas', 'idadeMedia'].forEach(function (id) { h += numeroInd(m, id, true); });
    if (m.vinculos !== undefined) h += numeroInd(m, 'vinculos', false);
    h += '</div>';
    var notas = '';
    if (m.outros !== null && m.outros !== undefined) {
      notas += '<p class="nota">Além das empresas, o bairro tem ' + fmt.format(m.outros) + ' CNPJs ativos de condomínios, associações, igrejas, órgãos públicos e holdings, que não entram nos números de empresas.</p>';
    }
    if (m.empresasMil !== null && m.vinculos !== undefined && m.empregosMorador !== null && m.empregosMorador > 100) {
      h += '<p class="aviso-ficha">Bairro com mais empregos que moradores: aqui, empresas por morador mede um polo de trabalho, não a oferta para quem mora.</p>';
    }
    h += blocoAtividade(m);
    h += '<section class="aprofundar aprofundar-bairro"><div class="aprofundar-cab"><h2>Setores, porte, idade e emprego do bairro</h2></div><div class="ficha-grade">';
    h += cartao('Setores com mais empresas' + info('secoes'), listaHtml(maiores(m.secoes, 6).map(function (p) { return [D.secoes[p[0]] || 'Não informado', p[1]]; }), m.empresas));
    h += cartao('Atividades mais comuns' + info('atividades'), listaHtml(m.atividades.map(function (p) { return [nomeCnae(p[0]), p[1]]; }), m.empresas));
    h += cartao('Empresas por porte' + info('portes'), portesHtml(m.portes, m.empresas));
    if (m.emp) {
      h += cartao('Idade das empresas' + info('idades'), listaHtml(ROTULO_IDADE.map(function (r, i) { return [r, m.faixasIdade[i]]; }), m.empresas));
      h += cartao('Micro e pequenas no Simples' + info('tipos'), '<div class="numeros">' + numeroInd(m, 'simples', true) + '</div>');
      h += cartao('Crescimento e fechamentos', '<div class="numeros tres">' + numeroInd(m, 'cresc', true) + numeroInd(m, 'taxaEnc', true) + numeroInd(m, 'saldo', true) + '</div>' +
        '<p class="nota">' + fmt.format(m.ab) + ' aberturas e ' + (m.encerramentos === null || m.encerramentos === undefined ? '–' : fmt.format(m.encerramentos)) + ' encerramentos declarados em ' + T.anos[COMPLETO] + info('encerramentos') + '</p>');
      notas += '<p class="nota">Encerramento declarado é a baixa pedida pela empresa. O saldo do cadastro inclui também as baixas e inaptidões feitas pela Receita em lote, que chegam anos depois de o negócio parar.</p>';
    }
    h += blocoTrabalho(m);
    h += '</div>';
    return h + '</section>' + tecnico(notas + (E && E.cobertura_bairros && m.vinculos !== undefined ? '<p class="nota">Empregos localizados pelo CEP do estabelecimento (' + fmt1.format(E.cobertura_bairros) + '% dos vínculos da cidade têm bairro). A remuneração é a esperada pelas atividades e portes do bairro (médias da cidade), não o salário pago no bairro.</p>' : ''));
  }
  function barrasSaldo() {
    var meses = E.caged.meses.map(function (x) { return { mes: x[0], saldo: x[1] - x[2] }; });
    var max = Math.max.apply(null, meses.map(function (x) { return Math.abs(x.saldo); })) || 1;
    var nomes = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];
    return '<ul class="barras-saldo">' + meses.map(function (x) {
      var p = x.mes.split('-');
      return '<li><span>' + nomes[+p[1] - 1] + '/' + p[0].slice(2) + '</span><span class="trilho"><i class="' + (x.saldo >= 0 ? 'pos' : 'neg') +
        '" style="width:' + Math.max(2, 100 * Math.abs(x.saldo) / max) + '%"></i></span><span>' + sinal(x.saldo) + '</span></li>';
    }).join('') + '</ul>';
  }
  function percentuais(lista) {
    var t = soma(lista.map(function (x) { return x[1]; }));
    var l = lista.filter(function (x) { return x[1] > 0; });
    var max = Math.max.apply(null, l.map(function (x) { return x[1]; })) || 1;
    return '<ul class="barras">' + l.map(function (x) {
      return '<li><span class="b-nome">' + esc(x[0]) + '</span><span class="b-trilho"><i style="--w:' + (100 * x[1] / max).toFixed(1) + '%"></i></span><span class="b-valor">' + fmt1.format(100 * x[1] / t) + '%</span></li>';
    }).join('') + '</ul>';
  }
  function blocoTrabalho(m) {
    if (!E) return '';
    var h = '';
    if (m.vinculos !== undefined) {
      var corpo = '<div class="numeros tres">' + numeroInd(m, 'empregosMorador', true) +
        numero(fmt.format(m.estabRais), 'empregadores (estabelecimentos com empregados)', '', 'empregadores') +
        (m.privados !== null && m.privados !== undefined ? numero(fmt1.format(100 * m.privados / m.vinculos) + '%', 'dos empregos fora da administração pública', '', 'privados') : '') +
        numeroInd(m, 'remMedia', true) + '</div>';
      if (m.secoesEmprego) corpo += '<h5>Onde estão os empregos</h5>' + listaHtml(maiores(m.secoesEmprego, 5).map(function (p) { return [D.secoes[p[0]] || 'Não informado', p[1]]; }), m.vinculos);
      h += cartao('Mercado de trabalho formal (RAIS ' + E.ano_rais + ')', corpo, 'larga');
    } else {
      h += cartao('Mercado de trabalho formal (RAIS ' + E.ano_rais + ')', '<p class="dica">Sem dados de emprego formal para este bairro.</p>');
    }
    var pf = E.perfil;
    var sub = function (t, l) { return '<div class="ctx-sub"><h5>' + t + '</h5>' + l + '</div>'; };
    h += '<div class="cartao-ficha larga contexto"><h4>Contexto de Porto Alegre: saldo de empregos e perfil dos trabalhadores</h4>' +
      '<section class="ctx-bloco"><h5>Saldo de empregos por mês' + info('saldoMes') + '</h5>' + barrasSaldo() +
      '<p class="nota">Admissões menos desligamentos (Novo CAGED), da cidade inteira: o CAGED não está separado por bairro neste painel.</p></section>' +
      '<section class="ctx-bloco"><h5>Perfil dos trabalhadores' + info('perfil') + '</h5><p class="nota">Vínculos formais da cidade; a RAIS não está separada por bairro neste painel.</p>' +
      '<div class="ctx-grade"><div class="ctx-col">' + sub('Sexo', percentuais(pf.sexo)) + sub('Faixa etária', percentuais(pf.faixa_etaria)) +
      '</div><div class="ctx-col">' + sub('Escolaridade', percentuais(pf.escolaridade)) + sub('Tempo no emprego', percentuais(pf.tempo_emprego)) + '</div></div></section></div>';
    return h;
  }
  // ------------------------------------------------------------------ seleção
  var selecao = null;
  var seletorBairro = document.getElementById('bairro');
  var bairrosPorCodigo = new Map();
  D.bairros.features.slice().sort(function (a, b) {
    return a.properties.nome.localeCompare(b.properties.nome, 'pt-BR');
  }).forEach(function (bairro) {
    var codigo = String(bairro.properties.codigo);
    bairrosPorCodigo.set(codigo, bairro);
    seletorBairro.add(new Option(bairro.properties.nome, codigo));
  });
  function selecionarBairro() {
    var bairro = bairrosPorCodigo.get(seletorBairro.value);
    if (bairro && window.medir) medir('bairro', seletorBairro.value);
    selecao = bairro ? { bairro: bairro } : null;
    atualizar();
    if (bairro) mapa.fitBounds(camadaSelecao.getBounds(), { padding: [24, 24], maxZoom: 13 });
  }
  seletorBairro.addEventListener('change', selecionarBairro);
  function dica() { mostrar('<p class="dica">Selecione um bairro para consultar seus indicadores.</p>'); }
  function mostrar(html) { document.getElementById('resultado').innerHTML = html; }
  var cartaoMapa = document.getElementById('cartao-mapa');
  function cartaoDoMapa(m) {
    if (!m) { cartaoMapa.hidden = true; cartaoMapa.innerHTML = ''; return; }
    function kpi(id) { var v = valorInd(m, id); var i = indicadorPor(id); return '<div><b>' + (v === null ? '–' : i.fmt(v)) + '</b><span>' + esc(i.rotulo.replace(/ \(.*\)$/, '')) + '</span></div>'; }
    var def = DADOS_COR[colorirPor];
    var terceiro = kpi('empresasMil');
    if (def.periodo && selecao && selecao.bairro) {
      var valor = def.valor(selecao.bairro.properties);
      terceiro = '<div><b>' + (valor === null ? '–' : def.fmt(valor)) + '</b><span>ISS' +
        (seletorIss && seletorIss.value ? ' · grupo ' + esc(seletorIss.value) : '') + '</span></div>';
    }
    cartaoMapa.innerHTML = '<button type="button" class="cm-fechar" data-acao="fechar" aria-label="Fechar">×</button><h3>' + esc(m.titulo) + '</h3><div class="cm-kpis">' +
      kpi('pop') + kpi('empresas') + terceiro + '</div><button type="button" class="cm-ver" data-acao="ficha">Ver detalhes do bairro ↓</button>';
    cartaoMapa.hidden = false;
  }
  function irParaFicha() { document.getElementById('resultado').scrollIntoView({ behavior: 'smooth', block: 'start' }); }
  document.addEventListener('click', function (e) {
    var b = e.target.closest('[data-acao]');
    if (!b) return;
    var a = b.getAttribute('data-acao');
    if (a === 'ficha') irParaFicha();
    else if (a === 'voltar') document.getElementById('palco').scrollIntoView({ behavior: 'smooth', block: 'start' });
    else if (a === 'comparar') adicionarComparacao();
    else if (a === 'comparar-atividades') abrirComparacaoAtividades();
    else if (a === 'fechar') { selecao = null; seletorBairro.value = ''; atualizar(); }
  });
  mapa.on('click', function (e) {
    selecao = { bairro: bairroEm(e.latlng.lng, e.latlng.lat) };
    seletorBairro.value = selecao.bairro ? String(selecao.bairro.properties.codigo) : '';
    atualizar();
  });

  var botaoAdicionar = document.getElementById('adicionar-bairro');
  botaoAdicionar.addEventListener('click', adicionarComparacao);

  var atual = null;  // medidas do que está no painel
  var podeGravarUrl = false;  // só depois de ler o estado inicial da URL
  function atualizar() {
    if (podeGravarUrl) gravarUrl();
    camadaSelecao.clearLayers();
    atual = null;
    atualizarBotaoAdicionar();
    cartaoDoMapa(null);
    if (!selecao) return dica();
    if (!selecao.bairro) return mostrar('<p class="dica">Esse ponto fica fora dos bairros de Porto Alegre. Clique dentro da cidade.</p>');
    L.geoJSON(selecao.bairro, { style: { color: COR_SELECAO, weight: 4, fillOpacity: 0 }, interactive: false }).addTo(camadaSelecao);
    atual = medidasBairro(selecao.bairro);
    mostrar(htmlMedidas(atual));
    cartaoDoMapa(atual);
    atualizarBotaoAdicionar();
  }

  // ------------------------------------------------------------------ comparação de bairros (até 4: A, B, C e D)
  var MAX_BAIRROS = 4;
  var LETRAS = ['A', 'B', 'C', 'D'];
  var CORES_BAIRRO = { A: '#1d5f8a', B: '#b5541c', C: '#6a3d9a', D: '#a3305f' };
  var comparacao = [];  // { letra, codigo, latlng, nome, feicao }
  var notaComparacao = document.getElementById('nota-comparacao');
  var TEXTO_NOTA_COMP = 'Escolha um bairro no mapa ou na lista e adicione à comparação (até 4).';
  function seloBairro(l) { return '<span class="letra" style="background:' + CORES_BAIRRO[l] + '">' + l + '</span>'; }
  function atualizarBotaoAdicionar() {
    var bairro = selecao && selecao.bairro;
    var adicionado = bairro && comparacao.some(function (item) { return item.codigo === bairro.properties.codigo; });
    botaoAdicionar.disabled = !bairro || adicionado;
    botaoAdicionar.textContent = adicionado ? 'Bairro adicionado' : 'Adicionar bairro';
    var bf = document.querySelector('[data-acao="comparar"]');
    if (bf) { bf.disabled = botaoAdicionar.disabled; bf.textContent = adicionado ? 'Bairro na comparação' : 'Adicionar à comparação'; }
  }
  function incluirNaComparacao(f) {
    var codigo = f.properties.codigo;
    if (comparacao.some(function (c) { return c.codigo === codigo; })) return false;
    if (comparacao.length >= MAX_BAIRROS) {
      notaComparacao.textContent = 'Você já tem 4 bairros na comparação, o máximo. Tire um deles (×) para incluir ' + f.properties.nome + '.';
      notaComparacao.classList.add('aviso-limite');
      return false;
    }
    var letra = LETRAS.filter(function (l) { return !comparacao.some(function (c) { return c.letra === l; }); })[0];
    comparacao.push({ letra: letra, codigo: codigo, latlng: L.geoJSON(f).getBounds().getCenter(), nome: f.properties.nome, feicao: f });
    comparacao.sort(function (a, b) { return a.letra < b.letra ? -1 : 1; });
    return true;
  }
  function adicionarComparacao() {
    if (!atual || !selecao || !selecao.bairro) return;
    if (incluirNaComparacao(selecao.bairro)) redesenharComparacao();
  }
  function removerComparacao(letra) {
    comparacao = comparacao.filter(function (c) { return c.letra !== letra; });
    redesenharComparacao();
  }
  function redesenharComparacao(semUrl) {
    atualizarBotaoAdicionar();
    var chips = document.getElementById('chips');
    chips.innerHTML = comparacao.map(function (c) {
      return '<span class="chip chip-bairro"><b style="background:' + CORES_BAIRRO[c.letra] + '">' + c.letra + '</b>' + esc(c.nome) +
        '<button type="button" data-remover="' + c.letra + '" aria-label="Tirar ' + esc(c.nome) + ' da comparação">×</button></span>';
    }).join('');
    var n = comparacao.length;
    notaComparacao.classList.remove('aviso-limite');
    notaComparacao.textContent = n === 0 ? TEXTO_NOTA_COMP : n === 1 ? 'Adicione mais um bairro para comparar (até 4).' :
      n < MAX_BAIRROS ? n + ' bairros na comparação; dá para incluir mais ' + (MAX_BAIRROS - n) + '.' : '4 bairros na comparação, o máximo.';
    var abrir = document.getElementById('abrir-comparar');
    abrir.disabled = n < 2;
    abrir.textContent = n >= 2 ? 'Comparar os ' + n + ' bairros' : 'Comparar bairros';
    camadaComparacao.clearLayers();
    comparacao.forEach(function (c) {
      L.geoJSON(c.feicao, { style: { color: CORES_BAIRRO[c.letra], weight: 3, dashArray: '6 4', fillOpacity: 0 }, interactive: false }).addTo(camadaComparacao);
      L.marker(c.latlng, { icon: L.divIcon({ className: '', html: '<div class="marca-letra" style="background:' + CORES_BAIRRO[c.letra] + '">' + c.letra + '</div>', iconSize: [26, 26], iconAnchor: [13, 13] }),
        interactive: false, keyboard: false }).addTo(camadaComparacao);
    });
    if (!semUrl && podeGravarUrl) gravarUrl();
  }
  document.getElementById('chips').addEventListener('click', function (e) {
    var b = e.target.closest('[data-remover]');
    if (b) removerComparacao(b.getAttribute('data-remover'));
  });
  document.getElementById('abrir-comparar').addEventListener('click', function () {
    var cols = comparacao.map(function (c) { return { c: c, m: medidasBairro(c.feicao) }; });
    var destacar = cols.length >= 3;
    var h = '<table class="comp comp-fixa comp-bairros"><thead><tr><th></th>' + cols.map(function (x) {
      return '<th style="border-top:4px solid ' + CORES_BAIRRO[x.c.letra] + '">' + seloBairro(x.c.letra) + '<br>' + esc(x.c.nome) + '<small>Bairro</small></th>';
    }).join('') + '<th>Cidade</th></tr></thead><tbody>';
    // Com 3 ou 4 bairros, marca o maior e o menor valor da linha entre os bairros escolhidos (sem dizer qual é melhor).
    function linha(rotulo, valor, texto, ref) {
      var v = cols.map(function (x) { return valor(x.m); });
      var nums = v.filter(function (x) { return x !== null && x !== undefined && !isNaN(x); });
      var max = nums.length >= 2 ? Math.max.apply(null, nums) : null, min = nums.length >= 2 ? Math.min.apply(null, nums) : null;
      return '<tr><td>' + rotulo + '</td>' + cols.map(function (x, i) {
        var marca = '';
        if (destacar && max !== null && max !== min && v[i] !== null && v[i] !== undefined) {
          if (v[i] === max) marca = ' <span class="ext ext-max" title="maior entre os bairros escolhidos">▲</span>';
          else if (v[i] === min) marca = ' <span class="ext ext-min" title="menor entre os bairros escolhidos">▼</span>';
        }
        return '<td>' + texto(v[i], x.m) + marca + '</td>';
      }).join('') + '<td class="ref">' + (ref || '') + '</td></tr>';
    }
    INDICADORES.filter(function (ind) { return !ind.semComparar; }).forEach(function (ind) {
      h += linha(ind.rotulo + info(ind.id), function (m) { return valorInd(m, ind.id); }, function (v) { return v === null ? '–' : ind.fmt(v); }, ind.cidade ? ind.cidade() : '');
    });
    if (escolhidas.length) {
      escolhidas.forEach(function (c, i) {
        h += '<tr class="sec"><td colspan="' + (cols.length + 2) + '">' + selo(c) + ' ' + esc(codigoFmt(c) + ' ' + nomeCnae(c)) + '</td></tr>';
        h += linha('Empresas com a mesma atividade' + info('atvIgual'), function (m) { return m.r[i].n.igual; }, function (v) { return fmt.format(v); });
        h += linha('Parecidas (mesmo grupo da CNAE)' + info('atvParecida'), function (m) { return m.r[i].n.parecida; }, function (v) { return fmt.format(v); });
      });
    } else {
      h += '<tr class="sec"><td colspan="' + (cols.length + 2) + '">Informe até 4 atividades no painel para comparar as empresas da mesma atividade e as parecidas</td></tr>';
    }
    h += '</tbody></table>';
    document.getElementById('tabela-comparar').innerHTML = h;
    document.getElementById('legenda-comparar').hidden = !destacar;
    document.getElementById('comparar').showModal();
  });

  // ------------------------------------------------------------------ atividades lado a lado, na cidade
  // Empresas da subclasse: soma dos bairros (dados do mapa). Aberturas, encerramentos, sobrevivência e empregos existem
  // só por grupo da CNAE (3 primeiros dígitos), no arquivo de setores, carregado quando a primeira atividade é escolhida.
  var setoresEstado = window.SETORES ? 'ok' : null, aoCarregarSetores = [];
  function carregarSetores(cb) {
    if (cb) aoCarregarSetores.push(cb);
    if (setoresEstado === 'carregando') return;
    if (setoresEstado === 'ok' || setoresEstado === 'erro') {
      var fila = aoCarregarSetores; aoCarregarSetores = [];
      fila.forEach(function (f) { f(); });
      return;
    }
    setoresEstado = 'carregando';
    var s = document.createElement('script');
    s.src = botaoCompararAtv.getAttribute('data-setores');
    s.onload = function () { setoresEstado = window.SETORES && window.SETORES.grupos ? 'ok' : 'erro'; carregarSetores(); };
    s.onerror = function () { setoresEstado = 'erro'; carregarSetores(); };
    document.head.appendChild(s);
  }
  var ativasSubclasse = null;
  function empresasDaSubclasse(c) {
    if (!ativasSubclasse) {
      ativasSubclasse = { '*': 0 };
      Object.keys(D.atividades_bairro).forEach(function (b) {
        var cont = D.atividades_bairro[b];
        Object.keys(cont).forEach(function (x) { ativasSubclasse[x] = (ativasSubclasse[x] || 0) + cont[x]; ativasSubclasse['*'] += cont[x]; });
      });
    }
    return ativasSubclasse[c] || 0;
  }
  function medidasGrupo(g, S) {
    // g: um grupo de SETORES.grupos ou a soma de todos (cidade). null = sem informação.
    if (!g) return null;
    var nA = S.anos.length, iC = nA - 2, at = g.est[nA - 1], H = S.horizontes, i3 = H.indexOf(3);
    var sv = g.sv && g.sv['0'] && g.sv['1'] ? g.sv['0'].map(function (x, i) { return x + g.sv['1'][i]; }) : null;
    var enc = g.enc ? g.enc[iC] : null;
    return {
      ativas: at,
      aberturas: g.ab ? g.ab[iC] : null,
      encerramentos: enc,
      taxaEnc: enc !== null && enc !== undefined && g.est[iC - 1] ? 100 * enc / g.est[iC - 1] : null,
      sobrev3: sv && i3 >= 0 && sv[2 * i3] >= 20 ? 100 * sv[2 * i3 + 1] / sv[2 * i3] : null,
      empregos: g.rais ? g.rais[0] : null
    };
  }
  function cidadeSetores(S) {
    var nA = S.anos.length, H = S.horizontes;
    var c = { est: new Array(nA).fill(0), ab: new Array(nA).fill(0), enc: new Array(nA).fill(0),
              sv: { '0': new Array(2 * H.length).fill(0), '1': new Array(2 * H.length).fill(0) }, rais: [0] };
    Object.keys(S.grupos).forEach(function (k) {
      var g = S.grupos[k];
      g.est.forEach(function (x, i) { c.est[i] += x || 0; });
      (g.ab || []).forEach(function (x, i) { c.ab[i] += x || 0; });
      (g.enc || []).forEach(function (x, i) { c.enc[i] += x || 0; });
      ['0', '1'].forEach(function (k2) { if (g.sv && g.sv[k2]) g.sv[k2].forEach(function (x, i) { c.sv[k2][i] += x || 0; }); });
      if (g.rais) c.rais[0] += g.rais[0] || 0;
    });
    return c;
  }
  var dlgAtv = document.getElementById('comparar-atividades');
  function desenharComparacaoAtividades() {
    var S = setoresEstado === 'ok' ? window.SETORES : null;
    var cols = escolhidas.map(function (c) {
      var g = S ? S.grupos[c.slice(0, 3)] : null;
      return { c: c, n: empresasDaSubclasse(c), g: g, mg: S ? medidasGrupo(g, S) : null };
    });
    var cid = S ? medidasGrupo(cidadeSetores(S), S) : null;
    var anoC = S ? S.anos[S.anos.length - 2] : T.anos[COMPLETO];
    var h = '<table class="comp comp-fixa comp-atividades"><thead><tr><th></th>' + cols.map(function (x) {
      return '<th>' + selo(x.c) + '<br>' + esc(nomeCnae(x.c)) + '<small>' + esc(codigoFmt(x.c)) + '</small></th>';
    }).join('') + '<th>Cidade<small>todas as atividades</small></th></tr></thead><tbody>';
    function linha(rotulo, chave, fn, ref) {
      return '<tr><td>' + rotulo + info(chave) + '</td>' + cols.map(function (x) { return '<td>' + fn(x) + '</td>'; }).join('') +
        '<td class="ref">' + ref + '</td></tr>';
    }
    function num(v) { return v === null || v === undefined ? '–' : fmt.format(v); }
    function pct(v) { return v === null || v === undefined ? '–' : fmt1.format(v) + '%'; }
    h += '<tr class="sec"><td colspan="' + (cols.length + 2) + '">A atividade (subclasse da CNAE)</td></tr>';
    h += linha('Empresas ativas com a mesma atividade', 'atvCidade', function (x) { return num(x.n); }, num(empresasDaSubclasse('*')));
    h += '<tr class="sec"><td colspan="' + (cols.length + 2) + '">O grupo da atividade (3 primeiros dígitos da CNAE)</td></tr>';
    if (!S) {
      h += '<tr><td colspan="' + (cols.length + 2) + '">' + (setoresEstado === 'erro' ? 'Sem informação: os números dos grupos não puderam ser carregados.' : 'Carregando os números dos grupos…') + '</td></tr>';
    } else {
      h += linha('Grupo', 'atvGrupo', function (x) { return x.g ? esc(x.c.slice(0, 3) + ' ' + x.g.n) : esc(x.c.slice(0, 3)) + ' (sem informação)'; }, '');
      function g(fn) { return function (x) { return x.mg ? fn(x.mg) : '–'; }; }
      h += linha('Empresas ativas do grupo', 'setorAtivas', g(function (m) { return num(m.ativas); }), num(cid.ativas));
      h += linha('Aberturas em ' + anoC, 'atvAberturas', g(function (m) { return num(m.aberturas); }), num(cid.aberturas));
      h += linha('Encerramentos declarados em ' + anoC, 'atvEncerramentos',
        g(function (m) { return num(m.encerramentos) + (m.taxaEnc === null ? '' : ' <small>(' + pct(m.taxaEnc) + ')</small>'); }),
        num(cid.encerramentos) + (cid.taxaEnc === null ? '' : ' <small>(' + pct(cid.taxaEnc) + ')</small>'));
      h += linha('Sobrevivência em 3 anos <small>(de cada 100 abertas)</small>', 'atvSobrev', g(function (m) { return m.sobrev3 === null ? '–' : fmt1.format(m.sobrev3); }),
        cid.sobrev3 === null ? '–' : fmt1.format(cid.sobrev3));
      h += linha('Empregos formais (RAIS' + (S.ano_rais ? ' ' + S.ano_rais : '') + ')', 'setorEmpregos', g(function (m) { return num(m.empregos); }), num(cid.empregos));
      h += '<tr><td></td>' + cols.map(function (x) { return '<td><a href="setores#' + esc(x.c.slice(0, 3)) + '">Ver o setor</a></td>'; }).join('') + '<td></td></tr>';
    }
    h += '</tbody></table>';
    document.getElementById('tabela-comparar-atividades').innerHTML = h;
    var notas = '<p class="nota">Por subclasse, o mapa tem só o número de empresas ativas (com bairro identificado). Aberturas, encerramentos, sobrevivência e empregos vêm do grupo da CNAE na cidade inteira: atividades do mesmo grupo mostram os mesmos números.</p>';
    var porGrupo = {};
    escolhidas.forEach(function (c, i) { (porGrupo[c.slice(0, 3)] = porGrupo[c.slice(0, 3)] || []).push(i + 1); });
    Object.keys(porGrupo).forEach(function (k) {
      var l = porGrupo[k];
      if (l.length > 1) notas += '<p class="nota">As atividades ' + l.slice(0, -1).join(', ') + ' e ' + l[l.length - 1] + ' são do mesmo grupo (' + esc(k) + ').</p>';
    });
    notas += '<p class="nota">Os números descrevem as atividades na cidade. Não são ranking, recomendação de onde abrir nem previsão para um negócio em particular.</p>';
    document.getElementById('notas-comparar-atividades').innerHTML = notas;
  }
  function abrirComparacaoAtividades() {
    if (!escolhidas.length) return;
    desenharComparacaoAtividades();
    if (!dlgAtv.open) dlgAtv.showModal();
    if (setoresEstado !== 'ok') carregarSetores(function () { if (dlgAtv.open) desenharComparacaoAtividades(); });
  }
  botaoCompararAtv.addEventListener('click', abrirComparacaoAtividades);

  // ------------------------------------------------------------------ estado na URL (?bairro=…&atividades=…)
  function gravarUrl() {
    if (!window.history || !history.replaceState) return;
    var p = new URLSearchParams(location.search);
    p.delete('atividade');
    if (escolhidas.length) p.set('atividades', escolhidas.join(',')); else p.delete('atividades');
    if (colorirPor === 'iss' || colorirPor.indexOf('iss_') === 0) {
      p.set('iss', (seletorIss && seletorIss.value) || 'todos');
    } else {
      p.delete('iss');
    }
    var b = selecao && selecao.bairro ? String(selecao.bairro.properties.codigo) : '';
    if (b) p.set('bairro', b); else p.delete('bairro');
    if (comparacao.length) p.set('comparar', comparacao.map(function (c) { return c.codigo; }).join(',')); else p.delete('comparar');
    var q = p.toString().replace(/%2C/gi, ',');
    history.replaceState(history.state, '', location.pathname + (q ? '?' + q : '') + location.hash);
  }

  // ------------------------------------------------------------------ sobre os dados
  var dlg = document.getElementById('sobre');
  var abrirSobre = document.getElementById('abrir-sobre');
  if (abrirSobre) abrirSobre.addEventListener('click', function () { dlg.showModal(); });
  document.getElementById('sobre-competencia').textContent = competenciaTexto(R.competencia_cnpj);
  document.getElementById('sobre-malha').textContent = R.malha_bairros ?
    R.malha_bairros.descricao + ' (' + R.malha_bairros.referencia + ')' : 'malha oficial de bairros';
  document.getElementById('sobre-gerado').textContent = R.gerado_em.split('-').reverse().join('/');
  redesenharComparacao();
  var params = new URLSearchParams(location.search);
  var bairroInicial = params.get('bairro');
  var atvIniciais = (params.get('atividades') || params.get('atividade') || '').split(',').map(function (x) { return x.replace(/\D/g, ''); })
    .filter(function (x, i, l) { return Object.hasOwn(D.cnaes, x) && l.indexOf(x) === i; }).slice(0, MAX_ATIVIDADES);
  if (atvIniciais.length) {
    escolhidas = atvIniciais;
    colorirPor = 'atvIgual_' + escolhidas[escolhidas.length - 1];
    avisoAtividade.textContent = restantesTexto();
    desenharChipsAtividades();
    sincronizarAtividadeNoMapa();
    carregarSetores();
  }
  var issInicial = params.get('iss');
  if (iss && (issInicial === 'todos' || gruposIss.has(issInicial))) {
    colorirPor = seletorCor.value = 'iss';
    if (seletorIss) seletorIss.value = gruposIss.has(issInicial) ? issInicial : '';
    recolorir();
  }
  (params.get('comparar') || '').split(',').forEach(function (c) {
    var f = bairrosPorCodigo.get(c.trim());
    if (f) incluirNaComparacao(f);
  });
  if (comparacao.length) redesenharComparacao(true);
  if (bairrosPorCodigo.has(bairroInicial)) {
    seletorBairro.value = bairroInicial;
    selecionarBairro();
  } else {
    dica();
  }
  podeGravarUrl = true;
})();
