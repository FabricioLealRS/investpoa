# InvestPOA: revisão metodológica e novas funcionalidades

Dec 8, 2026 · @Fabricio

## Resumo

O economista tem razão nos dois pontos, e o código mostra problemas ainda maiores: hoje o InvestPOA conta como "empresa" tudo o que tem CNPJ ativo em Porto Alegre e trata a baixa cadastral como fechamento real. Os números abaixo vêm da edição de 2026-11 já carregada no sistema (297.048 estabelecimentos ativos, 277.893 com bairro).

Os cinco problemas mais graves, em ordem:

1. **A série de MEI está errada, não só enviesada.** O código só conta como MEI no passado quem é MEI hoje. Quem saiu do MEI some da série, por isso o peso do MEI "sobe" de 14,4% (2019) para 37,4% (2026) e as saídas do MEI aparecem como zero de 2019 a 2025.
2. **"Empresa" inclui o que não é empresa.** Condomínio predial é a atividade nº 1 da cidade (13.431 CNPJs, 4,8%). Holdings, associações, igrejas e sindicatos somam mais 2,5% a 3%.
3. **Boa parte do MEI é trabalho, não empreendimento.** Promoção de vendas (9.443), apoio administrativo (7.912 + 5.017), treinamento (5.412), entregas e motoristas de aplicativo estão entre as maiores "atividades". É pejotização e trabalho por plataforma.
4. **Saída cadastral não mede fechamento.** Picos como 2021 (39.754 saídas, contra 27 a 33 mil nos outros anos) e 2026 (47.893 em 11 meses) têm cara de limpeza administrativa em lote da Receita, não de crise.
5. **Densidade e renda ignoram onde as pessoas trabalham.** "Empresas por mil moradores" infla bairros comerciais e de escritórios contábeis, e a remuneração média da cidade inclui 166 mil vínculos da administração pública (22% do total, média de R$ 9.346).

O que fazer primeiro: corrigir o cálculo do MEI (é um erro de código), separar "empresas" de "outros CNPJs" pela natureza jurídica e trocar o par aberturas/saídas por indicadores com sinal de atividade econômica, como emprego (RAIS/CAGED) e sobrevivência por coorte.

## Diagnóstico priorizado

Cada item diz o que o sistema faz hoje, onde está no código, por que é um problema e o que pôr no lugar. Prioridade 1 é erro ou viés que muda a conclusão; 2 é viés relevante; 3 é refinamento.

### P1. Série histórica de MEI e Simples conta só quem é optante hoje

- **Hoje:** em `observatorio/extracao/agregacao.py` (agregar\_panorama), um estabelecimento só entra como MEI em qualquer ano se `opcao_mei == 'S'`, ou seja, se é MEI na edição atual. O mesmo vale para o Simples.
- **Efeito:** quem foi MEI em 2019 e virou microempresa, ou foi excluído, desaparece da série de 2019. Resultado: o peso do MEI cresce artificialmente (14,4% → 37,4%) e "Saem do MEI" fica em zero de 2019 a 2025 (só aparece 4.328 em 2026, de exclusões já agendadas).
- **No lugar:** contar MEI em t quando `data_opcao_mei <= t` e (`data_exclusao_mei` vazia ou `> t`), qualquer que seja a opção atual. Avisar na página que o arquivo da Receita guarda só o último período de opção de cada empresa, então quem entrou e saiu mais de uma vez fica subcontado.
- **Separar as saídas do MEI:** "saiu do MEI e continua ativa" é desenquadramento (cresceu ou mudou de regime, um sinal bom); "saiu do MEI e foi baixada/inapta" é encerramento. Hoje as duas coisas, quando aparecem, são somadas.

### P1. "Empresa ativa" inclui condomínios, holdings, associações e órgãos

- **Hoje:** `carregar_cnpj` não grava a natureza jurídica (campo 3 do arquivo Empresas), então tudo com CNPJ vira "empresa".
- **Efeito:** condomínio predial (8112-5/00) é a atividade mais comum da cidade, com 13.431 CNPJs. Holdings não financeiras (3.482), administração de bens próprios, associações, igrejas e sindicatos vêm junto. Isso infla "empresas por mil moradores" justamente nos bairros verticalizados.
- **No lugar:** gravar a natureza jurídica e mostrar "empresas" só com natureza 2xx (entidades empresariais, o que inclui MEI e empresário individual), separando "entidades sem fins lucrativos" (3xx, onde estão os condomínios, 308-5) e "administração pública" (1xx). Tirar também condomínios e holdings puras do painel de empreendedorismo.

### P1. MEI misturado com pejotização e trabalho por aplicativo

- **Hoje:** o MEI entra no total de empresas, no "% de MEI" e nas aberturas, como se fosse empreendimento.
- **Efeito:** entre as maiores atividades estão promoção de vendas (9.443), preparação de documentos (7.912), apoio administrativo (5.017), treinamento gerencial (5.412), motorista/locação com condutor (3.296), entregas rápidas (2.664) e cuidadores (3.260). Muitas são vínculos de trabalho disfarçados ou trabalho em plataforma, não negócios com cliente próprio.
- **No lugar:** uma tipologia explícita em três grupos, mostrada lado a lado e nunca somada sem aviso:
  1. **Empregadores:** qualquer porte com pelo menos 1 vínculo na RAIS (o melhor sinal de empresa real).
  2. **Negócios por conta própria:** MEI e ME sem empregado em CNAEs de comércio, alimentação, beleza, reparação, construção.
  3. **Prestação individual provável ("PJ de serviço"):** MEI e ME sem empregado em uma lista fechada de CNAEs típicos de pejotização e plataforma, publicada na página de metodologia.
- A lista de CNAEs é uma convenção, não um fato: vale publicar e revisar com o economista.

### P1. Saída cadastral usada como fechamento

- **Hoje:** "saída" é qualquer estabelecimento que deixou de estar ativo (baixa, suspensão, inaptidão), datado por `data_situacao`. A mortalidade é sobre o estoque do ano anterior.
- **Efeito:** (a) a empresa para de operar anos antes de ser baixada, então a data é atrasada; (b) a Receita faz baixas e inaptidões de ofício em lote, que criam picos sem relação com a economia (2021: 39.754; 2026: 47.893 até novembro); (c) muitas empresas paradas seguem "ativas" e inflam o estoque.
- **No lugar:**
  - **Separar o motivo:** mostrar baixa voluntária, inaptidão e baixa de ofício como séries distintas (o campo `motivo_situacao` do arquivo de Estabelecimentos dá isso; hoje não é gravado).
  - **Taxa de sobrevivência por coorte:** das empresas abertas em 2019, quantas % seguem ativas após 1, 3 e 5 anos. É o padrão do IBGE e do Sebrae e é menos sensível à data exata da baixa.
  - **Atividade real pelo emprego:** estabelecimentos com vínculo na RAIS e saldo do CAGED por setor. Uma empresa com empregado declarado está viva.
  - **Conferir com o CEMPRE/IBGE:** o Cadastro Central de Empresas publica unidades locais e pessoal ocupado por município e serve de régua para o total de "empresas ativas".
  - Na tela, trocar o nome "mortalidade" por "saídas do cadastro" enquanto o indicador for cadastral.

### P2. Bairro do CNPJ é o endereço fiscal, não o ponto de atividade

- **Hoje:** o bairro vem da geocodificação do endereço do estabelecimento.
- **Efeito:** MEI costuma registrar o endereço de casa; muitas ME usam o endereço do contador, de coworking ou escritório virtual. Centro Histórico, Petrópolis e Floresta ficam inflados; bairros-dormitório ganham "empresas" que funcionam em outro lugar ou em lugar nenhum.
- **No lugar:** dizer isso na página e, para MEI, ler o número como "onde moram os microempreendedores", não "onde estão os negócios". Marcar e excluir endereços com concentração anômala de CNPJs no mesmo número (sinal de domicílio fiscal), mostrando só a contagem agregada de quantos foram excluídos.

### P2. Densidade por morador e renda média

- **Hoje:** "empresas por mil moradores" divide pelo Censo 2022; a renda do bairro é a média da renda do responsável pelo domicílio; os setores censitários entram no bairro pela área.
- **Problemas:** o denominador de morador não serve para bairros comerciais (Centro tem poucos moradores e muitos CNPJs); a média é puxada por poucos domicílios ricos; o rateio por área joga população em parques, morros e água.
- **No lugar:** mostrar também "empregos formais por morador" (razão emprego/residência, que separa polos de emprego de bairros-dormitório); usar mediana ou faixas de renda quando possível; ratear pelo número de domicílios do CNEFE em cada pedaço do setor (o CNEFE já está carregado), não pela área.

### P2. Remuneração e emprego dominados pelo setor público

- **Hoje:** a RAIS de 2025 tem 754.884 vínculos, 165.985 da administração pública (22%) com média de R$ 9.346, contra R$ 3.545 no comércio. A média da cidade (R$ 6.009) e o Gini (0,48) misturam tudo.
- **No lugar:** mostrar remuneração e perfil com e sem administração pública (natureza jurídica 1xx na RAIS, que já é lida em `ler_estabelecimentos` mas não usada), e preferir a mediana à média.

### P2. Remuneração por bairro é imputada, não observada

- **Hoje:** `estimar_bairros` atribui ao bairro a média da cidade por CNAE × tamanho, ponderada pelos vínculos localizados pelo CEP. Só entram CEPs de bairro único; os ambíguos são descartados.
- **Efeito:** diferença de remuneração entre bairros reflete só composição setorial, não salário local; bairros com CEPs ambíguos ficam subcontados.
- **No lugar:** rotular como "remuneração esperada pela composição de atividades" e mostrar a cobertura (% dos vínculos do bairro que foi localizada). Não comparar com a renda dos moradores sem esse aviso, como faz hoje o gráfico "Renda dos moradores × remuneração dos empregos".

### P2. "Empresas sem vínculo formal" compara coisas diferentes

- **Hoje:** CNPJs ativos menos estabelecimentos da RAIS. O total da RAIS usado (135.413) inclui estabelecimentos declarados sem nenhum vínculo ativo em 31/12.
- **No lugar:** usar só estabelecimentos com vínculo maior que zero e chamar de "CNPJs sem empregado declarado", explicando que inclui MEI, empresas paradas e sócios que trabalham sozinhos.

### P3. Outros ajustes

- **Capital social:** é declarado na abertura e quase nunca atualizado. Não mede tamanho nem investimento. Recomendo tirar do mapa e deixar, no máximo, na página de metodologia.
- **Matriz e filial:** cada filial conta como uma empresa. Mostrar estabelecimentos e empresas (raízes) separados, gravando o campo matriz/filial.
- **CAGED:** o saldo mensal vem sem ajuste sazonal (dezembro é sempre negativo). Mostrar acumulado em 12 meses e a taxa sobre o estoque da RAIS; lembrar que o CAGED não cobre servidores estatutários nem MEI sem empregado.
- **Crescimento médio anual** de 2021 até o último ano completo herda o problema das baixas em lote de 2021; usar 2022 como base ou mostrar o estoque de empregadores.
- **Datas diferentes:** Censo 2022, RAIS 2025, CNPJ 2026-11. Mostrar a data de cada número ao lado dele, não só no rodapé.
- **6,4% dos ativos sem bairro** (19.155) somem dos totais por bairro. Mostrar essa diferença na soma da cidade.

## Novas funcionalidades sem invadir o outra plataforma

O InvestPOA deve ser o observatório público da economia da cidade, para gestor público, imprensa, pesquisador e quem quer entender a conjuntura; o outra plataforma é a ferramenta paga para a decisão de um negócio específico (onde abrir, qual endereço, quanto custa, o que falta no bairro para a minha atividade). A linha divisória prática:

- **InvestPOA responde "como vai a economia da cidade e dos bairros?"**: cidade inteira, bairro só por grandes setores (seção CNAE), séries no tempo, emprego, formalização, política pública.
- **InvestPOA não faz:** atividade específica × bairro, endereço, raio, comparação de pontos, "lacunas" de mercado, aluguel/ITBI, regras urbanísticas, potencial de consumo, sobrevivência por atividade no bairro.

**Risco que já existe hoje:** o Mapa do InvestPOA pede a atividade (subclasse CNAE) e mostra "mesma atividade" e "parecidas" por bairro, e a API pública entrega contagens bairro × subclasse. É exatamente o começo da pergunta que o outra plataforma vende. Sugiro decidir se isso fica (ver decisões abaixo).

| Funcionalidade | Para quem | O que mostra | Distância do outra plataforma |
| --- | --- | --- | --- |
| Boletim mensal de conjuntura | Prefeitura, imprensa, Fundo Amanhã | Emprego formal (CAGED acumulado 12 meses, por setor), aberturas de empregadores, saídas por motivo, com texto curto gerado a cada carga | Grande: é cidade inteira e tempo, não local |
| Painel de formalização e trabalho por conta própria | Política de emprego, pesquisadores | A tipologia do diagnóstico (empregadores, negócios por conta própria, PJ de serviço) e sua evolução; quantos MEI viram ME | Grande: tema de política pública, não de escolha de ponto |
| Sobrevivência de empresas por coorte, só cidade e seção CNAE | Gestor público, Sebrae, universidades | % de empresas abertas em cada ano ainda ativas após 1, 3 e 5 anos | Média: o outra plataforma tem sobrevivência por atividade e bairro; manter o InvestPOA no nível cidade × seção |
| Polos de emprego e bairros-dormitório | Planejamento urbano, mobilidade | Razão empregos formais / moradores por bairro, e onde estão os empregos por grande setor | Grande: é estrutura urbana, não mercado consumidor |
| Monitor de recuperação da cheia de 2024 | Prefeitura, Fundo Amanhã | Bairros atingidos × não atingidos: estoque de empregadores, saídas e emprego antes e depois de maio de 2024 | Grande se ficar no bairro inteiro; o outra plataforma mostra a mancha da cheia em volta de um ponto |
| Estrutura e especialização da economia | Desenvolvimento econômico | Peso de cada grande setor no emprego e na remuneração, e quais seções crescem ou encolhem | Grande: só seção CNAE, sem descer para atividade |
| Página de metodologia e qualidade dos dados | Todos | Definições, o que cada fonte mede e não mede, data de cada número, conferência com o CEMPRE/IBGE | Nenhuma sobreposição; dá credibilidade de observatório |
| Dados abertos agregados | Pesquisadores, imprensa | Download em CSV das séries da cidade e de bairro × seção | Grande, desde que nunca abra bairro × subclasse |

Fica de fora de propósito: análise por endereço ou raio, "o que falta no bairro", ranking de bairros para uma atividade, custo de imóvel, consumo potencial, regras de uso do solo e qualquer cruzamento atividade específica × bairro além do que já existe.

## Plano proposto e decisões

Nenhum código foi alterado. Proponho três etapas, cada uma um commit separado; as duas primeiras exigem rodar de novo `carregar_cnpj` e `agregar_empresas` com a edição já baixada.

1. **Correções (P1):** série de MEI/Simples pelas datas; gravar natureza jurídica, motivo da situação e matriz/filial; separar empresas de condomínios, entidades e órgãos; saídas por motivo; renomear "mortalidade" para "saídas do cadastro".
2. **Novos indicadores (P1/P2):** tipologia empregador / conta própria / PJ de serviço; sobrevivência por coorte (cidade × seção); remuneração com e sem setor público; empregos por morador; rótulos e cobertura da remuneração estimada; tirar capital social do mapa.
3. **Funcionalidades novas:** começar por metodologia e boletim de conjuntura, depois formalização, polos de emprego e monitor da cheia.

Decisões que são suas:

- [ ] Aprovar a etapa 1 (correções)
- [ ] Aprovar a etapa 2, incluindo a lista de CNAEs de "PJ de serviço" (vale revisar com o economista)
- [ ] Escolher quais funcionalidades da tabela entram e em que ordem
- [ ] Decidir se o Mapa continua com "mesma atividade / parecidas" por bairro e a API bairro × subclasse, ou se isso sobe para seção CNAE para não encostar no outra plataforma
