/* Rê: círculo com a mensagem "Pergunte à Rê"; ao clicar abre o cartão (um nono da tela). Todo texto entra por textContent. */
(function () {
  var raiz = document.getElementById('ia');
  if (!raiz) return;
  var nome = raiz.dataset.nome;
  var orbe = raiz.querySelector('.ia-orbe');
  var card = raiz.querySelector('.ia-card');
  var barra = raiz.querySelector('.ia-form');
  var campo = barra.querySelector('input');
  var enviar = barra.querySelector('button');
  var conteudo = raiz.querySelector('.ia-conteudo');
  var logado = !!raiz.dataset.logado;
  var NIVEL = { 1: 'Consulta', 2: 'Conversa', 3: 'Detalhada' };
  var EXEMPLOS = ['Quantas empresas ativas em Porto Alegre?', 'Renda média no Centro Histórico', 'Comércio no Bom Fim', 'O que é MEI?',
    'Quais bairros têm mais moradores?']
    .concat(logado ? ['Qual o melhor bairro para abrir um café?'] : []);

  // O que a Rê respondeu por último: permite "e no Bom Fim?" e responder "sim" a uma sugestão.
  var contexto = null;

  var ESPERAS = ['Consultando os dados…', 'Um instante, por favor…', 'Já trago a resposta…', 'Verificando as informações…'];
  var disco = window.IAMente && IAMente.criar(raiz.querySelector('.ia-esfera-mini'), { mini: true, seed: 7741 });
  var esfera = window.IAMente && IAMente.criar(raiz.querySelector('.ia-esfera'), { seed: 7741 });
  if (esfera) esfera.ativo = false;
  function pose(n) { if (esfera) { esfera.estado(n); disco.estado(n); } }
  function no(n) { return raiz.querySelector('.ia-no[data-c="' + n + '"]'); }
  function el(tag, classe, texto) { var e = document.createElement(tag); if (classe) e.className = classe; if (texto !== undefined) e.textContent = texto; return e; }

  function abrir(aberto) {
    raiz.classList.toggle('aberto', aberto);
    orbe.setAttribute('aria-expanded', aberto ? 'true' : 'false');
    card.setAttribute('aria-hidden', aberto ? 'false' : 'true');
    if (esfera) { esfera.ativo = aberto; disco.ativo = !aberto; if (aberto) esfera.desenhar(); }
    if (aberto) { if (!conteudo.children.length) exemplos(); campo.focus(); } else { orbe.focus(); }
  }
  orbe.addEventListener('click', function () { abrir(true); });
  raiz.querySelector('.ia-x').addEventListener('click', function () { abrir(false); });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && raiz.classList.contains('aberto')) abrir(false); });

  function exemplos() {
    var d = el('div', 'ia-lista');
    d.appendChild(el('p', 'ia-oi', 'Olá! Eu sou a ' + nome + ', assistente do InvestPOA. Posso informar sobre empresas, renda, população e emprego nos bairros de Porto Alegre. Em que posso ajudar?'));
    d.appendChild(el('h3', '', 'Por exemplo'));
    var ul = el('ul');
    EXEMPLOS.forEach(function (t) {
      var li = el('li'), b = el('button', '', t); b.type = 'button';
      b.addEventListener('click', function () { campo.value = t; barra.requestSubmit(); });
      li.appendChild(b); ul.appendChild(li);
    });
    d.appendChild(ul); conteudo.replaceChildren(d);
  }

  // Camada 1: número em destaque e a resposta dita em frase; conversa: só a fala da Rê; camadas 2 e 3: texto.
  function ficha(pergunta, j) {
    var f = el('article', j.camada || j.conversa ? '' : 'aviso');
    f.appendChild(el('span', 'ia-selo', j.conversa ? nome : j.camada ? NIVEL[j.camada] : (j.exige_login ? 'Área com login' : nome)));
    if (!j.conversa) f.appendChild(el('p', 'ia-pergunta-ficha', '“' + pergunta + '”'));
    if (j.corrigidas && j.corrigidas.length) {
      f.appendChild(el('p', 'ia-entendi', 'Entendi: ' + j.corrigidas.map(function (t) { return t[0] + ' → ' + t[1]; }).join(', ')));
    }
    var d = j.dado;
    if (d && d.itens) {
      var ol = el('ol', 'ia-ranking');
      d.itens.forEach(function (it) {
        var li = el('li'), nm = el('span', 'ia-rk-nome', it.nome);
        li.appendChild(nm);
        li.appendChild(el('span', 'ia-rk-valor', it.valor + ' ' + it.unidade));
        if (it.extra) li.appendChild(el('small', 'ia-rk-extra', it.extra));
        ol.appendChild(li);
      });
      f.appendChild(ol);
    } else if (d) {
      var n = el('div', 'ia-numero'); n.appendChild(el('strong', '', d.valor)); if (d.unidade) n.appendChild(el('span', '', d.unidade));
      f.appendChild(n);
    }
    var t = el('div', 'ia-texto');
    String(j.texto || '').split(/\n{2,}/).filter(Boolean).forEach(function (p) { t.appendChild(el('p', '', p)); });
    f.appendChild(t);
    if (d) f.appendChild(el('div', 'ia-fonte', 'Fonte: ' + d.fonte + (d.atualizado_em ? ', atualizado em ' + d.atualizado_em : '')));
    else if (j.fontes && j.fontes.length) f.appendChild(el('div', 'ia-fonte', 'Fonte: ' + j.fontes.join('; ')));
    if (j.exige_login) { var a = el('a', '', 'Entrar na área da ' + nome + ' →'); a.href = raiz.dataset.entrar; t.appendChild(a); }
    if (j.sugestoes && j.sugestoes.length) {
      var duvida = !j.dado;
      var s = el('div', 'ia-lista ia-sugestoes');
      s.appendChild(el('h3', '', duvida ? (j.camada ? 'Escolha uma opção' : 'Posso responder agora') : 'Ver em seguida'));
      var ul = el('ul');
      j.sugestoes.forEach(function (sg) {
        var li = el('li'), b = el('button', '', sg.texto); b.type = 'button';
        b.addEventListener('click', function () { perguntar(sg.texto, sg.escolha); });
        li.appendChild(b); ul.appendChild(li);
      });
      s.appendChild(ul); f.appendChild(s);
    }
    return f;
  }

  barra.addEventListener('submit', function (e) {
    e.preventDefault();
    var texto = campo.value.trim();
    if (!texto) return;
    campo.value = '';
    perguntar(texto, null);
  });

  // escolha: sugestão clicada ({indicador, bairro, setor}); a Rê responde sem precisar interpretar o texto.
  function perguntar(texto, escolha) {
    enviar.disabled = true;
    var espera = el('div', 'ia-espera'); espera.append(el('p', 'ia-espera-texto', ESPERAS[Math.floor(Math.random() * ESPERAS.length)]), el('i'), el('i'), el('i'));
    conteudo.replaceChildren(espera);
    var n1 = no(1); if (n1) n1.classList.add('pulsa');
    pose('pensando');
    var cab = { 'Content-Type': 'application/json' };
    if (raiz.dataset.csrf) cab['X-CSRFToken'] = raiz.dataset.csrf;

    function exibir(j) { conteudo.replaceChildren(ficha(texto, j)); conteudo.scrollTop = 0; }
    function terminou() { if (n1) n1.classList.remove('pulsa'); enviar.disabled = false; campo.focus(); }
    fetch(raiz.dataset.url, { method: 'POST', headers: cab, credentials: 'same-origin', body: JSON.stringify({ pergunta: texto, contexto: contexto, escolha: escolha }) })
      .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
      .then(function (x) {
        terminou();
        if (!x.ok) { exibir({ camada: 0, texto: x.j.erro || 'Não consegui responder agora.' }); pose('pronta'); return; }
        var j = x.j;
        contexto = j.contexto || null;
        [1, 2, 3].forEach(function (c) { var m = no(c); if (m) m.classList.remove('acesa'); });
        if (j.camada && !j.conversa) { var m = no(j.camada); if (m) { m.classList.add('acesa'); setTimeout(function () { m.classList.remove('acesa'); }, 6000); } }
        else if (j.exige_login) [2, 3].forEach(function (c) { var mm = no(c); if (mm) { mm.classList.add('pulsa'); setTimeout(function () { mm.classList.remove('pulsa'); }, 2400); } });
        exibir(j);
        pose('falando');
        setTimeout(function () { pose('pronta'); }, 1400 + Math.min(String(j.texto || '').length * 10, 3500));
      })
      .catch(function () { terminou(); exibir({ camada: 0, texto: 'Não consegui falar com o servidor. Tente de novo.' }); pose('pronta'); });
  }
})();
