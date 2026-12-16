# Changelog

Todas as mudanças relevantes deste projeto são registradas aqui.

O formato segue o [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/)
e o projeto adota o [Versionamento Semântico](https://semver.org/lang/pt-BR/).

## [Não publicado]

### Adicionado

- `avaliar_pesquisa_mercado`: avaliação de pesquisa de mercado com vários itens,
  preço a preço — excessivamente elevado e inexequível contra a média dos demais
  preços, preservação de preços públicos inexequíveis, média ou mediana pelo
  coeficiente de variação, preço mínimo por opção e as checagens de maioria de
  fontes públicas e de 3 preços válidos. Percentuais e limite editáveis, com
  aviso de justificativa. Cada item tem métrica e quantidade. Não guarda nada:
  o estudo vive na conversa, com número de versão. Baseada na planilha de
  Avaliação de pesquisa de mercado do STJ, cujos resultados servem de gabarito
  nos testes.
- Tela interativa (MCP Apps) de `avaliar_pesquisa_mercado`, no resource
  `ui://mcp-radardeprecos/avaliacao-pesquisa-mercado.html`: dados do estudo,
  opções, itens com métrica e quantidade, e a tabela de preços com a avaliação
  de cada um. Preços podem ser digitados (propostas de fornecedores) ou
  buscados no PNCP pela conversa. Cada edição reavalia o estudo pela tool;
  exporta em Excel. Autocontida, sem recurso externo, e sem guardar nada no
  servidor. Clientes sem MCP Apps continuam recebendo o resultado em JSON.
- `gerar_pdf_avaliacao_pesquisa_mercado`: o estudo de avaliação em PDF A4, sem
  logotipo — dados do estudo, indicadores, resumo dos itens, avaliação de cada
  preço com observações, resultado e pendências por item, parâmetros (os
  alterados marcados para justificar), método e campo de assinatura, com
  "Página x de y" no rodapé. Refaz a avaliação no servidor, para o PDF nunca
  trazer números que a tool não calculou. Na tela, o botão "Gerar PDF".
- Dependência nova: `reportlab` (geração do PDF), travada no `uv.lock` com hash.
- `exportar_precos_praticados`: lista completa de preços praticados de um item
  em planilha. O servidor varre todas as páginas (100 por página) e devolve só
  o resumo e o arquivo, com aba Preços e aba Resumo (filtros, data da consulta,
  contagem por unidade, cobertura e avisos). Tela MCP Apps
  `ui://mcp-radardeprecos/exportacao-precos-praticados.html` com o botão para
  baixar. Corrige a entrega que falhava no CATSER 27332: 270 registros
  encontrados, ~200 KB de JSON, nenhuma lista entregue.
- `buscar_precos_praticados_compras`: parâmetro `compacto`, que tira de cada
  registro os campos vazios e a descrição duplicada pela fonte.

### Segurança

- Python mínimo passa a ser o 3.11. O `uv.lock` deixa de travar versões só
  para o 3.10 (Pillow 12.3.0 e filelock 4.1.0, com 87 alertas do Dependabot,
  5 críticos); todas as plataformas usam Pillow 13.0.0 e filelock 4.3.1. O CI
  e o Sonar deixam de testar o 3.10.
- Dependências travadas no `uv.lock`, com o hash de cada pacote, para todas as
  versões de Python suportadas. CI, release e imagem Docker instalam com
  `uv sync --locked --no-build`: nada fora do lock e nenhuma dependência
  compilada a partir do código-fonte.
- Ações do GitHub fixadas pelo SHA do commit, e as imagens do Dockerfile pelo
  digest; o Dependabot atualiza os dois.
- Análise de código no SonarQube Cloud em cada push e PR, com a cobertura dos
  testes.
- Auditoria das dependências com `pip-audit` em cada push, em cada PR e toda
  semana, sobre o lock com hashes.
- Cada release publica o SBOM (CycloneDX 1.5) das dependências de produção,
  pronto para importar no Dependency-Track.

### Corrigido

- `exportar_trilha_auditoria` gravava o arquivo de forma síncrona dentro da
  corrotina, travando o servidor durante a escrita; a gravação vai para uma
  thread.
- `scripts/smoke_mcp.py`: a opção `--insecure`, que desligava a verificação
  de TLS, deu lugar a `--ca-cert ARQUIVO`, que confia numa CA corporativa sem
  desligar a verificação. O aviso "parece ser a versão do SDK", que disparava
  sempre desde a 1.0.0, deu lugar a `--versao-esperada X.Y.Z`.
- Códigos de órgão e de UASG perdiam o zero à esquerda e a consulta voltava
  vazia, sem aviso: `consultar_contratos_compras(codigo_orgao=3000)` respondia
  que o TCU não tinha contratos, enquanto `03000` traz os 5 da vigência. O
  Compras.gov.br devolve o código do órgão como número, mas os filtros só
  reconhecem o código com o zero. Todo código de órgão (5 dígitos) e de UASG
  (6 dígitos) passa a ir completo à fonte, venha como número ou texto — em
  contratos, itens de contrato, atas, vencimentos e preços praticados.
- `descobrir_uasg` devolve `codigo_orgao` já com o zero à esquerda, pronto para
  as outras tools.
- `buscar_arp_compras` não converte mais a UASG para número ao buscar os itens
  de cada ata.
- `consultar_sancoes_fornecedor`: uma base que não respondeu (ex.: "Sistema
  indisponível" no CNJ) contava como apontamento — a tool afirmava haver sanção.
  Agora a base fica `nao_verificada`, a consulta é marcada como parcial
  (`consulta_completa: false`) e o aviso diz quais bases faltaram.
- `consultar_sancoes_fornecedor`: quando o TCU bloqueia a consulta no firewall
  ou responde com uma página HTML, a tool falhava com `Expecting value: line 1
  column 1`. Agora devolve `consulta_realizada: false`, `tem_apontamento: null`,
  o motivo e o link para a consulta manual, deixando claro que não é "nada
  consta".
- Respostas que não são JSON viram um erro claro em todas as fontes, em vez de
  `JSONDecodeError` cru.

### Adicionado

- `consultar_contratos_compras` e `consultar_itens_contrato_compras` avisam
  quando o resultado vem vazio, com o código usado e como conferi-lo.

## [1.1.0] — 2026-10-30

### Adicionado

- Métricas de uso no formato Prometheus, numa porta interna própria
  (`RADARDEPRECOS_METRICS_PORT`, extra `metrics`): chamadas, erros e latência
  por tool; chamadas, erros, tentativas e latência por fonte de dados; sessões
  e chamadas por cliente MCP; versão do protocolo.
- Registro do cliente MCP de cada sessão (nome informado no handshake, sem IP
  nem dado pessoal), exportado só nas métricas internas — o health check
  público continua mostrando apenas os contadores por tool.
- Painel pronto para o Grafana em `docs/grafana/painel-radardeprecos.json`.
- `fly.toml` com a coleta de métricas pelo Fly.io.

### Alterado

- No Fly.io, máquinas ociosas passam a ser suspensas (`suspend`) em vez de
  paradas: retomam mais rápido e preservam os contadores de uso.

## [1.0.1] — 2026-10-30

### Corrigido

- `calcular_preco_referencia`: o escore Z parava na 10ª exclusão, mesmo longe
  da meta de CV. Amostras grandes ficavam como `nao_apto` sem chegar ao preço
  (378 preços do CATMAT 267203 precisam de 49 exclusões). O teto de iterações
  foi removido: o saneamento busca CV ≤ 25% e, se chegar ao piso de 3
  referências antes, fica com a amostra de menor CV encontrada no caminho —
  remover o maior |Z| às vezes aumenta o CV. O motivo de parada
  `limite_iteracoes` deixa de existir.
- `buscar_precos_praticados_compras`: uma data de compra informada sozinha era
  aceita, mas o Compras.gov.br ignora o filtro nesse caso e devolve todos os
  períodos — a série inteira parecia filtrada. A tool agora exige as duas datas,
  no formato `AAAA-MM-DD`, com o início antes do fim.
- As diretrizes metodológicas (`obter_diretrizes_pesquisa_precos` e o resource)
  ainda apresentavam a média saneada iterativa como método padrão; passam a
  descrever o escore Z, que é o padrão, e a média saneada de passe único.

### Adicionado

- Aviso quando o escore Z exclui mais de 20% de uma amostra com 20 preços ou
  mais. É informativo e não muda `status_resultado`.
- `data_compra` em cada preço de `buscar_precos_praticados_compras`, ao lado de
  `data_resultado`, e o bloco `periodo`: critério, período pedido, período
  observado, registros fora do período e registros com resultado anterior à
  compra (erro de cadastro na fonte).
- Ícone do navegador em `/favicon.ico`, liberado também quando a autenticação
  Entra ID está ativa.
- Seção de teste rápido no README com a instância pública e a configuração de
  cada cliente MCP, inclusive Gemini.
- `docs/FERRAMENTAS.md`, com a descrição e a fonte de cada tool.

## [1.0.0] — 2026-10-30

Primeira versão pública.

### Adicionado

- 48 tools MCP sobre PNCP, Compras.gov.br, Banco de Preços em Saúde, Banco
  Central (SGS), Receita Federal (CNPJ) e TCU.
- Cálculo de preço de referência por escore Z iterativo, média saneada,
  mediana ou mínimo, com veredito legível por máquina (`status_resultado`),
  motivo de parada e histórico de cada exclusão.
- Detecção de mistura de objetos numa série de preços.
- Contrato único de `cobertura` em todas as tools que varrem fontes, separando
  "não encontrado" de "não existe".
- Normalização de unidades, matriz de comparabilidade e detecção de
  inconsistências nos registros coletados.
- Correção monetária por IPCA, IGP-M ou IPC-Fipe.
- Memória de pesquisa e relatórios em Excel e Word conforme o Art. 3º da
  IN SEGES/ME nº 65/2021.
- Trilha de auditoria com URL, parâmetros, horário e hash SHA-256 de cada
  consulta às fontes.
- Resource `docs://boas-praticas-pesquisa-precos` e prompt
  `conduzir_pesquisa_precos`.
- Transportes `stdio`, `sse` e `streamable-http`, com rate limit por origem e
  autenticação Microsoft Entra ID opcional.
- Imagem Docker com usuário sem privilégios e health check.

[Não publicado]: https://github.com/charlesmmorais/mcp-radardeprecos/compare/v1.1.0...HEAD
[1.1.0]: https://github.com/charlesmmorais/mcp-radardeprecos/releases/tag/v1.1.0
[1.0.1]: https://github.com/charlesmmorais/mcp-radardeprecos/releases/tag/v1.0.1
[1.0.0]: https://github.com/charlesmmorais/mcp-radardeprecos/releases/tag/v1.0.0
