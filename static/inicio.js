(function () {
  'use strict';
  var territorial = window.TERRITORIAL;
  var emprego = window.EMPREGO;
  var dados = window.DADOS;
  var ultimo = territorial.anos.length - 1;
  var formato = new Intl.NumberFormat('pt-BR');
  var reais = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL', maximumFractionDigits: 0 });
  var serie = territorial.anos.map(function (_, indice) {
    return territorial.bairros.reduce(function (total, bairro) { return total + bairro.est[indice]; }, 0);
  });
  var empresas = serie[ultimo];
  var mei = territorial.bairros.reduce(function (total, bairro) { return total + bairro.mei[ultimo]; }, 0);
  var meses = emprego.caged && emprego.caged.meses ? emprego.caged.meses : [];
  var saldo12 = meses.slice(-12).reduce(function (t, m) { return t + m[1] - m[2]; }, 0);

  function indicador(valor, rotulo) {
    return '<div class="numero"><div class="v">' + valor + '</div><div class="r">' + rotulo + '</div></div>';
  }

  var M = territorial.mensal || null;
  function janela(lista, fim) {
    if (!lista || fim - 11 < 0) return null;
    var t = 0;
    for (var i = fim - 11; i <= fim; i++) { if (lista[i] === null || lista[i] === undefined) return null; t += lista[i]; }
    return t;
  }
  var um = M ? M.meses.length - 2 : 0;
  var ab12 = M ? janela(M.ab, um) : null, enc12 = M ? janela(M.sai_enc, um) : null, meiAb12 = M ? janela(M.mei_ab, um) : null;
  function sinal(v) { return (v >= 0 ? '+' : '−') + formato.format(Math.abs(v)); }
  function cartao(p, r, t, tom) {
    return '<article class="sinal tom-' + tom + '"><span class="sinal-ico" aria-hidden="true">' + (tom === 'bom' ? '▲' : tom === 'atencao' ? '▼' : '●') + '</span><h3>' + p + '</h3><b class="sinal-resp">' + r + '</b><p>' + t + '</p></article>';
  }
  document.getElementById('numeros-inicio').innerHTML =
    (meses.length >= 12 ? cartao('O que mostra o emprego com carteira?', 'Saldo de ' + sinal(saldo12) + ' vagas em 12 meses', 'Admissões menos desligamentos registrados no CAGED. É um saldo de movimentações, não o total de empregos, e não cobre informais, MEI sem empregado nem estatutários.', 'neutro') : '') +
    (ab12 !== null && enc12 !== null ? cartao('Quantas empresas abrem e quantas pedem baixa?', formato.format(meiAb12 === null ? ab12 : ab12 - meiAb12) + ' aberturas e ' + formato.format(enc12) + ' baixas pedidas', 'Em 12 meses' + (meiAb12 === null ? ' (as aberturas incluem MEI)' : ', sem contar ' + formato.format(meiAb12) + ' que já nasceram MEI (estimativa pela data de opção)') + '. As duas contagens não são comparáveis: a empresa que para sem pedir baixa só sai do cadastro depois, por ação da Receita, e essas saídas administrativas não entram aqui. Não dá para concluir que abrem mais do que fecham.', 'neutro') : '') +
    cartao('Quantas empresas há no cadastro?', formato.format(empresas), 'CNPJs ativos de empresas nos ' + formato.format(territorial.bairros.length) + ' bairros, dos quais ' + Math.round(100 * mei / empresas) + '% são MEI. Parte do MEI é trabalho individual por contrato ou plataforma, não negócio com clientes próprios, e empresa parada segue ativa até a Receita agir. É contagem de cadastro, não de negócios em funcionamento. O endereço é o do CNPJ.', 'neutro') +
    cartao('Quantos empregos formais?', formato.format(emprego.vinculos_ativos), 'Vínculos com carteira ou estatutários ativos em 31/12 (RAIS ' + emprego.ano_rais + '), incluindo a administração pública. Informais e conta própria ficam de fora.', 'neutro');

  // Porta de entrada: escolher um ramo ou um bairro e ir direto ao retrato.
  (function () {
    var esc = function (t) { return String(t).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); };
    var S = window.SETORES;
    var apelidos = [['561', 'Restaurante, bar ou lanchonete'], ['471', 'Mercado ou minimercado'], ['960', 'Salão de beleza e serviços pessoais'], ['477', 'Farmácia ou perfumaria'],
      ['931', 'Academia ou esporte'], ['452', 'Oficina mecânica'], ['620', 'Tecnologia e software'], ['731', 'Publicidade e marketing']];
    var todos = S && S.grupos ? Object.keys(S.grupos).map(function (c) { var g = S.grupos[c]; return { c: c, n: g.n, e: g.est[g.est.length - 1] }; })
      .filter(function (g) { return g.e >= 30; }) : [];
    var destaques = apelidos.filter(function (a) { return S.grupos[a[0]]; }).map(function (a) { return { c: a[0], n: a[1], e: S.grupos[a[0]].est[S.grupos[a[0]].est.length - 1] }; });
    var bs = territorial.bairros.map(function (b) { return { c: b.c, n: b.n, e: b.est[ultimo] }; });
    var caixaR = document.getElementById('comece-ramos'), caixaB = document.getElementById('comece-bairros');
    if (!caixaR || !caixaB) return;
    function blocos(caixa, lista, pagina, unidade) {
      caixa.innerHTML = lista.map(function (x) {
        return '<a role="listitem" href="' + pagina + '#' + x.c + '"><b>' + esc(x.n) + '</b><small>' + formato.format(x.e) + ' ' + unidade + '</small></a>';
      }).join('');
    }
    function seletor(id, lista, pagina) {
      var sel = document.getElementById(id);
      lista.slice().sort(function (a, b) { return a.n.localeCompare(b.n, 'pt-BR'); }).forEach(function (x) { sel.add(new Option(x.n, x.c)); });
      sel.addEventListener('change', function () { if (sel.value) location.href = pagina + '#' + sel.value; });
    }
    blocos(caixaR, destaques, 'setores', 'empresas'); seletor('comece-ramo-select', todos, 'setores');
    bs.sort(function (a, b) { return b.e - a.e; });
    blocos(caixaB, bs.slice(0, 8), 'bairros', 'empresas'); seletor('comece-bairro-select', bs, 'bairros');
  })();

  var data = document.getElementById('gerado');
  data.dateTime = territorial.gerado_em;
  data.textContent = territorial.gerado_em.split('-').reverse().join('/');
  document.getElementById('porta-territorio').textContent = formato.format(territorial.bairros.length) + ' bairros';
  var portaSetores = document.getElementById('porta-setores');
  if (portaSetores && window.DADOS && window.DADOS.cnaes) {
    var gruposCnae = {};
    Object.keys(window.DADOS.atividades_bairro || {}).forEach(function (b) {
      Object.keys(window.DADOS.atividades_bairro[b]).forEach(function (c) { gruposCnae[c.slice(0, 3)] = 1; });
    });
    portaSetores.textContent = formato.format(Object.keys(gruposCnae).length) + ' setores';
  }
  var portaConj = document.getElementById('porta-conjuntura');
  if (portaConj && meses.length >= 12) portaConj.textContent = (saldo12 >= 0 ? '+' : '−') + formato.format(Math.abs(saldo12)) + ' empregos em 12 meses';
  var competencia = dados.resumo.competencia_cnpj.split('-').reverse().join('/');
  var indicadores = {
    empresas: { campo: 'ativas', rotulo: 'empresas ativas · ' + competencia, formato: formato },
    moradores: { campo: 'populacao', rotulo: 'moradores · Censo 2022', formato: formato },
    renda: { campo: 'renda_media', rotulo: 'renda média do responsável · Censo 2022', formato: reais }
  };

  var tela = document.getElementById('atlas');
  var contexto = tela.getContext('2d');
  var atlas = tela.closest('.atlas');
  var seletor = document.getElementById('atlas-bairro');
  var pino = document.getElementById('atlas-pino');
  var tooltip = document.getElementById('atlas-tooltip');
  var saida = document.getElementById('atlas-valor');
  var rotulo = document.getElementById('atlas-rotulo');
  var perfil = document.getElementById('atlas-perfil');
  var botoes = atlas.querySelectorAll('[data-metrica]');
  var indicadorAtual = indicadores.empresas;
  var bairros = new Map();
  var destaque;
  var sobPonteiro;

  // Projeta a malha oficial em escala local e prepara um caminho por bairro.
  var largura = tela.width;
  var altura = tela.height;
  var densidade = Math.min(window.devicePixelRatio || 1, 3);
  tela.width = largura * densidade;
  tela.height = altura * densidade;
  var feicoes = dados.bairros.features.slice().sort(function (a, b) {
    return a.properties.nome.localeCompare(b.properties.nome, 'pt-BR');
  });
  var oeste = Infinity, leste = -Infinity, sul = Infinity, norte = -Infinity;
  function poligonos(feicao) {
    var geometria = feicao.geometry;
    return geometria.type === 'Polygon' ? [geometria.coordinates] : geometria.coordinates;
  }
  feicoes.forEach(function (feicao) {
    poligonos(feicao).forEach(function (poligono) {
      poligono[0].forEach(function (ponto) {
        oeste = Math.min(oeste, ponto[0]);
        leste = Math.max(leste, ponto[0]);
        sul = Math.min(sul, ponto[1]);
        norte = Math.max(norte, ponto[1]);
      });
    });
  });

  if (contexto) contexto.scale(densidade, densidade);
  var correcao = Math.cos((norte + sul) * Math.PI / 360);
  var escala = (altura - 28) / (norte - sul);
  var margemX = (largura - (leste - oeste) * correcao * escala) / 2;
  var margemY = 14;
  var estilos = getComputedStyle(atlas);
  var cores = [1, 2, 3, 4, 5].map(function (nivel) { return estilos.getPropertyValue('--atlas-' + nivel).trim(); });

  feicoes.forEach(function (feicao) {
    var caminho = new Path2D();
    var maiorArea = 0;
    var centro;
    poligonos(feicao).forEach(function (poligono) {
      poligono.forEach(function (anel, indiceAnel) {
        var anterior, area = 0, somaX = 0, somaY = 0;
        anel.forEach(function (ponto, indice) {
          var x = margemX + (ponto[0] - oeste) * correcao * escala;
          var y = margemY + (norte - ponto[1]) * escala;
          if (indice === 0) caminho.moveTo(x, y);
          else {
            caminho.lineTo(x, y);
            var cruzamento = anterior.x * y - x * anterior.y;
            area += cruzamento;
            somaX += (anterior.x + x) * cruzamento;
            somaY += (anterior.y + y) * cruzamento;
          }
          anterior = { x: x, y: y };
        });
        caminho.closePath();
        if (indiceAnel === 0 && Math.abs(area) > maiorArea) {
          maiorArea = Math.abs(area);
          centro = { x: somaX / (3 * area), y: somaY / (3 * area) };
        }
      });
    });
    var bairro = { dados: feicao.properties, caminho: caminho, centro: centro };
    var codigo = String(bairro.dados.codigo);
    bairros.set(codigo, bairro);
    seletor.add(new Option(bairro.dados.nome, codigo));
    if (bairro.dados.nome === 'Centro Histórico') destaque = bairro;
  });
  destaque = destaque || bairros.values().next().value;
  seletor.value = destaque.dados.codigo;

  Object.values(indicadores).forEach(function (indicador) {
    var valores = feicoes.map(function (feicao) { return feicao.properties[indicador.campo]; })
      .filter(Number.isFinite).sort(function (a, b) { return a - b; });
    indicador.cortes = [1, 2, 3, 4].map(function (quinto) { return valores[Math.floor(quinto * (valores.length - 1) / 5)]; });
  });

  function pintar(bairro, preenchimento, borda, espessura) {
    contexto.fillStyle = preenchimento;
    contexto.fill(bairro.caminho, 'evenodd');
    contexto.strokeStyle = borda;
    contexto.lineWidth = espessura;
    contexto.stroke(bairro.caminho);
  }
  // Entrada do mapa: os bairros acendem da esquerda para a direita.
  var movimentoReduzido = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var revelado = movimentoReduzido ? 1 : 0;
  function desenhar() {
    if (!contexto) return;
    contexto.clearRect(0, 0, largura, altura);
    bairros.forEach(function (bairro) {
      var valor = bairro.dados[indicadorAtual.campo];
      var nivel = indicadorAtual.cortes.filter(function (corte) { return valor > corte; }).length;
      var posicao = bairro.centro ? bairro.centro.x / largura : .5;
      contexto.globalAlpha = Math.max(0, Math.min(1, revelado * 2.2 - posicao * 1.2));
      pintar(bairro, Number.isFinite(valor) ? cores[nivel] : '#7089aa', '#a9c0f0', .85);
    });
    contexto.globalAlpha = Math.max(0, Math.min(1, (revelado - .5) * 2));
    pintar(destaque, '#fff', '#b7ccfc', 1.7);
    contexto.globalAlpha = 1;
    if (sobPonteiro && sobPonteiro !== destaque) pintar(sobPonteiro, '#91aef0', '#ffffff', 1.6);
  }
  if (!movimentoReduzido) {
    var inicioEntrada;
    var passoEntrada = function (agora) {
      inicioEntrada = inicioEntrada || agora;
      revelado = Math.min(1, (agora - inicioEntrada) / 1900);
      desenhar();
      if (revelado < 1) requestAnimationFrame(passoEntrada);
    };
    requestAnimationFrame(function (agora) { setTimeout(function () { requestAnimationFrame(passoEntrada); }, 350); });
  }
  function descrever(bairro) {
    var valor = bairro.dados[indicadorAtual.campo];
    return Number.isFinite(valor) ? indicadorAtual.formato.format(valor) : 'Sem dado';
  }
  function atualizarDestaque() {
    saida.textContent = descrever(destaque);
    rotulo.textContent = indicadorAtual.rotulo;
    perfil.href = 'mapa?bairro=' + encodeURIComponent(destaque.dados.codigo);
    if (sobPonteiro) tooltip.textContent = sobPonteiro.dados.nome + ' · ' + descrever(sobPonteiro);
    if (destaque.centro) {
      pino.style.left = 100 * destaque.centro.x / largura + '%';
      pino.style.top = 100 * destaque.centro.y / altura + '%';
    }
    desenhar();
  }

  function bairroSobPonteiro(evento) {
    if (!contexto) return;
    var limites = tela.getBoundingClientRect();
    var x = (evento.clientX - limites.left) * tela.width / limites.width;
    var y = (evento.clientY - limites.top) * tela.height / limites.height;
    for (var bairro of bairros.values()) {
      if (contexto.isPointInPath(bairro.caminho, x, y, 'evenodd')) return bairro;
    }
  }

  tela.addEventListener('pointermove', function (evento) {
    if (evento.pointerType === 'touch') return;
    var alvo = bairroSobPonteiro(evento);
    if (alvo !== sobPonteiro) {
      sobPonteiro = alvo;
      tooltip.hidden = !alvo;
      tela.classList.toggle('sobre-bairro', Boolean(alvo));
      if (alvo) tooltip.textContent = alvo.dados.nome + ' · ' + descrever(alvo);
      desenhar();
    }
    if (alvo) {
      var limites = tela.getBoundingClientRect();
      var x = evento.clientX - limites.left;
      var y = evento.clientY - limites.top;
      tooltip.style.left = Math.min(Math.max(x, tooltip.offsetWidth / 2 + 5), limites.width - tooltip.offsetWidth / 2 - 5) + 'px';
      tooltip.style.top = Math.max(y - 14, tooltip.offsetHeight + 4) + 'px';
    }
  });
  tela.addEventListener('pointerleave', function () {
    sobPonteiro = null;
    tooltip.hidden = true;
    desenhar();
  });
  tela.addEventListener('click', function (evento) {
    var alvo = bairroSobPonteiro(evento);
    if (!alvo) return;
    seletor.value = alvo.dados.codigo;
    destaque = alvo;
    atualizarDestaque();
  });
  seletor.addEventListener('change', function () {
    destaque = bairros.get(seletor.value);
    atualizarDestaque();
  });
  botoes.forEach(function (botao) {
    botao.addEventListener('click', function () {
      indicadorAtual = indicadores[botao.dataset.metrica];
      botoes.forEach(function (item) { item.setAttribute('aria-pressed', item === botao); });
      atualizarDestaque();
    });
  });
  atualizarDestaque();

  // Minigráficos com os mesmos dados dos painéis.
  var saldo = emprego.caged.meses.slice(-12).map(function (mes) { return mes[1] - mes[2]; });
  function minigrafico(id, valores, descricao, barras) {
    var canvas = document.getElementById(id);
    canvas.setAttribute('aria-label', descricao);
    var desenho = canvas.getContext('2d');
    if (!desenho) return;
    var w = canvas.width, h = canvas.height;
    canvas.width = w * densidade;
    canvas.height = h * densidade;
    desenho.scale(densidade, densidade);
    var min = barras ? Math.min(0, ...valores) : Math.min(...valores);
    var faixa = Math.max(0, ...valores) - min || 1;
    var y = function (valor) { return h - 10 - (h - 20) * (valor - min) / faixa; };
    var passo = (w - 16) / valores.length;
    desenho.strokeStyle = '#cfd8ef';
    [10, 42, 74].forEach(function (linha) {
      desenho.beginPath();
      desenho.moveTo(0, linha);
      desenho.lineTo(w, linha);
      desenho.stroke();
    });
    if (barras) {
      valores.forEach(function (valor, i) {
        desenho.fillStyle = valor < 0 ? '#b34056' : '#2458ba';
        desenho.fillRect(8 + i * passo, Math.min(y(0), y(valor)), passo * .65, Math.abs(y(valor) - y(0)));
      });
      return;
    }
    desenho.beginPath();
    valores.forEach(function (valor, i) {
      var x = 8 + i * (w - 16) / (valores.length - 1);
      if (i === 0) desenho.moveTo(x, y(valor));
      else desenho.lineTo(x, y(valor));
    });
    desenho.strokeStyle = '#2458ba';
    desenho.lineWidth = 2.5;
    desenho.stroke();
    desenho.fillStyle = '#2458ba';
    desenho.beginPath();
    desenho.arc(w - 8, y(valores[valores.length - 1]), 4, 0, Math.PI * 2);
    desenho.fill();
  }
  minigrafico('pulso-empresas', serie, 'Empresas ativas por ano desde ' + territorial.anos[0], false);
  minigrafico('pulso-emprego', saldo, 'Saldo de empregos formais nos últimos 12 meses', true);
})();
