# Continuar daqui

> Ponto de parada: **04/12/2026**. Comece por este arquivo. Os detalhes estão em [HISTORICO.md](HISTORICO.md), as
> decisões do produto em [PLANEJAMENTO.md](PLANEJAMENTO.md) e a licença em [INTERFACE.md](INTERFACE.md).

## Onde paramos

**Decisões mais recentes do usuário:**

- **Direção do produto (04/12):** primeiro o básico, um editor de texto para roteiristas: veio principal, cards e
  marcações no texto, como no PMT-cross (o roteiro de uma pessoa falando). **TV virou extensão**, como séries e
  cinema, IA e transcrição por voz. Cada gênero acrescenta elementos próprios (apresentadores e falas; personas).
- **Projetos e salvamento automático (04/12, implementados no protótipo):** cada projeto é uma pasta com o
  `roteiro.md` dentro; modelo híbrido, como o "hot exit" do Sublime Text. Arquivo → Projetos lista os projetos, com
  datas, detalhes, renomear, lixeira e apagar de vez.
- **Números das linhas (04/12):** por parágrafo escrito, na margem; linhas vazias não contam.
- **Tempo de fala (04/12, decisão invertida e implementada no protótipo):** velocidade ajustável (ppm), duração de cada
  sequência (bloco entre linhas vazias) na margem direita e tempo total ou da seleção na barra. Detalhes em
  [HISTORICO.md](HISTORICO.md#tempo-de-fala).
- **Texto aparado (04/12, implementado no protótipo):** no máximo uma linha vazia seguida, nenhuma no começo/fim,
  sem espaços no fim das linhas, garantido ao digitar; Editar → Aparar texto para textos antigos. Achado um defeito do
  Qt 6.12 (Enter em linha vazia com formato de parágrafo não criava a linha). Detalhes em
  [HISTORICO.md](HISTORICO.md#texto-aparado).
- **Barra de edição (04/12, implementada no protótipo):** volta um rodapé, só com ajustes rápidos (perfil, tamanho,
  peso, espaço entre letras, negrito) e a contagem de palavras; pode ser escondida. Detalhes em
  [HISTORICO.md](HISTORICO.md#barra-de-edição).
- **Área útil (04/12):** o título saiu da tela; o nome e a situação ficam no canto do menu (e o nome
  também na barra de título). Avisos longos são encurtados no meio, com o texto inteiro na dica. Detalhes em [HISTORICO.md](HISTORICO.md#projetos-e-salvamento-automático).
- **Cores personalizadas (04/12, implementadas no protótipo):** perfis globais com fundo, texto e negrito; cada card
  pode ter cores próprias **por perfil**; a etiqueta do card virou faixa. O negrito vale para todo o texto e é só de
  exibição. Detalhes em [HISTORICO.md](HISTORICO.md#cores-personalizadas).

- O roteiro continua em `QTextEdit`. A troca para `QPlainTextEdit` foi descartada. Os cards continuam em
  `QPlainTextEdit`.
- **Sem Markdown no editor por enquanto**, para não haver conflito com a exportação, que também usa Markdown. As marcas
  digitadas ou coladas são texto comum, no roteiro e nos cards. Não implementar formatação sem um novo pedido.

| Etapa | Situação |
|---|---|
| 1. Documento e histórico | Concluída |
| 2. Salvar e reabrir (só o módulo, ainda sem ligação com o menu) | Concluída |
| 3. Editor, incluindo a edição dos cards | Pronta; falta testar os acentos com o teclado real e o IBus |
| 4. Arrastar e soltar, incluindo tirar um trecho do card | Pronta; falta testar com mouse e touchpad reais |
| 5. Medição e uso real | Medida e **reprovada no desempenho**; falta o uso real |

Última execução completa: **906 testes aprovados** (13/12), 64 deles para garantir que marcas de Markdown sejam
texto comum. O último commit é de 04/12/2026; o trabalho de 05 a 13/12 entra no commit da versão 0.1, com a
mudança de protótipo para projeto (`src/evr/`, `pyproject.toml`, build e GitHub Actions).

- **Metadados do projeto (05/12, implementados no protótipo):** chave → texto ou lista de textos, como no PMT-cross,
  em Arquivo → Metadados…, gravados em `[metadados]` no cabeçalho. Detalhes em
  [HISTORICO.md](HISTORICO.md#metadados-do-projeto).
- **Uma versão só (05/12):** o formato do arquivo é sempre `evr/1` enquanto o EVR é construído, sem código para ler
  versões antigas (também saiu a conversão dos arquivos soltos da primeira versão). Os 4 projetos da pasta do EVR
  foram convertidos uma vez, com cópia de segurança de cada um em `copias/`. As cópias antigas continuam no formato
  anterior: são Markdown legível, mas o EVR não as abre mais.

- **Vídeo gravado e live desde o início (10/12, implementado no protótipo):** marcações "não falado" e "título de
  seção", tempo fixo (`+M:SS` dentro do não falado), Exibir → Escaleta e capítulos (com horário da live), Arquivo →
  Exportar fala (`.txt`) e Localizar no roteiro e nos cards. Detalhes em
  [HISTORICO.md](HISTORICO.md#vídeo-gravado-e-live-marcações-escaleta-exportar-e-localizar). **Falta testar com um
  roteiro real**, do começo à gravação ou à live.

- **Projeto como arquivo único (13/12, implementado no protótipo):** `NOME.evr` é um SQLite com os arquivos do
  projeto na tabela `sqlar`, sem compressão, diário `DELETE`, `application_id` próprio e `auto_vacuum`
  incremental. Salvar como move da pasta oculta para onde a pessoa escolher; nenhum caminho fica dentro do arquivo,
  então ele grava onde for aberto, em qualquer sistema. Importar pasta e Exportar como pasta. Detalhes em
  [HISTORICO.md](HISTORICO.md#projetos-e-salvamento-automático). **Os projetos em pasta de 04/12 deixaram de
  aparecer na lista:** converter com `ferramentas/converter_pastas.py --fazer` (testado numa cópia: os 5 roteiros
  voltaram idênticos).
- **Design aprovado para implementar (13/12), na maquete do canvas:** barra lateral como a do Sublime (dropdown de
  projetos no topo, árvore de arquivos do projeto abaixo, abas, arquivos de texto editáveis, vários roteiros por
  projeto), à esquerda ou à direita (Exibir → Barra lateral); gestor de atalhos em que **qualquer** comando pode ser
  global, com origem (núcleo ou extensão), conflitos e "ocupado por outro programa"; **F1 é do ditado** (extensão);
  Configurações com Projeto e banco (otimização, qualidade, cópias) e Avançado (ferramenta somente leitura, para
  quem conhece SQLite). **Barra lateral, primeira parte, implementada (13/12):** dropdown de projetos, árvore
  dos arquivos do `.evr`, arrastar do gerenciador de arquivos, mover entre pastas, apagar para a lixeira, esquerda
  ou direita, abas prévia e fixa, dois lados, arrastar texto para dentro e para fora da mesa, edição dos textos de apoio, pastas (com /) e renomear. Detalhes em
  [HISTORICO.md](HISTORICO.md#barra-lateral-primeira-parte). Atalhos e configurações ainda não.

## Próximos passos, em ordem

0. **Formatação de trechos (pedido de 05/12), em etapas.** Pedido: negrito, itálico, sublinhado, limpar formatação e
   marca-texto; no roteiro e nos cards; colar de fora traz a formatação. Inspiração: a mini barra do Word, que aparece
   junto da seleção (no EVR, a barra "Guardar à esquerda / à direita" já faz esse papel e recebe os botões).
   - **Etapa 1, documento: concluída.** `formato.py` (intervalos por estilo, forma normal, contas conferidas com um
     modelo por caractere); `Estado.formatos` e `Card.formatos`; `TrocaTexto` e `TrocaCard` levam a formatação do
     trecho que sai e do que entra; nova mudança `TrocaFormato`; `Documento.formatar` e `limpar_formatacao`; mover
     entre texto e cards leva a formatação. O arquivo **recusa** gravar formatação (erro claro, nunca perda
     silenciosa) até a etapa 2.
   - **Etapa 2, arquivo: concluída.** `evr/1`: `**negrito**`, `_itálico_`, `++sublinhado++`,
     `==marca==`, sempre dentro da linha; `\ * _ + =` digitados são protegidos com `\` (marca sem proteção é sempre
     formatação). `salvar` continua conferindo a volta idêntica.
   - **Etapa 3, tela: concluída.** BarraFormato junto da seleção (N, I, S, Marca, Limpar, antes de Guardar; com o mouse, aparece depois de soltar, do lado para onde o mouse se move; fundo 85% opaco); Editar →
     Formatação com Ctrl+B, Ctrl+I, Ctrl+U, Ctrl+Shift+H e Ctrl+Espaço (também nos cards e no botão direito). Sem
     seleção, vale para o que se digitar (como no Word). Cada estilo é uma propriedade própria no `QTextCharFormat`;
     a formatação digitada é lida da tela; `conferir` nos testes compara a formatação da tela com a do documento.
     Medido com 50 mil palavras: 14,5 ms por tecla (11,8 ms no commit anterior, somando tudo de 04 e 05/12);
     Ctrl+I numa seleção, ~130 ms. **Testes reais refeitos:** arraste 30/0, trechos 24/0, acentos 12 + as 2 falhas
     esperadas.
   - **Etapa 4, colar de fora:** do HTML colado, só negrito, itálico, sublinhado e marca-texto.
   - **Risco a lembrar:** o marca-texto se sobrepõe às etiquetas coloridas do PMT (núcleo planejado). Guardado como
     estilo próprio (`marca`), para poder virar etiqueta depois.

1. **Definir a exportação sem conflitos**, antes de ligá-la ao menu. São dois casos:
   - **Arquivo do EVR** (já implementado no módulo): o EVR o reabre idêntico, mesmo com marcas no texto. Mas outro
     programa de Markdown ainda pode mostrar `# texto` como título.
   - **Exportação para outros programas** (ainda não existe): proposta de proteger as marcas com `\`, para que apareçam
     como foram escritas. Definir também como tratar quebras de linha e espaços. Não usar essa versão para reabrir no
     EVR.
   - **Não usar `setMarkdown()` e `toMarkdown()` para editar, salvar ou exportar.** Com PySide6 6.12.0, 10 de 12 textos
     voltaram diferentes: um comentário sumiu, linhas se juntaram, `:::` foi unido ao trecho e `__forte__` virou
     `_forte_`, que é itálico.
2. **Melhorar o desempenho mantendo o `QTextEdit`.** Com 50 mil palavras, guardar o primeiro card leva 630 ms (meta:
   100 ms), e mover a divisória, 422 ms com 10 cards. Ideia a testar: ao arrastar a divisória, reorganizar o texto só
   no fim. Isso não resolve a espera ao guardar o primeiro card, que precisa de outra solução. **A meta continua
   reprovada** até uma nova medição.
3. **Receber os testes manuais:** acentos com IBus, mouse, touchpad, lupa e troca automática do tema do sistema.
4. **Muitos cards:** criar só os visíveis. Com 200, abrir leva 1,8 s, e mover a divisória, 736 ms.
5. **Parágrafos gigantes:** avisar e **oferecer** a divisão, nunca dividir sem confirmação. Continuam lentos
   no `QTextEdit`. Levar um card enorme ao roteiro também é lento.
6. **Uso real**, sem ajuda, e decisão final do protótipo. Só depois, planejar o núcleo definitivo.
7. **Depois:** ligar Novo, Abrir e Salvar ao menu (com proteção contra perda e salvamento em segundo plano), Localizar,
   etiquetas, títulos, lembrar o tema e a largura, e extensões.

## Perguntas ainda sem resposta

- O que significa EVR?
- Como ele será distribuído: aberto ou fechado, gratuito ou pago, instalador ou loja? **Lojas podem conflitar com a
  LGPL.**
- Uma pessoa edita por vez ou várias ao mesmo tempo? O plano considera uma.
- Que tipo de programa de TV vem primeiro? Que formatos de entrega são necessários além de Markdown?
- O tom verde-escuro fica ou muda para cinza ou preto?
- As margens devem aumentar quando o roteiro ocupar a tela toda? Hoje as linhas ficam longas, como no PMT.

## Como retomar

Na raiz do projeto (veja também o [README](../README.md#rodar-testar-e-gerar-o-build)):

```bash
uv run evr                                 # reabre o último projeto e salva sozinho
QT_QPA_PLATFORM=offscreen uv run pytest -q
```

Testes reais e medições, em uma tela separada. Exigem X11, `Xephyr`, `xkbcomp` e a biblioteca XTest (`libXtst`):

```bash
ferramentas/no_xephyr.sh arraste     # ou: trechos, selecao, acentos, medir, comparar
```

- **Acentos:** 12 verificações devem passar, e **2 falhas são esperadas**. São as de "Ctrl+Z no meio do acento": a
  composição do Qt transforma `´` + Ctrl+Z em `ź` antes de chegar ao EVR. Por isso, o comando termina com código 1.
- **Arraste:** depois de mudar qualquer parte dele, rodar `arraste` **e** `trechos`. Esse teste encontrou um defeito
  que os eventos simulados não mostraram.

Defeitos propositais: as ferramentas mudam **uma cópia** do código e conferem se os testes detectam cada defeito.
`TRABALHO` precisa ser uma pasta temporária, porque a subpasta `mutante` dentro dela é apagada:

```bash
TRABALHO=$(mktemp -d)
QT_QPA_PLATFORM=offscreen uv run python ferramentas/defeitos_trechos.py "$PWD" "$TRABALHO"
```

Há também `defeitos_cards.py`, `defeitos_edicao.py` e `defeitos_arraste.py`. **Os quatro param com "trecho nao
unico"** em defeitos que precisam ser atualizados, porque o código mudou (conferido em 13/12: em `cards`, "card editado
muda de lugar"; em `trechos`, "trecho nao sai do card"; em `edicao`, "permite desfazer durante a composicao" e "clique
nao separa"; em `arraste`, "arrasta durante a composicao"). Eles não foram repetidos depois da base
comum de edição. Atualizá-los antes de usar.

## Cuidados

- Soltar só anota o destino, e a operação é feita depois do arraste. **Não mudar isso:** evita que o Qt altere o texto e
  que um card seja removido enquanto é arrastado.
- As proteções ficam em `EdicaoLigada`, usada no roteiro e nos cards. Não copiar essa lógica.
- Versão 0.1: recomendar cópias dos roteiros importantes até o uso real aprovar.
- Em algumas cópias com defeitos propositais, o Python falhou ao encerrar (segfault). No caso investigado, foi depois do
  resumo dos testes. **A causa não foi confirmada.** Não ocorreu nas execuções normais verificadas.
- `PySide6-Essentials` para Linux traz um plugin do Qt Virtual Keyboard, módulo listado como disponível só com GPL.
  O `evr.spec` o tira do build; conferir a cada versão (`find dist/EVR -iname "*virtualkeyboard*"` não deve achar nada).
- A pasta de dados é `EVR` desde 13/12. A antiga, `EVR-prototipo`, ficou intacta e não é lida: os projetos de lá se
  abrem por Arquivo → Abrir arquivo (`.evr`) ou Importar pasta. A ferramenta `converter_pastas.py` foi retirada.
- **O PMT é outro projeto e não foi corrigido.** Lá, um card com só uma das linhas `:::` de uma etiqueta pode causar a
  perda dele e dos próximos ao reabrir. Isso foi reproduzido em memória. Levar um card ao texto e usar Ctrl+Z também
  pode causar perda; esse caso foi visto no código, mas não reproduzido.
