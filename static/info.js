// Botão "i" ao lado de cada indicador, gráfico, tabela e camada de mapa: fonte, data de referência dos dados carregados,
// o que mede, como é calculado, cuidado ao ler e o link para a metodologia. As definições ficam todas em DEF, abaixo.
// Uso: <h3 data-info="chave">…</h3> (o botão é posto sozinho), Info.b('chave') em HTML montado por script, ou
// <button class="info-i" data-info-select="id-do-select" data-info-prefixo=""> para camadas de mapa escolhidas num <select>.
(function () {
  'use strict';

  // ------------------------------------------------------------------ fontes e datas de referência
  var MESES = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro'];
  function mesAno(am) {
    if (!am) return null;
    var p = String(am).split('-');
    return p.length < 2 ? String(am) : MESES[+p[1] - 1] + ' de ' + p[0];
  }
  var edicoes = {};
  try { var el = document.getElementById('edicoes-dados'); if (el) edicoes = JSON.parse(el.textContent) || {}; } catch (e) { edicoes = {}; }
  // Se a página não trouxe as edições, a data vem dos próprios dados carregados.
  function refCnpj() {
    return edicoes.cnpj || (window.TERRITORIAL && TERRITORIAL.competencia) || (window.SETORES && SETORES.competencia) ||
      (window.DADOS && DADOS.resumo && DADOS.resumo.competencia_cnpj) || null;
  }
  function refRais() { return edicoes.rais || (window.EMPREGO && EMPREGO.ano_rais) || (window.SETORES && SETORES.ano_rais) || null; }
  function refCaged() {
    if (edicoes.caged) return edicoes.caged;
    var m = window.EMPREGO && EMPREGO.caged && EMPREGO.caged.meses;
    if (m && m.length) return m[m.length - 1][0];
    return (window.SETORES && SETORES.caged_periodo && SETORES.caged_periodo[1]) || null;
  }
  var FONTES = {
    cnpj: { nome: 'Cadastro Nacional da Pessoa Jurídica (Receita Federal)', ref: function () { var r = mesAno(refCnpj()); return r ? 'edição de ' + r : null; } },
    rais: { nome: 'RAIS (Ministério do Trabalho e Emprego)', ref: function () { var r = refRais(); return r ? 'vínculos ativos em 31/12/' + r : null; } },
    caged: { nome: 'Novo CAGED (Ministério do Trabalho e Emprego)', ref: function () { var r = mesAno(refCaged()); return r ? 'movimento até ' + r : null; } },
    censo: { nome: 'Censo Demográfico (IBGE)', ref: function () { return edicoes.censo ? 'Censo ' + edicoes.censo : null; } },
    malha: { nome: 'Limites oficiais dos bairros de Porto Alegre', ref: function () { return edicoes.malha ? 'malha de ' + edicoes.malha : null; } },
    cnefe: { nome: 'Cadastro Nacional de Endereços para Fins Estatísticos (IBGE)', ref: function () { return 'endereços do Censo ' + (edicoes.censo || '2022'); } }
  };

  // ------------------------------------------------------------------ definições
  // t: título; f: fontes; m: o que mede; c: como é calculado; k: cuidado ao ler; a: âncora na página Metodologia.
  var MEI_CUIDADO = 'A separação dos MEI é uma estimativa pela atividade registrada (CNAE). Estar numa atividade típica de serviço a empresas é um indício de possível pejotização, não uma certeza; estar fora dela não prova que o MEI seja um negócio próprio.';
  var ENDERECO = 'O bairro é o do endereço no cadastro: MEI costuma registrar a casa do dono e muitas empresas usam o endereço do contador.';
  var ATIVO = 'Um CNPJ ativo não garante que o negócio esteja funcionando: empresas paradas seguem ativas até a Receita agir.';
  var BAIRRO_RAIS = 'O bairro do emprego vem do CEP do estabelecimento; só entram CEPs inteiros num bairro, então parte dos vínculos da cidade fica sem bairro.';
  var DEF = {
    // Empresas (cadastro de CNPJ)
    empresas: { t: 'Empresas ativas', f: ['cnpj'], m: 'Estabelecimentos (matriz e filiais) com natureza jurídica empresarial e situação ativa.', c: 'Contagem dos estabelecimentos ativos na edição do cadastro, sem condomínios, entidades sem fins lucrativos, órgãos públicos e holdings.', k: ATIVO + ' ' + ENDERECO, a: 'empresa' },
    empresasMil: { t: 'Empresas por mil moradores', f: ['cnpj', 'censo'], m: 'Quantas empresas ativas há no bairro para cada mil moradores.', c: 'Empresas ativas ÷ moradores do Censo × 1.000.', k: 'Bairros de comércio e escritórios, com poucos moradores, aparecem com números altos: isso mede polo de trabalho, não oferta para quem mora lá. ' + ENDERECO, a: 'moradores-renda' },
    aberturas: { t: 'Aberturas nos últimos 12 meses', f: ['cnpj'], m: 'Empresas que começaram a funcionar nos 12 meses até a edição do cadastro.', c: 'Contagem pela data de início de atividade do estabelecimento.', k: 'Abrir um CNPJ não quer dizer que o negócio começou a operar de fato.', a: 'aberturas-saidas' },
    aberturasAno: { t: 'Aberturas no ano', f: ['cnpj'], m: 'Empresas abertas no último ano completo.', c: 'Contagem pela data de início de atividade, de 1º de janeiro a 31 de dezembro.', k: 'O ano corrente ainda está em curso e não entra.', a: 'aberturas-saidas' },
    idadeMedia: { t: 'Idade média das empresas', f: ['cnpj'], m: 'Há quanto tempo, em média, as empresas ativas existem.', c: 'Média do tempo entre a data de início de atividade e a data da edição do cadastro.', k: 'Empresas paradas que seguem ativas puxam a idade para cima.', a: 'aberturas-saidas' },
    meiNegocio: { t: 'MEI fora das atividades típicas de serviço a empresas (estimativa pela CNAE)', f: ['cnpj'], m: 'Parte das empresas ativas que são MEI em atividades que não estão na lista de serviço a empresas (comércio, alimentação, beleza, reparos, obras e demais).', c: 'MEI ativos (pelas datas de opção e exclusão do Simples) menos os MEI em atividades típicas de serviço a empresas, em % das empresas ativas.', k: MEI_CUIDADO, a: 'tipos-mei' },
    meiServico: { t: 'MEI em atividades típicas de serviço a empresas (estimativa pela CNAE)', f: ['cnpj'], m: 'Parte das empresas ativas que são MEI em atividades típicas de quem trabalha de forma contínua para um contratante ou por aplicativo.', c: 'MEI ativos cuja subclasse CNAE está na lista da metodologia, em % das empresas ativas.', k: MEI_CUIDADO + ' A Receita não informa para quem o MEI trabalha.', a: 'lista-mei-servico' },
    mei: { t: 'Parte de MEI', f: ['cnpj'], m: 'Parte das empresas ativas do setor que são MEI.', c: 'MEI ativos ÷ empresas ativas. Entre parênteses, a parte em atividades típicas de serviço a empresas.', k: MEI_CUIDADO, a: 'tipos-mei' },
    simples: { t: 'Micro e pequenas no Simples (fora o MEI)', f: ['cnpj'], m: 'Parte das empresas ativas optantes pelo Simples Nacional que não são MEI.', c: 'Optantes do Simples na data da edição (pelas datas de opção e exclusão) menos os MEI, em % das empresas ativas.', k: 'A Receita guarda só o último período de opção de cada empresa.', a: 'tipos-negocio' },
    cresc: { t: 'Crescimento médio das empresas por ano', f: ['cnpj'], m: 'Quanto o número de empresas ativas cresceu, em média, a cada ano.', c: 'Taxa anual composta entre as empresas ativas no fim do ano inicial e no fim do último ano completo.', k: 'Limpezas do cadastro feitas pela Receita em lote derrubam o estoque num ano só. No mapa, só bairros com 30 empresas ou mais.', a: 'aberturas-saidas' },
    taxaEnc: { t: 'Encerramentos declarados (% das empresas)', f: ['cnpj'], m: 'Ritmo de fechamento pedido pela própria empresa.', c: 'Encerramentos declarados no último ano completo ÷ empresas ativas no fim do ano anterior.', k: 'Não inclui baixas de ofício e inaptidões, que a Receita faz em lote para empresas paradas há anos.', a: 'aberturas-saidas' },
    encerramentos: { t: 'Encerramentos declarados', f: ['cnpj'], m: 'Baixas pedidas pela empresa (liquidação, baixa simplificada, falência, óbito do MEI).', c: 'Contagem pela data da situação cadastral, com o motivo classificado como encerramento.', k: 'É o sinal mais limpo de fechamento, mas parte dos negócios fecha sem dar baixa.', a: 'aberturas-saidas' },
    saidasAdm: { t: 'Saídas administrativas', f: ['cnpj'], m: 'Baixas de ofício, inaptidões, suspensões e nulidades feitas pela Receita.', c: 'Contagem pela data da situação cadastral, com o motivo classificado como administrativo.', k: 'A Receita age em lote sobre empresas já paradas: picos não indicam crise no período.', a: 'aberturas-saidas' },
    saldo: { t: 'Saldo do cadastro', f: ['cnpj'], m: 'Aberturas menos todas as saídas do cadastro no último ano completo.', c: 'Aberturas − (encerramentos + saídas administrativas + reorganizações).', k: 'As saídas administrativas em lote pesam muito em alguns anos.', a: 'aberturas-saidas' },
    portes: { t: 'Empresas por porte', f: ['cnpj'], m: 'Como as empresas ativas se dividem por porte declarado à Receita.', c: 'Contagem pelo campo de porte do cadastro (MEI, microempresa, pequeno porte, demais).', k: 'O porte é declarado pela empresa e nem sempre é atualizado quando ela cresce.', a: 'tipos-negocio' },
    idades: { t: 'Idade das empresas', f: ['cnpj'], m: 'Quantas empresas ativas têm menos de 2, de 2 a 5, de 5 a 10 e mais de 10 anos.', c: 'Tempo desde a data de início de atividade até a edição do cadastro.', k: ATIVO, a: 'aberturas-saidas' },
    secoes: { t: 'Setores com mais empresas', f: ['cnpj'], m: 'As grandes áreas da economia (seções da CNAE) com mais empresas ativas.', c: 'Contagem pela atividade principal do estabelecimento, agrupada na seção da CNAE 2.0.', k: 'Só a atividade principal conta; atividades secundárias ficam de fora.', a: 'setores' },
    atividades: { t: 'Atividades mais comuns', f: ['cnpj'], m: 'As subclasses da CNAE com mais empresas ativas no bairro.', c: 'Contagem pela atividade principal do estabelecimento.', k: ENDERECO, a: 'setores' },
    atvIgual: { t: 'Empresas com a mesma atividade', f: ['cnpj'], m: 'Empresas ativas com a mesma subclasse CNAE da atividade escolhida.', c: 'Contagem pela atividade principal, por bairro.', k: 'Descreve onde a atividade está; não é recomendação de onde abrir. ' + ENDERECO, a: 'setores' },
    atvParecida: { t: 'Empresas parecidas', f: ['cnpj'], m: 'Empresas ativas do mesmo grupo da CNAE (3 primeiros dígitos) da atividade escolhida.', c: 'Contagem pela atividade principal, por bairro, sem as de mesma subclasse.', k: 'Atividades do mesmo grupo podem atender públicos bem diferentes.', a: 'setores' },
    compararBairros: { t: 'Comparar bairros (até 4)', f: ['cnpj', 'censo', 'rais'], m: 'Os indicadores de até 4 bairros lado a lado, com a cidade como referência.', c: 'Mesmos cálculos da ficha de cada bairro. Cada bairro ganha uma letra (A a D) e uma cor, no mapa e na tabela; com 3 ou 4 bairros, ▲ e ▼ marcam o maior e o menor valor de cada linha entre os escolhidos.', k: 'Maior não quer dizer melhor: a tabela descreve os bairros, não é ranking nem indicação de onde abrir. ' + ENDERECO, a: 'comparar-bairros' },
    atividadesEscolhidas: { t: 'Atividades escolhidas (até 4)', f: ['cnpj'], m: 'As atividades (subclasses da CNAE) que o mapa mostra bairro a bairro e que a tabela compara lado a lado na cidade.', c: 'Escolha até 4 pelo nome ou pelo código CNAE; cada uma ganha um número e uma cor. No mapa, pinte por uma delas de cada vez no seletor "Pintar o mapa por".', k: 'Descreve onde as atividades estão e como andam na cidade; não é ranking de bairros nem recomendação de onde abrir. ' + ENDERECO, a: 'comparar-atividades' },
    atvCidade: { t: 'Empresas ativas com a mesma atividade, na cidade', f: ['cnpj'], m: 'Quantas empresas ativas têm a atividade escolhida como principal em Porto Alegre.', c: 'Soma, em todos os bairros, das empresas ativas com a mesma subclasse CNAE; na coluna Cidade, todas as empresas com bairro identificado.', k: 'Empresas sem bairro identificado ficam de fora. ' + ATIVO, a: 'comparar-atividades' },
    atvGrupo: { t: 'Grupo da CNAE', f: ['cnpj'], m: 'O grupo (3 primeiros dígitos da CNAE) a que pertence a atividade escolhida.', c: 'Os números abaixo desta linha são do grupo inteiro, na cidade: o painel não guarda aberturas, encerramentos, MEI, sobrevivência e empregos por subclasse.', k: 'Atividades do mesmo grupo mostram os mesmos números, e um grupo pode juntar negócios bem diferentes.', a: 'comparar-atividades' },
    atvAberturas: { t: 'Aberturas do grupo no ano', f: ['cnpj'], m: 'Empresas do grupo da atividade abertas no último ano completo, na cidade.', c: 'Contagem pela data de início de atividade, de 1º de janeiro a 31 de dezembro; inclui empresas sem bairro identificado.', k: 'Abrir um CNPJ não quer dizer que o negócio começou a operar de fato.', a: 'comparar-atividades' },
    atvEncerramentos: { t: 'Encerramentos declarados do grupo no ano', f: ['cnpj'], m: 'Baixas pedidas pelas empresas do grupo da atividade no último ano completo; entre parênteses, em % das empresas ativas no fim do ano anterior.', c: 'Contagem pela data da situação cadastral, com o motivo classificado como encerramento.', k: 'Não inclui baixas de ofício e inaptidões feitas pela Receita em lote; parte dos negócios fecha sem dar baixa.', a: 'comparar-atividades' },
    atvSobrev: { t: 'Sobrevivência do grupo em 3 anos', f: ['cnpj'], m: 'De cada 100 empresas do grupo abertas desde 2019, quantas seguiam ativas 3 anos depois, na cidade inteira.', c: 'Todas as coortes que já completaram 3 anos somadas, MEI e demais juntos; sem dado com menos de 20 empresas acompanhadas.', k: 'Saídas administrativas contam como fechamento, então é um piso. Só na cidade: não há sobrevivência por atividade em cada bairro.', a: 'comparar-atividades' },
    estoque: { t: 'Empresas ativas no fim de cada ano', f: ['cnpj'], m: 'O número de empresas ativas em 31 de dezembro de cada ano; o último ponto é a edição do cadastro.', c: 'Empresa ativa na data: aberta antes e sem saída do cadastro até ela.', k: 'Empresas que voltaram a ficar ativas depois de uma baixa aparecem pela situação atual.', a: 'aberturas-saidas' },
    fluxo: { t: 'Aberturas e saídas, por motivo', f: ['cnpj'], m: 'Aberturas e saídas do cadastro a cada ano, com as saídas separadas pelo motivo.', c: 'Aberturas pela data de início; saídas pela data da situação cadastral e o motivo da tabela da Receita.', k: 'Saídas administrativas em lote não indicam crise no ano em que aparecem.', a: 'aberturas-saidas' },
    taxas: { t: 'Ritmo de aberturas e encerramentos', f: ['cnpj'], m: 'Aberturas e encerramentos em proporção ao tamanho do estoque.', c: 'Aberturas (ou encerramentos declarados) no ano ÷ empresas ativas no fim do ano anterior.', k: 'O total de saídas oscila com as limpezas do cadastro.', a: 'aberturas-saidas' },
    variacao: { t: 'Variação do ano', f: ['cnpj'], m: 'Quanto o número de empresas ativas variou em relação ao fim do ano anterior.', c: '(Ativas no fim do ano ÷ ativas no fim do ano anterior − 1) × 100.', k: 'O ano corrente compara a edição do cadastro com dezembro anterior: ainda é parcial.', a: 'aberturas-saidas' },
    tabelaAnos: { t: 'Números por ano', f: ['cnpj'], m: 'As séries anuais dos gráficos em tabela.', c: 'Mesmos cálculos dos gráficos acima.', k: 'O ano corrente é parcial.', a: 'aberturas-saidas' },
    tipos: { t: 'Empresas ativas por tipo', f: ['cnpj'], m: 'Empresas ativas no fim de cada ano, separadas em MEI (fora e dentro das atividades de serviço a empresas), Simples e demais.', c: 'Regime em cada data pelas datas de opção e exclusão do Simples e do MEI; o tipo de MEI pela subclasse CNAE.', k: MEI_CUIDADO, a: 'tipos-negocio' },
    pesoTipo: { t: 'Peso de cada tipo', f: ['cnpj'], m: 'Cada tipo de empresa em % das empresas ativas.', c: 'Empresas do tipo ÷ empresas ativas, no fim de cada ano.', k: MEI_CUIDADO, a: 'tipos-negocio' },
    meiFluxo: { t: 'MEI: entradas, crescimento e fechamentos', f: ['cnpj'], m: 'Quantos MEI abrem, quantos saem do MEI e seguem ativos, e quantos fecham.', c: 'Saída do MEI com a empresa ativa por pelo menos 90 dias conta como “saiu do MEI e seguiu ativa”.', k: 'Sair do MEI pode ser crescimento ou só mudança de regime; a Receita guarda só o último período de opção.', a: 'aberturas-saidas' },
    meiNasce: { t: 'Quem abre já como MEI', f: ['cnpj'], m: 'Parte das aberturas do ano que já nasceram MEI.', c: 'Aberturas com opção pelo MEI no mesmo ano ÷ aberturas do ano.', k: 'A opção pelo MEI pode ser feita depois da abertura.', a: 'tipos-negocio' },
    sobrevivencia: { t: 'Sobrevivência das empresas', f: ['cnpj'], m: 'De cada 100 empresas abertas num ano, quantas seguiam ativas 1, 2, 3 e 5 anos depois.', c: 'Coortes por ano de abertura desde 2019; só horizontes já completos na edição do cadastro.', k: 'Saídas administrativas contam como fechamento, então é um piso; empresas paradas mas ativas contam como sobreviventes.', a: 'aberturas-saidas' },
    sobrevMei: { t: 'Sobrevivência: MEI e demais', f: ['cnpj'], m: 'A sobrevivência separando quem abriu como MEI.', c: 'Todas as coortes desde 2019 somadas, por horizonte.', k: 'MEI parados costumam ser baixados de ofício mais tarde, o que mexe nas taxas.', a: 'aberturas-saidas' },
    sobrevSetor: { t: 'Sobrevivência por setor', f: ['cnpj'], m: 'A sobrevivência das empresas de cada setor.', c: 'Todas as coortes desde 2019 somadas; setor com menos de 30 empresas acompanhadas fica sem dado.', k: 'Empresas sem bairro identificado entram no total da cidade.', a: 'setores' },
    bairrosEmpresas: { t: 'Bairro a bairro', f: ['cnpj', 'censo'], m: 'Os principais números de empresas de cada bairro lado a lado.', c: 'Mesmos cálculos dos indicadores; percentuais sobre as empresas ativas do bairro.', k: ENDERECO, a: 'empresa' },
    setoresFortes: { t: 'Setores mais fortes', f: ['cnpj'], m: 'Os cinco setores com mais empresas em cada um dos maiores bairros escolhidos.', c: 'Empresas da seção CNAE ÷ empresas ativas do bairro.', k: 'Descreve a mistura de atividades; não diz onde há espaço para um negócio novo.', a: 'setores' },
    // Moradores (Censo)
    pop: { t: 'Moradores', f: ['censo'], m: 'Pessoas residentes no bairro.', c: 'Soma dos setores censitários do bairro; setor sem bairro conhecido é dividido pela área.', k: 'É a população de 2022; bairros que cresceram depois disso aparecem menores.', a: 'moradores-renda' },
    dom: { t: 'Domicílios ocupados', f: ['censo'], m: 'Domicílios particulares ocupados no bairro.', c: 'Soma dos setores censitários do bairro.', k: 'Dado de 2022.', a: 'moradores-renda' },
    densidade: { t: 'Moradores por km²', f: ['censo', 'malha'], m: 'Quantas pessoas moram em cada km² do bairro.', c: 'Moradores ÷ área oficial do bairro.', k: 'Bairros com parques, morros ou áreas rurais grandes aparecem pouco densos.', a: 'moradores-renda' },
    // Emprego formal (RAIS)
    vinculos: { t: 'Empregos formais', f: ['rais'], m: 'Vínculos de emprego formal ativos em 31 de dezembro, no local de trabalho.', c: 'Contagem dos vínculos ativos no fim do ano; no bairro, pelo CEP do estabelecimento.', k: 'Não inclui informais nem conta própria. ' + BAIRRO_RAIS, a: 'emprego-renda' },
    vinculosPublicos: { t: 'Vínculos na administração pública', f: ['rais'], m: 'Parte dos empregos formais em órgãos e entidades públicas.', c: 'Vínculos de natureza jurídica pública ÷ todos os vínculos.', k: 'Numa capital, os servidores puxam a remuneração média para cima.', a: 'emprego-renda' },
    empregadores: { t: 'Empregadores', f: ['rais'], m: 'Estabelecimentos com pelo menos um empregado formal.', c: 'Contagem dos estabelecimentos da RAIS com algum vínculo ativo em 31/12.', k: 'É o melhor sinal de que uma empresa funciona, mas negócios sem empregados ficam de fora.', a: 'emprego-renda' },
    privados: { t: 'Empregos fora da administração pública', f: ['rais'], m: 'Parte dos empregos do bairro em empresas e entidades privadas.', c: 'Vínculos privados ÷ vínculos do bairro.', k: BAIRRO_RAIS, a: 'emprego-renda' },
    remMediana: { t: 'Remuneração mediana', f: ['rais'], m: 'O valor que divide os vínculos ao meio: metade ganha menos, metade ganha mais.', c: 'Mediana da remuneração média mensal do ano de cada vínculo.', k: 'Valores do ano da RAIS, sem correção pela inflação.', a: 'emprego-renda' },
    remMediaCidade: { t: 'Remuneração média', f: ['rais'], m: 'Quanto ganha, em média, um vínculo formal.', c: 'Média da remuneração média mensal do ano de cada vínculo.', k: 'Poucos salários altos puxam a média para cima; compare com a mediana.', a: 'emprego-renda' },
    gini: { t: 'Índice de Gini da remuneração', f: ['rais'], m: 'Desigualdade entre os salários formais (0 = todos iguais, 1 = máxima).', c: 'Gini calculado sobre a remuneração média mensal de cada vínculo.', k: 'Mede só o emprego formal, não a renda das famílias.', a: 'emprego-renda' },
    p90p10: { t: 'Topo frente à base', f: ['rais'], m: 'Quantas vezes o salário dos 10% que mais ganham supera o dos 10% que menos ganham.', c: 'Percentil 90 ÷ percentil 10 da remuneração dos vínculos.', k: 'Mede só o emprego formal.', a: 'emprego-renda' },
    empregosMorador: { t: 'Empregos formais por 100 moradores', f: ['rais', 'censo'], m: 'Polos de trabalho (acima de 100) e bairros-dormitório (perto de zero).', c: 'Vínculos no bairro ÷ moradores × 100; bairros com menos de 500 moradores ficam de fora.', k: BAIRRO_RAIS + ' Os anos da RAIS e do Censo são diferentes.', a: 'emprego-renda' },
    remMedia: { t: 'Remuneração esperada dos empregos do bairro', f: ['rais'], m: 'Quanto pagariam, em média, os empregos do bairro pela mistura de atividades e portes.', c: 'Médias da cidade por atividade e porte, ponderadas pelos vínculos do bairro.', k: 'É estimativa, não o salário observado no bairro. ' + BAIRRO_RAIS, a: 'emprego-renda' },
    perfil: { t: 'Perfil dos trabalhadores', f: ['rais'], m: 'Como os vínculos formais da cidade se dividem por sexo, idade, escolaridade e tempo no emprego.', c: 'Contagem dos vínculos ativos em 31/12 por categoria.', k: 'Só a cidade inteira; não está separado por bairro.', a: 'emprego-renda' },
    remComp: { t: 'Com e sem a administração pública', f: ['rais'], m: 'Remuneração e desigualdade com e sem os servidores públicos.', c: 'Mesmas medidas calculadas sobre todos os vínculos e só sobre os privados.', k: 'Para quem vai contratar, a referência é a linha sem a administração pública.', a: 'emprego-renda' },
    faixasSm: { t: 'Quanto ganham, em salários mínimos', f: ['rais'], m: 'Vínculos por faixa de remuneração, em salários mínimos.', c: 'Remuneração média do ano de cada vínculo ÷ salário mínimo do ano.', k: 'Quem trabalhou só parte do ano entra pela média dos meses trabalhados.', a: 'emprego-renda' },
    remSexo: { t: 'Remuneração por sexo', f: ['rais'], m: 'Média e mediana da remuneração de homens e mulheres.', c: 'Sobre a remuneração média mensal de cada vínculo.', k: 'A diferença mistura ocupação, setor, jornada e tempo de casa; não é a diferença para o mesmo trabalho.', a: 'emprego-renda' },
    remTempo: { t: 'Remuneração por tempo no emprego', f: ['rais'], m: 'Remuneração média conforme o tempo no mesmo emprego.', c: 'Média da remuneração dos vínculos de cada faixa de tempo.', k: 'Tempo de casa e idade andam juntos.', a: 'emprego-renda' },
    remSetor: { t: 'Remuneração por setor', f: ['rais'], m: 'Remuneração média e mediana dos vínculos de cada grande área da economia.', c: 'Pela atividade do estabelecimento empregador.', k: 'Setores com muitos servidores têm médias altas.', a: 'emprego-renda' },
    vinculosSetor: { t: 'Vínculos formais por setor', f: ['rais'], m: 'Empregos formais em cada grande área da economia.', c: 'Vínculos ativos em 31/12 pela seção CNAE do estabelecimento.', k: 'Terceirizados aparecem no setor da empresa que os contrata, não onde trabalham.', a: 'emprego-renda' },
    vinculosBairro: { t: 'Vínculos formais por bairro', f: ['rais'], m: 'Os bairros com mais empregos formais, no local de trabalho.', c: 'Vínculos dos estabelecimentos com CEP inteiro dentro do bairro.', k: BAIRRO_RAIS, a: 'emprego-renda' },
    bairrosEmprego: { t: 'Emprego bairro a bairro', f: ['rais', 'censo'], m: 'Empregos, empregadores, remuneração esperada e empregos por morador de cada bairro.', c: 'Mesmos cálculos dos indicadores de bairro.', k: BAIRRO_RAIS, a: 'emprego-renda' },
    // Movimento do emprego (CAGED)
    admDeslig: { t: 'Admissões e desligamentos por mês', f: ['caged'], m: 'Contratações e desligamentos com carteira a cada mês.', c: 'Soma das movimentações declaradas no Novo CAGED, pelo município do estabelecimento.', k: 'Declarações fora do prazo entram em meses seguintes e mudam os números recentes.', a: 'caged' },
    saldoMes: { t: 'Saldo de empregos no mês', f: ['caged'], m: 'Quantos empregos com carteira foram criados (ou perdidos) no mês.', c: 'Admissões − desligamentos.', k: 'Dezembro e as safras têm efeito sazonal forte; compare com o mesmo mês de outros anos ou use 12 meses.', a: 'caged' },
    saldo12: { t: 'Saldo de empregos em 12 meses', f: ['caged'], m: 'Empregos com carteira criados (ou perdidos) nos últimos 12 meses.', c: 'Soma das admissões menos desligamentos dos 12 meses até o mês indicado.', k: 'Não inclui informais nem servidores estatutários.', a: 'caged' },
    crescEmprego: { t: 'Crescimento do emprego em 12 meses', f: ['caged', 'rais'], m: 'O saldo dos últimos 12 meses em relação ao estoque de empregos.', c: 'Saldo de 12 meses do CAGED ÷ vínculos privados da RAIS.', k: 'As duas bases têm datas diferentes; é uma ordem de grandeza.', a: 'caged' },
    tabelaCaged: { t: 'Números por mês', f: ['caged'], m: 'Admissões, desligamentos e saldo de cada mês.', c: 'Mesmos números dos gráficos.', k: 'Os meses mais recentes ainda recebem declarações atrasadas.', a: 'caged' },
    salarioAdmissao: { t: 'Salário mediano de admissão', f: ['caged'], m: 'O salário que divide ao meio quem foi contratado com carteira nos últimos 12 meses.', c: 'Mediana do salário declarado nas admissões, sem trabalho intermitente e sem valores abaixo de R$ 300 ou acima de R$ 200 mil.', k: 'É o salário de entrada, que costuma ser menor que o de quem já está empregado.', a: 'setores' },
    cagedSetor: { t: 'Saldo de empregos por setor', f: ['caged'], m: 'Empregos criados ou perdidos em cada grande área nos últimos 12 meses.', c: 'Admissões − desligamentos dos 12 meses, pela seção CNAE do estabelecimento.', k: 'Terceirizados aparecem no setor da empresa que contrata.', a: 'caged' },
    // Cruzamentos
    semEmpregado: { t: 'Empresas sem empregado declarado', f: ['cnpj', 'rais'], m: 'Ordem de grandeza das empresas que não declararam empregados.', c: '(Empresas ativas no cadastro − empregadores da RAIS) ÷ empresas ativas.', k: 'As duas bases têm datas diferentes; é só uma ordem de grandeza.', a: 'emprego-renda' },
    correlacao: { t: 'Correlação entre bairros', f: ['cnpj', 'rais', 'censo'], m: 'O quanto duas medidas andam juntas entre os bairros (−1 a 1).', c: 'Correlação de Pearson entre os bairros com as duas medidas (empresas e empregos em escala logarítmica).', k: 'Correlação não é causa.', a: 'emprego-renda' },
    cruzEmpresas: { t: 'Empresas ativas × vínculos formais', f: ['cnpj', 'rais'], m: 'Cada bairro pelo número de empresas e de empregos formais.', c: 'Empresas ativas do cadastro e vínculos da RAIS pelo CEP; eixos em escala logarítmica.', k: BAIRRO_RAIS, a: 'emprego-renda' },
    cruzRenda: { t: 'Renda dos moradores × remuneração dos empregos', f: ['censo', 'rais'], m: 'Compara quem mora no bairro com os empregos que estão nele.', c: 'Renda média do responsável pelo domicílio (Censo) e remuneração esperada dos empregos (RAIS).', k: 'Bases e anos diferentes; quem trabalha no bairro em geral não mora nele.', a: 'moradores-renda' },
    // Conjuntura
    leitura: { t: 'Leitura do momento', f: ['caged', 'cnpj'], m: 'Frases automáticas sobre os números mais recentes.', c: 'Comparações de somas de 12 meses com os 12 meses anteriores.', k: 'É descritiva, feita por regras simples; não é previsão.', a: 'caged' },
    aberturas12: { t: 'Empresas abertas em 12 meses', f: ['cnpj'], m: 'Empresas que começaram a funcionar nos últimos 12 meses completos.', c: 'Soma mensal pela data de início de atividade.', k: 'Abrir um CNPJ não quer dizer que o negócio começou a operar de fato.', a: 'aberturas-saidas' },
    aberturasVar: { t: 'Aberturas frente aos 12 meses anteriores', f: ['cnpj'], m: 'Se o ritmo de abertura acelerou ou desacelerou.', c: '(Aberturas dos últimos 12 meses ÷ aberturas dos 12 meses anteriores − 1) × 100.', k: 'Mudanças de regra (por exemplo, no MEI) mudam o ritmo de abertura.', a: 'aberturas-saidas' },
    desenq: { t: 'MEI que saíram do MEI e seguiram ativas', f: ['cnpj'], m: 'MEI que deixaram o regime e continuaram ativos por pelo menos 90 dias.', c: 'Contagem pela data de exclusão do MEI.', k: 'Em geral é crescimento ou mudança de regime, mas a Receita guarda só o último período de opção.', a: 'aberturas-saidas' },
    aberturasMes: { t: 'Aberturas de empresas por mês', f: ['cnpj'], m: 'Empresas que começaram a funcionar em cada mês, separando as que nasceram MEI.', c: 'Contagem pela data de início de atividade; linha: média dos últimos 12 meses.', k: 'O mês da edição do cadastro ainda pode estar incompleto.', a: 'aberturas-saidas' },
    saidasMes: { t: 'Saídas do cadastro por mês e motivo', f: ['cnpj'], m: 'Encerramentos pedidos, saídas administrativas e reorganizações a cada mês.', c: 'Pela data da situação cadastral e o motivo da tabela da Receita.', k: 'Picos de saída administrativa são limpeza do cadastro, não crise.', a: 'aberturas-saidas' },
    tabelaMensal: { t: 'Números por mês', f: ['caged', 'cnpj'], m: 'Os números mensais de emprego e de empresas em tabela.', c: 'Mesmos cálculos dos gráficos.', k: 'Os meses mais recentes ainda podem mudar.', a: 'caged' },
    // Setores
    setorAtivas: { t: 'Empresas ativas do setor', f: ['cnpj'], m: 'Empresas ativas do grupo da CNAE (3 primeiros dígitos) na cidade.', c: 'Contagem pela atividade principal; o percentual é sobre todas as empresas da cidade.', k: ATIVO, a: 'setores' },
    setorCresc: { t: 'Crescimento médio do setor por ano', f: ['cnpj'], m: 'Quanto o número de empresas do setor cresceu, em média, a cada ano.', c: 'Taxa anual composta nos cinco últimos anos completos; só setores com 30 empresas ou mais no início.', k: 'Limpezas do cadastro em lote derrubam o estoque num ano só.', a: 'setores' },
    setorAberturas: { t: 'Aberturas por ano, em média', f: ['cnpj'], m: 'Quantas empresas do setor abrem por ano.', c: 'Média das aberturas dos cinco últimos anos completos.', k: 'Abrir um CNPJ não quer dizer que o negócio começou a operar.', a: 'setores' },
    setorSv3: { t: 'Sobrevivência em 3 anos', f: ['cnpj'], m: 'De cada 100 empresas do setor abertas desde 2019, quantas seguiam ativas 3 anos depois.', c: 'Todas as coortes somadas; só com 20 empresas ou mais que completaram o prazo.', k: 'Saídas administrativas contam como fechamento, então é um piso.', a: 'setores' },
    setorIdade: { t: 'Idade média das empresas do setor', f: ['cnpj'], m: 'Há quanto tempo, em média, as empresas ativas do setor existem.', c: 'Média do tempo desde o início de atividade até a edição do cadastro.', k: 'Empresas paradas que seguem ativas puxam a idade para cima.', a: 'setores' },
    setorEmpregos: { t: 'Empregos formais do setor', f: ['rais'], m: 'Vínculos formais ativos em 31/12 no setor e quantos há por empregador.', c: 'Vínculos pela atividade do estabelecimento; por empregador = vínculos ÷ estabelecimentos com algum vínculo.', k: 'Terceirizados aparecem no setor da empresa que os contrata.', a: 'setores' },
    setorRem: { t: 'Remuneração mediana do setor', f: ['rais'], m: 'O salário mensal que divide ao meio os vínculos do setor.', c: 'Mediana da remuneração média mensal; só com 30 vínculos ou mais.', k: 'Valores do ano da RAIS, sem correção pela inflação.', a: 'setores' },
    setorSaldo: { t: 'Saldo de empregos do setor em 12 meses', f: ['caged'], m: 'Empregos com carteira criados ou perdidos no setor nos últimos 12 meses.', c: 'Admissões − desligamentos pela atividade do estabelecimento.', k: 'Declarações atrasadas mudam os meses mais recentes.', a: 'setores' },
    setorLeitura: { t: 'Leitura do setor', f: ['cnpj', 'rais', 'caged'], m: 'Frases automáticas comparando o setor com a cidade.', c: 'Regras simples sobre crescimento, sobrevivência, MEI, empregos e salários.', k: 'Só descreve: não indica onde abrir nem dá nota a setores.', a: 'setores' },
    setorEstoque: { t: 'Empresas ativas do setor no fim de cada ano', f: ['cnpj'], m: 'O estoque de empresas do setor em 31 de dezembro de cada ano.', c: 'Empresa ativa na data: aberta antes e sem saída do cadastro até ela.', k: 'O último ponto é a edição do cadastro, não dezembro.', a: 'setores' },
    setorFluxo: { t: 'Aberturas e encerramentos do setor', f: ['cnpj'], m: 'Aberturas, encerramentos pedidos e saídas administrativas por ano.', c: 'Pela data de início e pela data e motivo da situação cadastral.', k: 'Saídas administrativas em lote não indicam crise no ano.', a: 'aberturas-saidas' },
    setorSobrev: { t: 'Quantas sobrevivem no setor', f: ['cnpj'], m: 'De cada 100 empresas abertas desde 2019, quantas seguiam ativas 1, 2, 3 e 5 anos depois, separando quem abriu como MEI.', c: 'Todas as coortes somadas; linha tracejada: a cidade.', k: 'Saídas administrativas contam como fechamento, então é um piso.', a: 'setores' },
    setorMapa: { t: 'Onde o setor está', f: ['cnpj', 'censo'], m: 'Empresas do setor por mil moradores em cada bairro.', c: 'Empresas ativas do setor no bairro ÷ moradores × 1.000.', k: 'Bairros de comércio e escritórios, com poucos moradores, aparecem altos. ' + ENDERECO, a: 'setores' },
    setorBairros: { t: 'Bairros com mais empresas do setor', f: ['cnpj', 'censo'], m: 'Quantas empresas do setor há em cada bairro.', c: 'Contagem pela atividade principal; percentual sobre as empresas do setor com bairro identificado.', k: 'Descreve onde o setor está; não é recomendação de onde abrir. ' + ENDERECO, a: 'setores' },
    compararSetores: { t: 'Comparar setores', f: ['cnpj', 'rais', 'caged'], m: 'Os principais números de todos os setores com 30 empresas ou mais.', c: 'Mesmos cálculos do retrato de cada setor.', k: 'Só descreve; não é ranking de onde investir.', a: 'setores' },
    setorPorte: { t: 'Porte das empresas do setor', f: ['cnpj'], m: 'Como as empresas ativas do setor se dividem entre MEI, microempresa, pequeno porte e demais, ao lado da cidade.', c: 'MEI pelas datas de opção e exclusão do Simples; as demais pelo porte declarado à Receita (código da empresa, válido para todos os estabelecimentos dela).', k: 'O porte é declarado e nem sempre atualizado quando a empresa cresce; “demais” junta médias e grandes.', a: 'porte-capital' },
    setorCapital: { t: 'Capital social mediano do setor', f: ['cnpj'], m: 'O capital social que divide ao meio as empresas ativas do setor.', c: 'Mediana do capital social declarado da empresa (matriz e filiais herdam o da empresa), só com 30 empresas ou mais; o principal número deixa o MEI de fora.', k: 'Capital social é o valor registrado no contrato, não o investimento real nem o faturamento; empresas antigas costumam ter valores defasados.', a: 'porte-capital' },
    setorMassa: { t: 'Massa salarial mensal do setor', f: ['rais'], m: 'Quanto o setor paga por mês, somando todos os empregos formais.', c: 'Soma das remunerações médias mensais dos vínculos ativos em 31/12, pela atividade do estabelecimento; o percentual é sobre a massa da cidade.', k: 'Um mês típico do ano, sem 13º e sem correção pela inflação. Terceirizados entram no setor da empresa que os contrata.', a: 'massa-salarial' },
    massa: { t: 'Massa salarial mensal', f: ['rais'], m: 'Quanto os empregos formais da cidade pagam por mês, somados.', c: 'Soma das remunerações médias mensais dos vínculos ativos em 31/12 (com a administração pública).', k: 'Um mês típico do ano, sem 13º e sem correção pela inflação; não inclui informais nem conta própria.', a: 'massa-salarial' },
    massaSetor: { t: 'Massa salarial mensal por setor', f: ['rais'], m: 'Quanto cada grande área da economia paga por mês em salários formais.', c: 'Soma das remunerações médias mensais dos vínculos ativos em 31/12, pela seção CNAE do estabelecimento.', k: 'Setores com muitos servidores públicos pesam bastante; terceirizados aparecem no setor de quem contrata.', a: 'massa-salarial' },
    massaBairro: { t: 'Massa salarial estimada por bairro', f: ['rais'], m: 'Quanto pagam por mês, somados, os empregos formais localizados em cada bairro, por seção da CNAE.', c: 'Vínculos do bairro em cada seção × remuneração esperada pela mistura de atividades e portes (médias da cidade). O bairro vem do CEP do estabelecimento.', k: 'É estimativa, não o salário observado; mostra onde os salários são pagos, não onde moram os trabalhadores. ' + BAIRRO_RAIS + ' Não é indicação de onde abrir um negócio.', a: 'massa-salarial' },
    ocupacoes: { t: 'Ocupações que mais contrataram', f: ['caged'], m: 'As ocupações com mais admissões com carteira nos últimos 12 meses em Porto Alegre, com o saldo e o salário de entrada.', c: 'Admissões e desligamentos por código da CBO 2002 (MOV e FOR somam, EXC retira); salário mediano das admissões sem trabalho intermitente e entre R$ 300 e R$ 200 mil, só com 30 admissões ou mais.', k: 'O CAGED traz só o código da ocupação; o nome vem do dicionário da CBO 2002 do MTE e o do grande grupo, do primeiro dígito. Muita admissão pode ser só rotatividade alta: veja o saldo.', a: 'ocupacoes' },
    comparacaoEmprego: { t: 'Emprego: Porto Alegre, RS e Brasil', f: ['caged', 'rais'], m: 'O ritmo de criação de empregos com carteira em Porto Alegre comparado ao do estado e do país.', c: 'Saldo do CAGED nos 12 meses até cada mês ÷ vínculos CLT ativos em 31/12 na RAIS, com as mesmas regras nos três recortes.', k: 'O denominador é fixo no fim do ano da RAIS; a comparação mostra ritmo, não tamanho.', a: 'comparacao' },
    comparacaoAberturas: { t: 'Porto Alegre, RS e Brasil lado a lado', f: ['caged', 'rais', 'cnpj'], m: 'Saldo de empregos e aberturas de estabelecimentos em Porto Alegre, no RS e no Brasil.', c: 'Empregos: saldo do CAGED em 12 meses ÷ vínculos CLT da RAIS. Aberturas: todos os estabelecimentos do cadastro de CNPJ pela data de início, nos 12 meses até o mês anterior à edição; por 100 = aberturas ÷ estabelecimentos ativos na edição.', k: 'As aberturas contam todos os CNPJs (condomínios, entidades e órgãos incluídos), a mesma regra nos três recortes; por isso Porto Alegre aqui não bate com as “empresas” do resto do site.', a: 'comparacao' },
    renda: { t: 'Renda média do responsável pelo domicílio', f: ['censo'], m: 'Quanto ganha, em média, a pessoa responsável por cada domicílio do bairro.', c: 'Média do Censo nos setores censitários do bairro, ponderada pelos responsáveis.', k: 'É média: poucos domicílios de renda alta puxam o número para cima. Valores de 2022, sem correção pela inflação.', a: 'moradores-renda' },
    massaRenda: { t: 'Renda mensal somada dos responsáveis', f: ['censo'], m: 'O tamanho da renda de quem mora no bairro, somando os responsáveis pelos domicílios.', c: 'Responsáveis × renda média do responsável em cada setor censitário, somados no bairro.', k: 'Não inclui a renda dos outros moradores do domicílio; serve para comparar bairros, não é a renda total. Valores de 2022.', a: 'retrato-bairros' },
    bairroEmpregos: { t: 'Empregos formais privados no bairro', f: ['rais'], m: 'Vínculos formais em empresas e entidades privadas localizadas no bairro.', c: 'Vínculos ativos em 31/12 fora da administração pública, pelo CEP do estabelecimento.', k: BAIRRO_RAIS, a: 'emprego-renda' },
    enderecosComercio: { t: 'Endereços de comércio e serviços', f: ['cnefe'], m: 'Quantos endereços o recenseador registrou como estabelecimento de comércio ou serviço no bairro.', c: 'Contagem dos endereços com espécie "estabelecimento de outras finalidades" no cadastro de endereços do Censo, pelo setor censitário.', k: 'Conta endereços, não empresas: um prédio comercial pode ser um ou vários endereços. Retrato de 2022.', a: 'retrato-bairros' },
    comercioKm2: { t: 'Comércio e serviços por km²', f: ['cnefe', 'malha'], m: 'A concentração de endereços de comércio e serviços no território do bairro.', c: 'Endereços de comércio e serviços ÷ área oficial do bairro.', k: 'Bairros com parques, morros ou áreas rurais grandes aparecem com menos por km².', a: 'retrato-bairros' },
    equipKm2: { t: 'Escolas e unidades de saúde por km²', f: ['cnefe', 'malha'], m: 'A concentração de endereços de ensino e de saúde no bairro.', c: '(Endereços de ensino + de saúde) ÷ área oficial do bairro.', k: 'Conta endereços, não vagas nem atendimentos; uma escola grande vale o mesmo que uma pequena.', a: 'retrato-bairros' },
    aberturasMil: { t: 'Empresas abertas em 12 meses por mil moradores', f: ['cnpj', 'censo'], m: 'O ritmo de abertura de empresas em relação ao tamanho do bairro.', c: 'Aberturas dos últimos 12 meses ÷ moradores do Censo × 1.000; bairros com menos de 500 moradores ficam de fora.', k: ENDERECO, a: 'aberturas-saidas' },
    idosos: { t: 'Moradores com 60 anos ou mais', f: ['censo'], m: 'Parte dos moradores do bairro com 60 anos ou mais.', c: 'Moradores de 60 anos ou mais ÷ moradores com idade informada, nos setores censitários do bairro.', k: 'Dado de 2022.', a: 'retrato-bairros' },
    bairroLeitura: { t: 'Leitura do bairro', f: ['censo', 'cnefe', 'rais', 'cnpj'], m: 'Frases automáticas que descrevem o bairro e o comparam com a cidade.', c: 'Os mesmos números da página, comparados com a média da cidade; a posição conta só os bairros com o dado.', k: 'É descritiva, feita por regras simples. Não diz se vale a pena abrir um negócio no bairro.', a: 'retrato-bairros' },
    bairroPerfil: { t: 'O bairro comparado com a cidade', f: ['censo', 'cnefe', 'rais', 'cnpj'], m: 'Cada indicador do bairro com a média da cidade valendo 100.', c: 'Valor do bairro ÷ valor da cidade × 100; a cidade soma todos os bairros com o dado. A barra vai até 300.', k: 'Taxas por morador ficam de fora nos bairros com menos de 500 moradores.', a: 'retrato-bairros' },
    bairroMovimento: { t: 'Movimento de pessoas durante o dia', f: ['rais', 'censo', 'cnefe'], m: 'Se o bairro recebe gente de fora para trabalhar ou se os moradores saem para trabalhar em outros bairros.', c: 'Empregos formais por 100 moradores ÷ a mesma taxa da cidade: 2 vezes ou mais é polo de trabalho; entre 0,8 e 2, misto; abaixo de 0,8, mais residencial.', k: 'Não mede fluxo de pessoas, só a relação entre empregos e moradores. ' + BAIRRO_RAIS, a: 'retrato-bairros' },
    bairroIdade: { t: 'Idade dos moradores', f: ['censo'], m: 'Como os moradores do bairro se dividem por faixa de idade, ao lado da cidade.', c: 'Moradores de cada faixa ÷ moradores com idade informada, nos setores censitários do bairro.', k: 'Dado de 2022.', a: 'retrato-bairros' },
    bairroEconomia: { t: 'Do que vive o bairro', f: ['cnpj', 'rais'], m: 'O peso de cada grande área da economia (seção da CNAE) nas empresas ativas e nos empregos formais do bairro.', c: 'Empresas ativas e vínculos da seção ÷ total do bairro; aparecem as oito seções de maior peso.', k: 'Só por seção da CNAE, para não identificar negócios. ' + ENDERECO, a: 'retrato-bairros' },
    bairroEmpresas: { t: 'Empresas ativas no bairro', f: ['cnpj'], m: 'Quantas empresas ativas havia no bairro no fim de cada ano e quantas abriram no ano.', c: 'Estoque no fim de cada ano e aberturas pela data de início; o último ponto é a edição mais recente do cadastro.', k: ATIVO + ' ' + ENDERECO, a: 'aberturas-saidas' },
    bairrosTabela: { t: 'Todos os bairros', f: ['censo', 'cnefe', 'rais', 'cnpj'], m: 'Os principais números de cada bairro lado a lado.', c: 'Mesmos cálculos dos indicadores do retrato.', k: 'Ordenar a tabela compara bairros; não é ranking de onde abrir um negócio.', a: 'retrato-bairros' },
    nenhum: { t: 'Sem cores', f: [], m: 'O mapa mostra só os limites dos bairros.', c: 'Escolha um indicador para colorir os bairros.', k: 'Bairros sem dado ficam sem cor.', a: 'datas-fontes' }
  };
  // Nomes usados nos seletores de mapa de cada página.
  var ALIAS = { ativas: 'empresas', idade: 'idadeMedia', meiNeg: 'meiNegocio', meiSrv: 'meiServico' };

  function esc(s) { return String(s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  // Chaves com sufixo (por exemplo atvIgual_5611201, uma camada do mapa por atividade) usam a definição da parte antes do _.
  function def(chave) { var k = ALIAS[chave] || chave; return DEF[k] || DEF[String(k).split('_')[0]] || null; }

  var Info = window.Info = { DEF: DEF, FONTES: FONTES };
  Info.b = function (chave) {
    var d = def(chave);
    if (!d) return '';
    return '<button type="button" class="info-i" data-info="' + esc(chave) + '" aria-haspopup="dialog" aria-expanded="false" aria-label="Sobre: ' + esc(d.t) + '">i</button>';
  };

  // ------------------------------------------------------------------ popover
  var pop = document.createElement('div');
  pop.className = 'info-pop';
  pop.id = 'info-pop';
  pop.setAttribute('role', 'dialog');
  pop.setAttribute('aria-labelledby', 'info-pop-titulo');
  pop.hidden = true;
  document.body.appendChild(pop);
  var aberto = null;

  function conteudo(d) {
    var fontes = d.f.map(function (k) {
      var f = FONTES[k], r = f.ref();
      return '<li>' + esc(f.nome) + (r ? ' · <span class="info-ref">' + esc(r) + '</span>' : ' · <span class="info-ref">data sem informação</span>') + '</li>';
    }).join('');
    return '<div class="info-cab"><h2 id="info-pop-titulo">' + esc(d.t) + '</h2><button type="button" class="info-fechar" aria-label="Fechar">×</button></div>' +
      '<dl>' +
      (fontes ? '<dt>Fonte e data de referência</dt><dd><ul>' + fontes + '</ul></dd>' : '') +
      '<dt>O que mede</dt><dd>' + esc(d.m) + '</dd>' +
      '<dt>Como é calculado</dt><dd>' + esc(d.c) + '</dd>' +
      '<dt>Cuidado ao ler</dt><dd>' + esc(d.k) + '</dd>' +
      '</dl><a class="info-link" href="metodologia#' + esc(d.a) + '">Ver na metodologia</a>';
  }
  function posicionar(botao) {
    // Dentro de uma janela modal (dialog), o quadro vai junto com ela e fica fixo na tela.
    var host = botao.closest('dialog[open]') || document.body;
    if (pop.parentNode !== host) host.appendChild(pop);
    var fixo = host !== document.body;
    pop.classList.toggle('info-pop-fixo', fixo);
    if (window.matchMedia('(max-width: 640px)').matches) { pop.style.left = pop.style.top = ''; return; }
    var r = botao.getBoundingClientRect(), w = pop.offsetWidth, h = pop.offsetHeight;
    var x = Math.min(Math.max(8, r.left + r.width / 2 - w / 2), document.documentElement.clientWidth - w - 8);
    var y = r.bottom + 8;
    if (y + h > window.innerHeight - 8 && r.top - h - 8 > 8) y = r.top - h - 8;
    if (fixo) y = Math.max(8, Math.min(y, window.innerHeight - h - 8));  // fixo na tela: não pode sair dela
    pop.style.left = (x + (fixo ? 0 : window.scrollX)) + 'px';
    pop.style.top = (y + (fixo ? 0 : window.scrollY)) + 'px';
  }
  function chaveDo(botao) {
    var sel = botao.getAttribute('data-info-select');
    if (sel) { var s = document.getElementById(sel); return (botao.getAttribute('data-info-prefixo') || '') + (s ? s.value : ''); }
    return botao.getAttribute('data-info');
  }
  function fechar(devolverFoco) {
    if (!aberto) return;
    pop.hidden = true;
    aberto.setAttribute('aria-expanded', 'false');
    if (devolverFoco) aberto.focus();
    aberto = null;
  }
  function abrir(botao) {
    var d = def(chaveDo(botao));
    if (!d) return;
    if (aberto) fechar(false);
    pop.innerHTML = conteudo(d);
    pop.hidden = false;
    aberto = botao;
    botao.setAttribute('aria-expanded', 'true');
    botao.setAttribute('aria-controls', 'info-pop');
    posicionar(botao);
    pop.querySelector('.info-fechar').focus();
  }
  document.addEventListener('click', function (e) {
    var b = e.target.closest && e.target.closest('.info-i');
    if (b) {
      e.preventDefault();
      e.stopPropagation();
      if (aberto === b) fechar(true); else abrir(b);
      return;
    }
    if (!aberto) return;
    if (e.target.closest('.info-fechar')) { fechar(true); return; }
    if (!pop.contains(e.target)) fechar(false);
  }, true);
  document.addEventListener('keydown', function (e) {
    if (aberto && e.key === 'Escape') { e.preventDefault(); fechar(true); }
  });
  pop.addEventListener('focusout', function (e) {
    if (aberto && e.relatedTarget && !pop.contains(e.relatedTarget) && e.relatedTarget !== aberto) fechar(false);
  });
  window.addEventListener('resize', function () { if (aberto) posicionar(aberto); });

  // Títulos com data-info ganham o botão no fim.
  Info.marcar = function (raiz) {
    (raiz || document).querySelectorAll('[data-info]:not(.info-i)').forEach(function (el) {
      if (el.querySelector(':scope > .info-i')) return;
      el.insertAdjacentHTML('beforeend', ' ' + Info.b(el.getAttribute('data-info')));
    });
    (raiz || document).querySelectorAll('.info-i[data-info-select]').forEach(function (b) {
      b.setAttribute('aria-haspopup', 'dialog');
      b.setAttribute('aria-expanded', 'false');
    });
  };
  Info.marcar();
})();
