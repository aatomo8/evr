# Continuar daqui

> Ponto de parada: **04/12/2026**. Comece por este arquivo. Os detalhes estão em [PROTOTIPO.md](PROTOTIPO.md), as
> decisões do produto no [README](../README.md) e a licença em [INTERFACE.md](INTERFACE.md).

## Onde paramos

**Decisões mais recentes do usuário:**

- **Direção do produto (04/12):** primeiro o básico, um editor de texto para roteiristas: veio principal, cards e
  marcações no texto, como no PMT-cross (o roteiro de uma pessoa falando). **TV virou extensão**, como séries e
  cinema, IA e transcrição por voz. Cada gênero acrescenta elementos próprios (apresentadores e falas; personas).
- **Projetos e salvamento automático (04/12, implementados no protótipo):** cada projeto é uma pasta com o
  `roteiro.md` dentro; modelo híbrido, como o "hot exit" do Sublime Text. Arquivo → Projetos lista os projetos.
- **Números das linhas (04/12):** por parágrafo escrito, na margem; linhas vazias não contam.
- **Área útil (04/12):** o título e o rodapé saíram da tela; o nome e a situação ficam no canto do menu (e o nome
  também na barra de título). Avisos longos são encurtados no meio, com o texto inteiro na dica. Detalhes em [PROTOTIPO.md](PROTOTIPO.md#projetos-e-salvamento-automático).
- **Cores personalizadas (04/12, implementadas no protótipo):** perfis globais com fundo, texto e negrito; cada card
  pode ter cores próprias **por perfil**; a etiqueta do card virou faixa. O negrito vale para todo o texto e é só de
  exibição. Detalhes em [PROTOTIPO.md](PROTOTIPO.md#cores-personalizadas).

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

Última execução completa: **624 testes aprovados**, 64 deles para garantir que marcas de Markdown sejam texto comum. O trabalho foi commitado em 04/12/2026, mas o repositório ainda não
tem remoto: os arquivos existem só neste computador. O protótipo não salva roteiros.

## Próximos passos, em ordem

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

Na pasta `prototipos/mover_desfazer/`:

```bash
uv run evr.py                # com projetos: reabre o último e salva sozinho
uv run janela.py             # só o exemplo, sem salvar nada
QT_QPA_PLATFORM=offscreen uv run --no-project --python 3.12 --with pytest --with PySide6-Essentials==6.12.0 pytest -q
```

Testes reais e medições, em uma tela separada. Exigem X11, `Xephyr`, `xkbcomp` e a biblioteca XTest (`libXtst`):

```bash
ferramentas/no_xephyr.sh arraste     # ou: trechos, acentos, medir, comparar
```

- **Acentos:** 12 verificações devem passar, e **2 falhas são esperadas**. São as de "Ctrl+Z no meio do acento": a
  composição do Qt transforma `´` + Ctrl+Z em `ź` antes de chegar ao EVR. Por isso, o comando termina com código 1.
- **Arraste:** depois de mudar qualquer parte dele, rodar `arraste` **e** `trechos`. Esse teste encontrou um defeito
  que os eventos simulados não mostraram.

Defeitos propositais: as ferramentas mudam **uma cópia** do código e conferem se os testes detectam cada defeito.
`TRABALHO` precisa ser uma pasta temporária, porque a subpasta `mutante` dentro dela é apagada:

```bash
TRABALHO=$(mktemp -d)
QT_QPA_PLATFORM=offscreen uv run --no-project --python 3.12 --with pytest --with PySide6-Essentials==6.12.0 \
    python ferramentas/defeitos_trechos.py "$(cd .. && pwd)" "$TRABALHO"
```

Há também `defeitos_cards.py`, `defeitos_edicao.py` e `defeitos_arraste.py`. Os dois últimos param com "trecho nao
unico" em defeitos que precisam ser atualizados, porque o código mudou: em `edicao`, "permite desfazer durante a
composicao" e "clique nao separa"; em `arraste`, "arrasta durante a composicao". Eles não foram repetidos depois da base
comum de edição. Atualizá-los antes de usar.

## Cuidados

- Soltar só anota o destino, e a operação é feita depois do arraste. **Não mudar isso:** evita que o Qt altere o texto e
  que um card seja removido enquanto é arrastado.
- As proteções ficam em `EdicaoLigada`, usada no roteiro e nos cards. Não copiar essa lógica.
- Não usar o protótipo com roteiros reais.
- Em algumas cópias com defeitos propositais, o Python falhou ao encerrar (segfault). No caso investigado, foi depois do
  resumo dos testes. **A causa não foi confirmada.** Não ocorreu nas execuções normais verificadas.
- `PySide6-Essentials` para Linux traz um plugin do Qt Virtual Keyboard, módulo listado como disponível só com GPL.
  Deixá-lo fora do pacote final.
- **O PMT é outro projeto e não foi corrigido.** Lá, um card com só uma das linhas `:::` de uma etiqueta pode causar a
  perda dele e dos próximos ao reabrir. Isso foi reproduzido em memória. Levar um card ao texto e usar Ctrl+Z também
  pode causar perda; esse caso foi visto no código, mas não reproduzido.
