# Protótipo: mover, desfazer e reabrir

> **Estado: etapas 1 e 2 concluídas; etapas 3 e 4 prontas para o teste manual; etapa 5 medida, mas reprovada no desempenho. Editor decidido: `QTextEdit`, sem Markdown por enquanto. Faltam o uso real e melhorar o desempenho.** Código descartável: serve para responder às perguntas abaixo, não para virar o produto.
> Os testes e os casos de falha podem ser reaproveitados.

## Pergunta principal

**É possível mover texto entre o veio principal e os cards, desfazer, refazer e reabrir sem perder nem duplicar
nada, mantendo a escrita fluida em roteiros longos?**

## Escopo

**Entra**

- Um editor de texto contínuo e cards à esquerda e à direita
- Mover e copiar do texto para um card e de um card para o texto
- Editar e apagar cards, mudá-los de ordem e de lado e tirar um trecho para criar outro card
- Desfazer e refazer tudo em um único histórico
- Salvar em um arquivo experimental e reabrir
- Arrastar com o mouse e as mesmas ações de mover pelo teclado

**Fica fora:** extensões, etiquetas na interface, origem do card, busca, modelos, temas,
recuperação após queda, detecção de mudanças externas, recuperação de cards apagados após reabrir e importação do
PMT. O que fica fora daqui continua no escopo da primeira versão do EVR.

O protótipo só usa arquivos de teste. **Nunca abre nem grava roteiros reais.**

## Interface: PySide6

A etapa 3 usa `PySide6-Essentials`, só com `QtCore`, `QtGui` e `QtWidgets`. O motivo e as condições da licença estão em
[INTERFACE.md](INTERFACE.md).

O visual vem da [tela de estudo](../prototipos/tela_estudo/estudo.py), depois de aprovado. Ela usa `QTextEdit`, que
permite ajustar o espaço entre linhas e parágrafos. Na comparação com o `QPlainTextEdit`, os dois cumpriram a meta com
parágrafos comuns e falharam com os gigantes, então o `QTextEdit` foi mantido. **A etapa 5 mudou essa avaliação:** ele
reprova ao mover e redimensionar, e o `QPlainTextEdit` era o recomendado. **Decisão do usuário:** manter o
`QTextEdit`. O Markdown no editor foi adiado, para não haver conflito com a exportação. O desempenho continua
reprovado.

Medir também a rolagem com 200 cards: se ficar lenta, criar só os cards visíveis. Para abrir a tela de estudo:

```bash
uv run prototipos/tela_estudo/estudo.py
```

## Risco 1: um único histórico

O histórico do `QTextDocument` só conhece o texto, mas mover também altera os cards. Há duas alternativas:

| | A. Histórico próprio | B. Histórico do Qt coordenado |
|---|---|---|
| Como funciona | Desliga o desfazer do Qt e registra operações do documento EVR | Um `QUndoStack` acompanha os passos do texto e as mudanças nos cards |
| Vantagem | Núcleo sem interface, fácil de testar e igual ao que a API de extensões precisa | Aproveita o desfazer do Qt ao digitar |
| Risco | Agrupar a digitação, restaurar o cursor e tratar acentos e teclado (IME) | Os dois históricos saírem de sincronia, por exemplo se o Qt juntar uma digitação a um movimento |

**Começar pela A.** Testar a B só se a A falhar na edição. Não manter as duas no produto.

Na alternativa A:

- `mover` é **uma** operação com tudo o que é preciso para desfazê-la: texto, posição, card, lado e ordem.
- O documento é validado antes de mudar. Se a operação for inválida, nada muda.
- Arrastar e soltar chama essa mesma operação. O Qt **não** pode apagar a seleção por conta
  própria, pois isso criaria uma segunda mudança fora do histórico. Arrastar de ou para outros programas fica fora do protótipo.
- A digitação contínua vira um só passo. Movimento, colagem, pausa ou mudança do cursor iniciam outro.
- A interface converte as posições: o Qt conta unidades UTF-16, e o documento conta caracteres Unicode.
- A cada edição, o texto completo da tela é comparado com o do documento, e a diferença vira uma operação. O cursor e
  a seleção de antes mostram o que a pessoa fez quando há letras repetidas.
- O Qt remove U+FEFF no começo de um trecho inserido; a tela contorna isso. Ele também troca U+FDD0 e U+FDD1 por
  quebras de linha; o documento e o arquivo recusam esses dois códigos.

## Risco 2: salvar e reabrir sem mudanças

O formato experimental precisa preservar **exatamente** o veio principal e os cards, inclusive linhas em branco no
início e no fim.

- **Cards:** o delimitador usa mais `:` do que a maior sequência no início de uma linha do conteúdo, com no mínimo
  três. Só uma linha com o mesmo número de `:` e nada mais fecha o card.
- **Veio principal:** linhas iguais a `# Cards`, o único título que termina o texto, ganham uma `\` ao salvar,
  mesmo que já tenham outras, e perdem só uma ao abrir.
- **Fim do arquivo:** uma marca obrigatória revela arquivos cortados, mesmo logo depois de um card completo.
- **Substituição:** salvar só troca um arquivo existente se conseguir abri-lo, e relê o conteúdo gerado antes.
- **Estrutura:** cada card tem um ID estável; os lados são sempre `esquerda` e `direita`.
- **Versão:** o arquivo usa um identificador experimental. Versões desconhecidas não são abertas para edição.
- **Erro:** um arquivo malformado gera um aviso e não é sobrescrito. Nada é descartado em silêncio.
- **Texto:** quebras de linha são convertidas para `\n` na entrada. Espaços não separáveis e outros caracteres
  Unicode devem ser preservados; verificar se passar pelo editor do Qt os altera.

## Risco 3: roteiros longos

Medir com **50 mil palavras** e **200 cards**, e também com **um card de 50 mil palavras**. Registrar o
computador, o sistema e as versões do Python e do PySide6 junto com os resultados.

O teste inclui parágrafos comuns, de 10 mil palavras e o texto todo em **uma só linha**, como pode acontecer ao
colar uma transcrição. Se esse caso ficar lento, o editor pode avisar e oferecer a divisão em parágrafos, mas
**nunca** dividir o texto sem confirmação.

## Risco 4: acentos

Durante a composição de um acento, o Qt pode mostrar um texto provisório que ainda não faz parte do documento. Só o
texto confirmado pode entrar no histórico, e desfazer não pode interromper a composição. Testar com teclas mortas e
IME de verdade, em X11 e Wayland.

## Testes

**Sem interface**

1. Cada operação, seguida de desfazer, restaura exatamente o estado anterior; refazer restaura o novo.
2. Pelo menos 10 mil operações aleatórias, com sementes registradas. Desfazer tudo chega ao início; refazer tudo
   chega ao fim. Nesse teste, o histórico não tem limite.
3. Após desfazer e fazer uma nova mudança, o caminho antigo de refazer é descartado sem alterar o documento.
4. Operações inválidas não alteram nem o documento nem o histórico.
5. Salvar e abrir preserva todo o conteúdo, os IDs, os lados e a ordem.
6. Casos difíceis: texto vazio, emoji, acentos combinados, espaços não separáveis, linhas em branco nas pontas,
   `:::` sem par, títulos reservados e `\` antes deles.
7. Arquivos cortados no meio ou com estrutura inválida são recusados e continuam intactos.

**Com interface**

1. Digitar com acentos e teclas mortas, colar, recortar e substituir uma seleção.
2. Mover pelo mouse e pelo teclado produz o mesmo documento e um só passo de desfazer.
3. Cancelar o arrasto ou soltar em um lugar inválido não muda nada.
4. Digitar **logo depois** de mover e desfazer uma vez remove só a digitação.
5. Desfazer pelo atalho e pelo menu funciona igual, com o foco no texto ou nos cards.
6. Desfazer e refazer deixam o cursor em um lugar previsível.

Testes automáticos não bastam para teclas mortas, IME e arrastar com o mouse: eles também precisam ser testados
manualmente em um ambiente gráfico. A decisão inicial vale para Linux. Windows e macOS precisam passar pelos mesmos
testes antes do lançamento.

## Como decidir

| Critério | Para aprovar |
|---|---|
| Perda ou duplicação | **Nenhuma** |
| Abrir o que foi salvo | Conteúdo, IDs, lados e ordem **idênticos** |
| Mover | **Um** passo para desfazer, com mouse ou teclado |
| Atraso adicional por tecla (95% dos casos) | Até 16 ms |
| Mover, desfazer ou refazer, até atualizar a tela (95% dos casos) | Até 100 ms |
| Uso | Quem escreve consegue guardar e aproveitar trechos sem ajuda |

Os limites de tempo são metas iniciais. Eles só podem mudar com uma justificativa registrada, **antes** de ver o
resultado. Perda ou duplicação reprova o protótipo, mesmo que aconteça uma vez.

- **A passou:** planejar o núcleo definitivo a partir das operações testadas.
- **A falhou só na edição:** testar a B com os mesmos critérios.
- **A e B falharam na edição ou no desempenho:** comparar com um editor web antes de continuar.
- **O formato falhou:** corrigi-lo e repetir os testes; trocar a interface não resolve.

## Etapas

1. **Documento e histórico, sem interface (concluída).** Só avançar quando os testes 1 a 4 sem interface passarem.
2. **Arquivo experimental (concluída).** Só avançar quando os testes 5 a 7 sem interface passarem.
3. **Editor com teclado (pronta para o teste manual).** Digitação, mover, desfazer, refazer e acentos. Inclui
   editar os cards. Falta testar com seu teclado e o IBus.
4. **Arrastar e soltar (pronta para o teste manual).** Usa as mesmas operações da etapa 3. Falta testar com mouse e
   touchpad de verdade.
5. **Medição e uso real (medida; faltam o uso real e a decisão).** Resultados abaixo.

Estrutura prevista:

```text
prototipos/mover_desfazer/
├── documento.py     # estado, operações e histórico, sem interface
├── arquivo.py       # formato experimental, sem interface
├── janela.py        # interface com PySide6
└── testes/
```

## Resultados até agora

Medidos em 30/11/2026, no Linux (X11), com Python 3.12.15. São indicativos: não substituem a etapa 5, que usará a
interface completa.

### Etapa 1: documento e histórico

- Testes 1 a 4 sem interface: **98 aprovados**.
- Duas baterias aleatórias, cada uma com 5 sementes e 10 mil ações por semente: uma confere cada operação com uma
  implementação separada; a outra mistura digitação, desfazer e refazer.
- 11 defeitos colocados de propósito em uma cópia: **todos detectados**. Isso não prova que não existam outros.
- Com 50 mil palavras e 200 cards, sem interface, 95% das ações de digitar, mover, desfazer e refazer levaram até
  0,11 ms.

Para rodar os testes, em `prototipos/mover_desfazer/`:

```bash
uv run --no-project --python 3.12 --with pytest pytest -q
```

### Etapa 2: salvar e reabrir

- Testes 5 a 7 sem interface: **69 aprovados** (167 no total, com a etapa 1).
- 10 mil documentos aleatórios, em 5 sementes, voltaram idênticos.
- O arquivo de exemplo foi cortado em **cada byte**: todos os cortes foram recusados, exceto o que tira só a última
  quebra de linha, que não é conteúdo.
- Arquivos danificados, de outra versão ou de outro programa não foram sobrescritos. Falhas simuladas ao gravar
  mantiveram o arquivo anterior.
- 15 defeitos colocados de propósito em uma cópia: **todos detectados**.
- Com 50 mil palavras e 200 cards (454 KB), 95% das gravações levaram até 46,9 ms, e 95% das aberturas, até
  17,1 ms. Como gravar passa da meta de 16 ms por tecla, o salvamento automático deve rodar em segundo plano.
- **Limites:** um dano que ainda forme um arquivo válido, como uma palavra trocada, não é detectado. Os testes não
  simulam queda de energia, e a pasta não é sincronizada com o disco após a troca: nesse caso, a última gravação
  pode se perder. Detectar mudanças feitas por outro programa continua fora do protótipo.

### Etapa 3: editor com teclado

Medidos com PySide6 6.12.0, em um Intel Core i7-8665U, sem abrir janelas (modo `offscreen`).

- **262 testes aprovados** no total, 17 deles do layout. Os da janela usam teclas e acentos **simulados**. Quatro sequências de 400 ações
  aleatórias conferem, após cada ação, se a tela e os cards mostram o mesmo que o documento.
- 20 defeitos colocados de propósito na ligação entre a tela e o documento: **todos detectados**. Em algumas cópias, o
  Python também falhou ao encerrar (segfault), depois do resumo dos testes. A causa não foi confirmada. Isso não
  ocorreu nos testes da versão normal.
- Defeitos encontrados e corrigidos: `Alt+1` sem seleção digitava "1"; trocar uma seleção por letras iguais podia
  virar dois passos; exclusões seguidas com Delete não se juntavam quando a tecla vinha sem texto.

Comparação dos editores, sem o documento, com 50 mil palavras. Atraso por tecla em 95% das vezes, na posição mais lenta:

| Texto | `QTextEdit` | `QPlainTextEdit` |
|---|---|---|
| Parágrafos de 80 palavras | 6,6 ms | 4,8 ms |
| Parágrafos de 10 mil palavras | 54,6 ms | 59,6 ms |
| Uma só linha | 253 ms | 213,5 ms |

Editor ligado ao documento, com 50 mil palavras (95% das vezes):

| Texto | Atraso do EVR por tecla | Total por tecla | Mover, desfazer ou refazer (o mais lento) |
|---|---|---|---|
| Parágrafos de 80 palavras, 10 cards | 3,3 ms | 11,6 ms | 30,8 ms |
| Parágrafos de 80 palavras, 200 cards | 3,6 ms | 10,8 ms | 32,4 ms |
| Parágrafos de 80 palavras, com emoji | 5,5 ms | 12,0 ms | 34,9 ms |
| Parágrafos de 1.000 palavras | 2,4 ms | 16,4 ms | 34,9 ms |
| Parágrafos de 2.000 palavras | 2,3 ms | 22,9 ms | 43,9 ms |
| Uma só linha | 1,3 ms | **220,7 ms** | **241,3 ms: acima da meta** |

A meta de 16 ms vale para o atraso **adicional** do EVR, cumprida em todos os casos. O total inclui o Qt e mostra o que
a pessoa sente: a partir de cerca de 1.000 palavras no mesmo parágrafo, pode ficar lento. Mover, desfazer e refazer
passam da meta de 100 ms só com o texto em uma linha.

Para testar, em `prototipos/mover_desfazer/`:

```bash
uv run janela.py
QT_QPA_PLATFORM=offscreen uv run --no-project --python 3.12 --with pytest --with PySide6-Essentials==6.12.0 pytest -q
```

### Etapa 5: medição

Janela completa, 1920×1080, em uma tela X11 separada (Xephyr), com Python 3.12.15, PySide6 6.12.0 e um Intel Core
i7-8665U. O Xephyr pode ser mais lento do que a tela normal. Textos de 50 mil palavras, com a edição no meio. Valores em
ms, em 95% das vezes. "Tecla" mostra o atraso do EVR / total.

| Caso | Abrir | Tecla no roteiro | Tecla no card | Mover / desfazer / refazer | Divisória |
|---|---|---|---|---|---|
| Sem cards | 235 | 7,5 / 33,7 | - | **630 / 621 / 603** | 25 |
| 10 cards | 245 | 6,1 / 20,7 | 2,9 / 9,1 | 93 / 72 / 92 | 422 |
| 200 cards | 1775 | 7,1 / 21,3 | 3,9 / 14,9 | 85 / 76 / 89 | 736 |
| Mais um card de 50 mil palavras, em parágrafos | 313 | 6,0 / 20,5 | 10,2 / 18,0 | 96 / 65 / **101** | 481 |
| Parágrafos de 10 mil palavras, 10 cards | 704 | 3,5 / 151,2 | 2,1 / 9,4 | **202 / 166 / 187** | 422 |
| Uma só linha, 10 cards | 1499 | 1,8 / 585,1 | 2,2 / 10,1 | **607 / 546 / 568** | 615 |
| Mais um card de 50 mil palavras em uma só linha | 1556 | 4,7 / 18,2 | 5,9 / 564,7 | **106** / 87 / 89 | 650 |

Levar ao roteiro o card de 50 mil palavras: **472 ms**, em parágrafos, e **517 ms**, em uma só linha. Desfazer: **117 ms**
e **998 ms**. Maior uso de memória de todos os casos: 504 MB. Os números em negrito passam da meta de 100 ms.

- **Aprovado:** nenhuma perda ou duplicação encontrada; arquivos reabertos idênticos; um só passo por movimento; atraso
  adicional do EVR de até 10,2 ms por tecla (meta: 16 ms).
- **Reprovado:** mover, desfazer e refazer em até 100 ms. O caso mais comum é o do **primeiro card**, quando a coluna
  aparece e o `QTextEdit` reorganiza o texto até o ponto da leitura. Redimensionar também trava; não havia meta para isso.
- **Sem avaliação:** uso real, sem ajuda.

Só os editores, na mesma tela, ao mudar a largura com o leitor no meio do texto. O `QPlainTextEdit` foi testado com o
espaçamento padrão:

| 50 mil palavras | `QTextEdit`: largura / tecla | `QPlainTextEdit`: largura / tecla |
|---|---|---|
| Parágrafos de 80 palavras | 176 / 12,2 | **21** / 12,2 |
| Parágrafos de 10 mil palavras | 156 / 60,3 | 143 / 96,7 |
| Uma só linha | 327 / 408,1 | 327 / 413,5 |

**Recomendação na época, não adotada** (o usuário escolheu o `QTextEdit`): trocar para `QPlainTextEdit` e repetir toda a etapa 5. Nos parágrafos comuns, ele mudou a largura dentro
da meta; a janela completa ainda precisa confirmar isso. Ele não resolve parágrafos gigantes. Para eles, o editor deve
avisar e oferecer a divisão. Com 200 cards, criar só os visíveis.

### Edição dos cards

- Roteiro e cards usam a mesma base de edição e um só histórico, que guarda só o que mudou no card. Um card esvaziado
  continua existindo até ser apagado.
- Um trecho selecionado em um card pode virar um novo card, pelo mouse ou pelo teclado, ou ir para o roteiro, em um só
  passo. Soltar no próprio card não faz nada. Com o texto inteiro selecionado, o card é movido, sem deixar um vazio.
- **444 testes aprovados** no total. Ao todo, 25 defeitos foram colocados de propósito na edição e na extração. Um só foi
  detectado depois que o teste dele foi corrigido.
- **Arraste real no Xephyr:** 30 arrastes de trechos dos cards e 24 dos anteriores; 70 verificações, sem falhas.
- **Teclas mortas reais** no Xephyr, com ABNT2 e a composição do Qt (`QT_IM_MODULE=compose`): as frases com acentos, a
  substituição de uma seleção e o Ctrl+Z funcionaram no roteiro e em um card. **O IBus não foi testado.** Teste feito
  antes de incluir a extração de trechos.
- Nesse método, Ctrl+Z logo depois de `´` vira `ź`, antes de chegar ao EVR. O texto entra no histórico normalmente.

### Números das linhas

Pedido do usuário em 04/12/2026. Cada parágrafo escrito do roteiro recebe um número, desenhado na margem que a página
já tinha (nenhuma largura do texto é usada); linhas vazias ou só com espaços não contam. Por parágrafo, e não por linha
da tela, para que o número de um trecho não mude ao redimensionar. Os cards não são numerados.

Recalcular a numeração a cada mudança, com 50 mil palavras (95% das vezes): **1,4 ms** em parágrafos de 80 palavras e
**9,4 ms** com 50 mil linhas de uma palavra. No segundo caso, isso pesa na meta de 16 ms por tecla; se for um caso
real, recalcular só a partir do parágrafo editado.

### Projetos e salvamento automático

Pedido do usuário em 04/12/2026. Modelo híbrido, como o "hot exit" do Sublime Text: o projeto nasce na pasta oculta e
é salvo sozinho; "Salvar como" o leva para qualquer lugar. **Com isso, o protótipo passa a gravar arquivos de
verdade:** o formato ainda é experimental e vai precisar de migração.

- **Cada projeto é uma pasta** com `roteiro.md` dentro; o nome do projeto é o da pasta. Os projetos da primeira
  versão (arquivos soltos em `projetos/`) viram pastas sozinhos ao abrir; um que esteja aberto por um EVR antigo
  fica para a próxima vez.
- `uv run evr.py` reabre o último projeto ou, na primeira vez, cria "Sem título". `uv run janela.py` continua só
  com o exemplo, sem salvar.
- **Arquivo:** Novo projeto (pede o nome), Projetos (`Ctrl+O`: lista com nome, local e data; abre, cria ou abre uma
  pasta de outro lugar), Abrir recente, Salvar agora e Salvar como (cria a pasta do projeto no lugar escolhido; nunca
  usa uma pasta que já tenha conteúdo).
- **Pasta oculta** (`QStandardPaths.AppDataLocation`): `projetos/`, `copias/`, `travas/` e `recentes.json`. Os nomes
  de arquivo são válidos nos três sistemas (caracteres e nomes reservados do Windows).
- **Salvamento:** em uma thread, 2 s depois da última mudança ou a cada 30 s sem pausa, sempre com o estado mais
  recente. Fechar, trocar de projeto e criar um novo gravam antes; se falhar, a pessoa escolhe entre Salvar como,
  gravar por cima (só em mudança externa), descartar ou cancelar.
- **Mudança externa:** se o arquivo no disco não for o último que o EVR leu ou gravou, o salvamento automático para e
  avisa. Nada é gravado por cima sem confirmação.
- **Trava:** `QLockFile` impede abrir o mesmo projeto em duas janelas do mesmo computador. A trava de um EVR que
  caiu é removida ao abrir de novo (verificado).
- **Cópias de segurança:** antes de substituir o arquivo, no máximo uma a cada 10 minutos, até 20 por projeto. Ao
  sair da pasta oculta, o roteiro antigo também vira cópia, e a pasta vazia é removida (outros arquivos ficam).
- **Testes:** 38 novos, incluindo o salvamento real em segundo plano. Teste de fumaça do `evr.py` em uma pasta
  temporária: abrir, digitar, salvar sozinho, fechar e reabrir.
- **Limites:** a trava não protege entre computadores (por exemplo, o mesmo arquivo em uma pasta sincronizada aberto
  em dois). Entre ler o arquivo para conferir e trocá-lo, outro programa ainda pode gravar; a janela é de
  milissegundos. Encerrar o processo à força perde até 30 s de escrita. Não testado no Windows nem no macOS: os
  caminhos vêm do Qt, mas precisam ser conferidos lá.

### Cores personalizadas

Pedido do usuário em 04/12/2026, implementado antes de resolver o desempenho.

- **Perfis** (Exibir → Cor do tema): fundo, texto e negrito. Novo, editar, excluir e **Próximo perfil (F9)**. Claro e
  Escuro podem ser ajustados e restaurados. As outras cores da tela são misturas do fundo com o texto
  (`aparencia.cores_da_tela`). Ficam em `~/.config/EVR-prototipo/perfis.json`; um arquivo ilegível é renomeado, e
  nunca sobrescrito. O protótipo agora abre no último perfil escolhido.
- **Cores do card** (Editar → Cards → Cores do card, `Alt+C`): valem só para o perfil atual; "Seguir o perfil" as
  remove. Cada mudança é um passo do histórico. O card movido inteiro mantém as cores; um trecho tirado dele vira
  um card sem cores próprias. Levar o card ao texto descarta as cores, e desfazer as recupera.
- **Formato:** `evr-experimental/2`, com `cor-PERFIL="#FUNDO #TEXTO PESO"` na abertura do card. A versão 1 ainda é
  aberta.
- O diálogo mostra o contraste (WCAG) e avisa abaixo de 4,5:1, sem impedir.
- **Limites:** os perfis criados existem só neste computador. Em outro, as cores dos cards nesses perfis ficam no
  arquivo, mas não aparecem. Excluir um perfil também não apaga essas cores. Trocar o negrito do roteiro reorganiza
  o texto inteiro, o que, com 50 mil palavras, pode levar algumas centenas de milissegundos (não medido).

### Etapa 4: arrastar e soltar

- Dá para arrastar um trecho ou card para o roteiro ou para as colunas. Ctrl copia, exceto de uma coluna para outra,
  onde o card sempre é movido. Cada ação é um só passo, e Esc cancela.
- **Soltar só anota o destino.** A operação é feita depois que o arraste do Qt termina. Se o documento mudar antes
  disso, nada é movido. O arraste leva só um código, sem o texto: conteúdo de outros programas ou janelas é recusado.
- Os cards são arrastados pela faixa com pontos ou por qualquer parte fora do texto. Há lupa, marcas do destino e
  rolagem perto das bordas.
- **343 testes aprovados** no total (simulados). Ao todo, 21 defeitos foram colocados de propósito no arraste. Na
  primeira rodada, 19 de 20 foram detectados; com novos testes, o que faltava e mais um também foram.
- **Arraste real do Qt** em uma tela X11 separada (Xephyr), com o mouse simulado pelo XTest. Versão final: **40
  arrastes e 50 verificações em 5 rodadas, sem falhas** nem erro ao fechar. Antes dos últimos ajustes visuais: 64
  arrastes e 80 verificações, também sem falhas. Esse teste não faz parte da suíte automática.
- O teste real revelou um defeito que a simulação não mostrou: com Alt ou outras teclas, o Qt usava o próprio arraste,
  que leva o texto para outros programas e pode removê-lo do roteiro. Agora, só Shift sozinho fica com o Qt, para
  ajustar a seleção.
- Com 50 mil palavras (95% das vezes, modo `offscreen`), cada movimento sobre o texto, com a lupa, leva até 10 ms.
  Começar ou terminar o arraste leva até 9 ms quando as duas colunas já têm cards. **Sem nenhum card, leva 164 ms,
  acima da meta de 100 ms**, porque as colunas aparecem ou somem e todo o texto se reorganiza.
- Digitar um texto igual sobre uma seleção pode criar um passo sem efeito visível. Nada se perde, mas um Ctrl+Z pode
  parecer não fazer nada.

### Layout do PMT

- As divisórias são espelhadas, e a proporção se mantém. Cada coluna aparece só se tiver cards; no PMT, um card em
  qualquer lado mostra as duas. Com uma só coluna, ela mantém a largura que teria com as duas.
- Durante um arraste, as duas colunas aparecem para receber o trecho ou card. Depois, as vazias somem.
- Quando uma coluna aparece ou some, o trecho que estava no topo do roteiro continua no lugar.
- Sem cards, as linhas ficam longas em telas largas, porque o texto ocupa a largura toda, como no PMT.
- Cada movimento da divisória, com 50 mil palavras (95% das vezes, modo `offscreen`): 19 ms com 10 cards e
  **122 ms com 200 cards**. No editor, criar só os cards visíveis.

### Tela de estudo: cards longos

Medidos com PySide6 6.12.0, sem abrir janelas (modo `offscreen`). Não incluem mouse real nem a placa de vídeo.

| Caso | Abrir | Rolar a lista (95%) | Rolar o card (95%) | Mudar a largura |
|---|---|---|---|---|
| 1 card de 50 mil palavras, em parágrafos | 8 ms | 1,5 ms | 3,1 ms | 5 ms |
| 1 card de 50 mil palavras, em uma só linha | 271 ms | 11,9 ms | 11,5 ms | 96 ms |
| 200 cards de 300 palavras | 611 ms | 7,8 ms | 2,2 ms | **298 ms** |

- A roda do mouse só rola o card em foco; nos demais casos, rola a lista. No fim do card em foco, a lista não se move.
- Com 200 cards, mudar a largura dos lados trava. No editor, criar só os cards visíveis.
- Arrastar o texto de um card o seleciona. Para mover o card, a etapa 4 precisa de uma área própria para arrastar.

### Verificação inicial do Tk 9.0.4 (alternativa não escolhida)

Mantida só como registro.

Teste só com o `Text`, sem o documento nem os cards. O atraso vai da inserção, feita pelo programa, até o Tk
processar a atualização da tela.

| 50 mil palavras divididas em | Atraso por inserção (95% dos casos) |
|---|---|
| Parágrafos de 250 a 2.000 palavras | até 2,9 ms |
| Parágrafos de 5.000 palavras | 6,7 ms |
| Parágrafos de 10.000 palavras | 10,6 ms |
| Uma só linha | **461 ms: acima da meta** |

- Foi possível interceptar as inserções e exclusões, inclusive as de teclas simuladas.
- Emoji, acento combinado e espaço não separável foram lidos sem alteração. A aparência deles não foi verificada.
- Ainda não foram testados: teclas mortas com teclado real, IME, arrastar e soltar, Wayland, Windows e macOS.
