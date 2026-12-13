# Histórico: do protótipo à versão 0.1

> **Registro histórico.** Até 13/12/2026 o EVR era um protótipo em `prototipos/mover_desfazer/` (e a tela de estudo em
> `prototipos/tela_estudo/estudo.py`). Desde então o código está em `src/evr/` (a tela de estudo virou `visual.py`),
> os testes em `testes/` e as ferramentas em `ferramentas/`. Caminhos e comandos abaixo são os da época; os atuais
> estão no [README](../README.md#rodar-testar-e-gerar-o-build).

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
- **Versão:** uma só, `evr/1`, enquanto o EVR é construído: mudar o formato muda a versão 1 (e os testes), sem
  código para ler versões antigas. Qualquer outro formato é recusado com erro próprio, nunca lido pela metade.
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

Pedido do usuário em 04/12/2026, refeito em 13/12/2026 com o projeto como arquivo único. Modelo híbrido, como o "hot
exit" do Sublime Text: o projeto nasce na pasta oculta e é salvo sozinho; "Salvar como" o leva para qualquer lugar.

- **Cada projeto é um arquivo `NOME.evr`** (`pacote.py`): um banco SQLite com os arquivos do projeto na tabela
  `sqlar(name, mode, mtime, sz, data)`, o formato "SQLite Archive" do próprio SQLite, **sem compressão** (`sz` igual
  ao tamanho de `data`), e uma tabela `metadados` com o identificador do projeto. O roteiro é `roteiro.md`, no
  formato `evr/1`, conferido na volta antes de gravar. O nome do projeto é o do arquivo.
  - **Por que SQLite e não zip:** grava só o que mudou, em transação (uma queda nunca deixa o arquivo pela metade),
    sem reempacotar nem pasta de trabalho; busca de texto (FTS5) disponível para quando houver pesquisas.
  - **Identificação:** `PRAGMA application_id` = `0x45565231` (os bytes "EVR1" no cabeçalho, lidos sem abrir o
    banco) e `user_version` = 1. Outra versão, outro programa ou arquivo danificado (`quick_check`) são recusados.
  - **Diário `DELETE`, nunca WAL:** fora de uma gravação, o `.evr` está completo e sozinho, sem `-wal`/`-shm` ao lado;
    copiar ou mover com o EVR aberto leva o projeto inteiro. `synchronous=FULL`.
  - **`auto_vacuum=INCREMENTAL`** desde a criação (depois exigiria reescrever o arquivo). Ao fechar, se houver mais
    de 10 MB de dados apagados, o espaço volta ao disco (`incremental_vacuum`; no Python, o resultado precisa ser
    lido até o fim, ou quase nada é liberado: achado pelos testes).
  - **Nomes dentro do pacote** valem nos três sistemas (sem `..`, `/` no começo, caracteres e nomes reservados do
    Windows); nomes que só mudam nas maiúsculas são recusados, porque colidem no Windows e no macOS.
  - **Fora do EVR:** `sqlite3 ARQUIVO -Ax` extrai tudo (testado com o sqlite3 3.37 do sistema).
- **Nenhum caminho do computador fica dentro do arquivo.** O lugar do projeto é sempre onde ele foi aberto; os
  recentes lembram esse lugar. Um projeto levado para outro computador ou sistema abre e grava onde estiver
  (`uv run evr.py ARQUIVO` abre um `.evr` de qualquer lugar).
- `uv run evr.py` reabre o último projeto ou, na primeira vez, cria "Sem título". `uv run janela.py` continua só
  com o exemplo, sem salvar.
- **Arquivo:** Novo projeto (pede o nome), Projetos (`Ctrl+O`), Abrir recente, Importar pasta, Salvar agora, Salvar
  como e Exportar como pasta.
  - **Salvar como:** da pasta oculta, **move** (o arquivo sai de lá e as cópias de segurança seguem o projeto pelo
    identificador). De outro lugar, é uma **cópia** com identificador novo. Leva todos os arquivos do projeto, não
    só o roteiro. Nunca substitui um arquivo existente (o nome final é dado por um link, atômico; em discos sem
    links, confere e troca).
  - **Importar pasta:** cria um projeto com todos os arquivos de uma pasta, que fica como está. Um `roteiro.md` na
    pasta precisa ser do EVR; sem ele, o projeto começa vazio.
  - **Exportar como pasta:** grava as mudanças e monta os arquivos numa pasta temporária ao lado, que só no fim
    ganha o nome escolhido. Exportar e importar voltam iguais (testado).
- **Lista de projetos:** busca pelo nome (sem diferenciar acentos), colunas Criado e Modificado, ordenáveis pela
  data. Ao lado, os detalhes do selecionado: local, datas, palavras do roteiro, cards de cada lado e cópias de
  segurança. Ações: Abrir, Renomear (`F2`), Mostrar na pasta, Remover da lista (só os de fora da pasta do EVR; o
  arquivo fica), Mover para a lixeira (`Delete`) e Apagar permanentemente (`Shift+Delete`), que leva as cópias de
  segurança junto. No rodapé: Novo projeto, Abrir arquivo e Importar pasta.
- **Pasta oculta** (`QStandardPaths.AppDataLocation`): `projetos/`, `copias/` (uma pasta por identificador),
  `travas/` e `recentes.json`.
- **Salvamento:** em uma thread, 2 s depois da última mudança ou a cada 30 s sem pausa, sempre com o estado mais
  recente. Fechar, trocar de projeto e criar um novo gravam antes; se falhar, a pessoa escolhe entre Salvar como,
  gravar por cima (só em mudança externa), descartar ou cancelar.
- **Mudança externa:** detectada por `PRAGMA data_version` (outro programa gravou no banco) e pela identidade do
  arquivo (movido, apagado ou trocado). O salvamento automático para e avisa. Gravar por cima guarda antes uma cópia
  da versão de fora; nunca grava por cima de um arquivo que não seja do EVR. Salvar como depois de uma mudança
  externa não apaga o original.
- **Trava:** `QLockFile` por caminho impede abrir o mesmo arquivo em duas janelas do mesmo computador.
- **Cópias de segurança:** antes de mudar o arquivo, uma cópia inteira (pela cópia do próprio SQLite, que vale com o
  banco aberto), no máximo uma a cada 10 minutos, até 20 por projeto.
- **Conversão das pastas de 04/12:** `ferramentas/converter_pastas.py` (sem `--fazer`, só mostra). Cada pasta vira
  `NOME.evr`; a pasta original vai inteira para `copias/pastas-antigas/`.
- **Limites:** a trava não protege entre computadores (o mesmo arquivo numa pasta sincronizada aberto em dois). Uma
  pasta sincronizada (Dropbox, OneDrive, Google Drive) pode copiar o arquivo no meio de uma gravação; pastas de rede
  (SMB, NFS) têm travas pouco confiáveis para o SQLite. Cópias de segurança inteiras crescem com os arquivos de
  pesquisa (20 × o tamanho do projeto). Encerrar o processo à força perde até 30 s de escrita. Não testado no
  Windows nem no macOS.

### Barra lateral (primeira parte)

Pedido do usuário em 13/12/2026 (`barra_lateral.py`), para testar o projeto com vários arquivos.

- **Topo:** o projeto aberto, num dropdown com os projetos e "Todos os projetos…" (a lista completa).
- **Árvore:** os arquivos de dentro do `.evr`, pastas primeiro, o roteiro principal em negrito. Pastas abertas
  continuam abertas quando a árvore é refeita.
- **Arrastar do gerenciador de arquivos** (arquivos e pastas inteiras) traz uma **cópia** para dentro do projeto, na
  pasta onde se soltou (no vazio, na raiz). Um nome ocupado ganha um número ("NOME 2.md"): nada é substituído, nem o
  roteiro. Tudo numa transação só; limite de 1 GB por arquivo (o padrão do SQLite). Links simbólicos e o lixo do
  sistema (`.DS_Store`...) ficam de fora.
- **Arrastar dentro da árvore** leva arquivos ou pastas inteiras para outra pasta. A árvore nunca muda sozinha com o
  arraste: o projeto muda e ela é refeita.
- **Delete** (ou botão direito) tira do projeto e põe na **lixeira do sistema**, de onde dá para recuperar; se a
  lixeira recusar, nada sai. O roteiro principal não se move nem se apaga.
- **Abas, como no Sublime (`abas.py`):** um clique num arquivo abre a **aba prévia** (título apagado); clicar em
  outro arquivo troca o arquivo da mesma aba. **Dois cliques** (ou Enter) fixam a aba; editar uma prévia também a
  fixa. A aba do roteiro (texto e cards) não fecha, mas muda de lugar e de painel. Um clique numa pasta abre
  ou fecha a pasta.
- **Textos de apoio** (UTF-8) são editados na aba e gravados no `.evr` 2 s depois da última tecla, ao fechar a aba e
  antes de trocar de projeto ou sair; mantêm o BOM e as quebras de linha (`\r\n`) que tinham. O que não é texto
  (PDF, imagem) mostra uma página com "Abrir no programa padrão", numa **cópia temporária**: o que mudar lá não
  volta ao projeto.
- **Roteiro em destaque:** sempre no topo da árvore, na cor de foco do tema, em negrito e com o selo ROTEIRO.
- **Dois lados (grupos de abas), como as colunas do Sublime:** "Abrir ao lado" (botão direito na árvore) abre no
  grupo da direita, que só aparece com algo nele e some quando a última aba fecha; "Mover para o outro lado"
  (botão direito na aba) leva a aba com o texto não salvo e o desfazer. O clique na árvore abre no lado usado por
  último. Um arquivo nunca fica aberto nos dois lados. Texto se arrasta (ou
  recorta e cola) entre arquivos de apoio.
- **Divisão da tela (Exibir → Divisão da tela):** uma tela só, lado a lado ou um embaixo do outro. Dividida, o
  segundo painel fica aberto mesmo vazio ("Arraste uma aba para cá"), esperando abas; "Uma tela só" traz as abas
  dele de volta, como estavam, e o fecha. Abrir algo no outro painel com a tela inteira usa a última divisão.
- **Arrastar abas entre painéis:** dentro da barra, o arraste só muda a ordem; puxada para fora da barra (acima ou
  abaixo), a aba vira um arraste e, solta no outro painel (barra, conteúdo ou o aviso de vazio), muda de painel com
  o texto não salvo e o desfazer. O painel que vai receber fica marcado.
- **O roteiro (a mesa) também muda de painel e de posição (13/12):** só não fecha. A árvore, "Abrir no outro
  painel" e "Uma tela só" o encontram onde estiver; lado a lado, o painel onde a mesa está reserva a largura dela
  para os arrastes. Os menus dizem "Abrir no outro painel" e "Mover para o outro painel",
  que servem às duas orientações. Lado a lado, o painel principal reserva a largura da mesa com as colunas de
  arraste; empilhados, não reserva (só aumentaria a largura mínima da janela). Ainda não é lembrada ao reabrir.
- **Arrastar para dentro e para fora da mesa (13/12):**
  - **Para dentro:** texto de um arquivo de apoio ou de outro programa, solto no texto do roteiro, entra ali; solto
    numa coluna, vira um card novo. Mover é o padrão (a origem apaga, se ela deixar), Ctrl copia; origem que só
    permite copiar (um navegador) é sempre cópia. Passa pelas regras de colar e pelo desfazer do roteiro.
  - **Para fora:** o arraste da mesa leva também o texto puro (sem as marcas de formatação). Solto num arquivo de
    apoio aberto em aba, **move**: o trecho, o trecho do card ou o card sai do roteiro, num passo do desfazer; Ctrl
    copia. Solto em **outro programa, sempre copia**: a resposta de outro programa não é confiável o bastante para
    apagar parte do roteiro.
  - Continua recusado: o arraste de outra janela do EVR (ou um antigo) e texto de fora durante um arraste da mesa.
  - **Falha corrigida (13/12):** soltar o roteiro num arquivo de apoio derrubava o app (segfault). Causa:
    `QDrag.target()` lido depois do arraste; o Qt guarda o alvo como ponteiro cru, e as colunas que a mesa abre e
    fecha no arraste o deixavam apontando para um widget destruído. Agora o editor de apoio avisa a mesa ao aceitar
    o texto (`EditorTexto.recebeu` → `Janela.recebido_fora`), sem `target()`. Junto: o editor de apoio responde
    "mover" (o Qt respondia "copiar" e o texto ficava nos dois lugares) e, com o lado aberto, o grupo principal
    reserva a largura da mesa com as colunas (o lado não é mais empurrado e o alvo não foge do mouse).
    Verificação com arraste real: `ferramentas/no_xephyr.sh abas`.
- **Hierarquia:** nova pasta e novo arquivo (botões no título ARQUIVOS e botão direito), renomear (F2). O nome é
  pedido num campo no topo da árvore (Enter confirma, Esc cancela); `/` cria as pastas do caminho de uma vez
  ("A/B/C"), adotando a grafia das pastas que já existem ("pesquisa/x" entra em "Pesquisa"). O que foi criado fica
  selecionado, então o próximo "+" cria dentro dele. Uma pasta que fica vazia ao mover ou apagar continua existindo.
  Pastas vazias são guardadas no `.evr` (linha de pasta do `sqlar`, como o `sqlite3 -A` faz) e exportadas. Mover, renomear e
  apagar levam junto as abas abertas; o que se escreveu numa aba apagada é gravado antes e vai para a lixeira.
- **Exibir → Barra lateral:** Mostrar (`Ctrl+\`), À esquerda, À direita. Ainda não é lembrado ao reabrir.
- Maiúsculas e minúsculas comparadas com `casefold` do Python, não com o `lower()` do SQLite, que só conhece A-Z:
  "Ação" e "AÇÃO" colidem.
- Toda operação usa a trava do salvamento automático e é recusada depois de uma mudança externa.
- **Falta:** vários roteiros por projeto, desfazer nos textos de apoio além do da própria aba, lembrar abas abertas,
  largura ajustável, lembrar lado e largura, arrastar da árvore para fora, arrastar abas para a árvore.

### Texto aparado

Regras (`aparar.py`, sem interface), no roteiro e nos cards: nenhuma linha termina com espaços ou tabs; no máximo uma
linha vazia seguida (só espaços conta como vazia); nenhuma vazia no começo nem no fim. O recuo no começo da linha e
os espaços no meio dela não são mexidos.

- **Enquanto se escreve:** Enter, Backspace, Delete, colar e recortar abrem um bloco de edição, deixam o Qt fazer a
  mudança, aparam em volta dela e fecham o bloco: o Qt avisa uma mudança só, que vira **uma troca** no documento. Letras
  e acentos não passam por isso.
- **A linha do cursor** não é mexida nem removida e separa as vazias em volta. Sem isso, não daria para digitar um
  espaço antes da próxima palavra nem abrir espaço entre dois parágrafos (Enter, Enter, escrever).
- **Ao sair da linha editada** (tecla, clique ou saída do editor), ela é aparada, e a linha vazia do cursor passa a
  contar como vazia. Só onde a pessoa editou: andar por um texto antigo não muda nada. A região vai até a linha com
  texto mais próxima de cada lado, então um trecho bagunçado encostado na edição também é arrumado.
- **Desfazer:** esse acabamento entra no passo da última edição, se ela for do mesmo texto (`acabamento=True` em
  `Documento.substituir` e `editar_card`). Um Ctrl+Z desfaz os dois. Outras operações (guardar em card, levar ao texto,
  desfazer) esquecem o acabamento pendente.
- **Nunca durante** um arraste, com uma seleção ativa ou na composição de um acento.
- **Editar → Aparar texto:** aplica as regras no texto em foco inteiro (roteiro ou card), em um passo, mexendo só nas
  linhas que mudam.
- **Fica de fora:** arrastar e soltar e levar um card ao texto não aparam a junção.
- **Defeito do Qt 6.12 encontrado:** Enter numa linha vazia **com formato de parágrafo** (altura de linha, margem) não
  cria a linha: só zera o formato dela. Com vários Enters, um em cada dois se perdia, e a linha ficava com outro
  espaçamento. O EVR agora cria o parágrafo ele mesmo (`insertBlock`), como já fazia no Shift+Enter.

### Metadados do projeto

Campos livres do projeto, como no PMT-cross (reimplementado, sem usar o código dele): chave → texto ou lista de
textos, na ordem em que foram criados. `Estado.metadados` é uma tupla de pares; `TrocaMetadados` troca todos de uma
vez, num passo do histórico.

- **Tela:** Arquivo → Metadados… (`metadados_dialogo.py`): uma linha por campo, com Chave, Tipo (Texto ou Lista),
  Valor e ×, e "+ Adicionar campo". Na lista, itens separados por `;` (itens vazios saem). Linha toda vazia é
  ignorada; chave repetida ou valor sem chave destacam a chave e impedem salvar. Diferente do PMT, onde a última
  chave repetida vencia sem aviso, e onde o painel ficava sempre visível (no EVR, a área útil é do texto).
- **Arquivo:** no cabeçalho, em TOML: `[metadados]` com `chave = "valor"` ou `"chave com espaço" = ["a", "b"]`. Lido
  com `tomllib` (biblioteca padrão) e gravado por um escritor próprio; caracteres de controle vão escapados. Só
  `formato` e `[metadados]` são aceitos no cabeçalho, e os valores só podem ser texto ou lista de textos, numa linha.
- **Uso pela IA:** no PMT, os metadados entram no pedido de roteiro à IA. No EVR, a IA é extensão e ainda não existe.

### Formatação de trechos

Negrito, itálico, sublinhado e marca-texto, no roteiro e nos cards. Modelo em `formato.py` (intervalos por estilo,
nunca cobrindo uma quebra de linha); no documento, cada troca de texto leva a formatação do trecho que sai e do que
entra, e `TrocaFormato` troca só a formatação. No arquivo (`evr/1`): `**negrito**`, `_itálico_`,
`++sublinhado++`, `==marca==`.

- **Como usar:** a **BarraFormato**, junto da seleção no roteiro (N, I, S, Marca, Limpar), com fundo 85% opaco.
  Com o mouse, não aparece com o botão apertado; depois de soltar, espera o próximo movimento: subindo, aparece acima
  da seleção; descendo, abaixo, centrada no mouse (no caminho da mão). Parado, aparece após 0,7 s. Pelo teclado,
  fica do lado para onde a seleção cresce; Editar → Formatação, com Ctrl+B,
  Ctrl+I, Ctrl+U, Ctrl+Shift+H (marca-texto) e Ctrl+Espaço (limpar), também nos cards e no menu do botão direito.
  Com um trecho todo num estilo, o comando o desliga; senão, liga no trecho inteiro. Sem seleção, vale para o que se
  digitar em seguida. Digitar logo depois de um trecho formatado continua no mesmo estilo, como no Word.
- **Na tela:** cada estilo marca o texto com uma propriedade própria do `QTextCharFormat`, além da aparência;
  a formatação do que se digita é lida da tela e enviada ao documento. O negrito do trecho fica 300 mais grosso que
  o texto em volta (até 900), inclusive com o negrito do perfil. O itálico é inclinado pelo Qt (a Literata do
  protótipo não tem itálico próprio). O marca-texto mistura um amarelo ao fundo do tema ou do card.
- **Aparar** só apaga caracteres na tela, sem reinserir texto, para não perder a formatação.
- **Ainda não:** colar de outros programas trazendo a formatação (etapa 4); hoje, o texto colado fica com a
  formatação do ponto onde entra.
- **Atenção:** Ctrl+Espaço troca o método de entrada em alguns sistemas (ex.: fcitx). No IBus padrão é Super+Espaço.

### Tempo de fala

`tempo_fala.py`, sem interface. Duração = palavras ÷ velocidade (palavras por minuto), arredondada ao segundo e
mostrada como "~0:24", "~12:05" ou "~1:02:03". As palavras são contadas como na barra (o que está entre espaços).

- **Sequência:** bloco de linhas seguidas sem linha vazia entre elas. Com o texto aparado, há no máximo uma vazia
  entre blocos, então a divisão fica sempre clara.
- **Margem direita:** a duração na primeira linha de cada sequência, em 12 pt. Com a duração visível, a margem
  direita passa de 56 para 104 px (o texto fica um pouco mais estreito); escondida, volta a 56. Calculada uma vez por
  mudança do texto (2,2 ms com 50 mil palavras); a área visível é redesenhada quando alguma duração muda.
- **Barra:** "N palavras · ~T de fala"; com seleção, o tempo do trecho. A velocidade é um valor da barra (clique ou
  roda), gravada nas preferências (`exibicao.fala_ppm`, de 100 a 200, padrão 150; valor estranho volta ao padrão).
- **Limites:** é uma estimativa simples. Números ("2026"), siglas e pausas não são tratados à parte, e 150 ppm é
  só um ponto de partida: o certo é ajustar para quem vai falar.

### Vídeo gravado e live: marcações, escaleta, exportar e localizar

Pedido de 10/12: atender o vídeo gravado e o planejamento da live desde o início. `escaleta.py` e `localizar.py`
têm as contas, sem interface; a janela só as liga ao menu.

- **Marcações como estilos.** "Não falado" (`nota`) e "título de seção" (`secao`) entraram em `formato.ESTILOS`.
  Por isso, desfazer, mover para card, colar entre editores e salvar funcionam sem código novo, e os testes
  aleatórios da formatação já as incluem. O título não é um tipo de parágrafo: é o texto marcado. Uma linha com
  algum trecho de título começa uma seção; o comando marca sempre a linha inteira.
  **Enter no fim de um título** começa uma linha de texto comum, como no Word; Enter no meio dele mantém as duas
  partes como título. Os outros estilos (negrito etc.) continuam.
- **Arquivo.** `%%não falado%%` (como os comentários do Obsidian) e `§§título§§`. `%` e `§` digitados passam a ser
  protegidos com `\`. Um `%` ou `§` sozinho e sem proteção, de arquivos anteriores, continua sendo lido como texto:
  um dos projetos reais tinha `+4%`. Os 5 projetos da pasta do app abriram sem mudança.
- **Tempo fixo.** `+M:SS` ou `+H:MM:SS`, separado por espaços, **só** dentro de um trecho não falado ou de um título.
  Na fala, "+2:00" é texto comum: nenhum número digitado vira tempo por acidente. Inserir tempo fixo pergunta a
  duração e insere a marca já como não falado.
- **Tempos.** A margem, a barra, a escaleta e os capítulos usam a mesma conta: palavras faladas ÷ ppm + tempo fixo.
  A duração das sequências agora vem do documento (texto e formatação), em segundos.
- **Capítulos.** `M:SS Título`, um por linha. O primeiro sempre começa em 0:00: a fala antes do primeiro título vira
  "Início". **Não validado:** as regras do YouTube para capítulos (mínimo de capítulos e de duração) não são
  conferidas.
- **Exportar fala.** Numa linha de onde saiu um trecho, os espaços seguidos viram um só; as outras linhas ficam como
  foram escritas. A gravação troca o arquivo de uma vez.
- **Localizar.** Ignora maiúsculas e acentos sem mudar as posições (cada letra é comparada com a mesma letra sem
  acento). A ordem é a da tela: roteiro, cards da esquerda, cards da direita. A barra de formatação não aparece sobre
  o resultado enquanto o foco está na busca.
- **Medido** (sem interface, ~38 mil palavras com 63 títulos e 80 notas): analisar 4,4 ms, sequências 0,7 ms,
  exportar 1,0 ms. Tudo roda depois de uma pausa na digitação, como antes.
- **Limites.** O horário da live não é gravado. Um título só tem nome, sem duração planejada (a duração prevista é
  dada pelo tempo fixo). Não há modo de leitura nem teleprompter. A busca ainda não filtra por marcação.

### Barra de edição

Uma linha baixa no rodapé (`barra_edicao.py`), com cara de barra de situação: só texto, cada ajuste mostra o valor
atual. Exibir → Barra de edição esconde (a escolha fica gravada).

- **Esquerda:** palavras do roteiro, sem os cards; com um trecho selecionado, "N palavras selecionadas de T". Conta
  300 ms depois da última mudança, para não pesar na digitação.
- **Direita:** perfil de cores (o mesmo menu de Exibir → Cor do tema), tamanho (10 a 32 pt), peso (Extrafina 200,
  Fina 300, Normal 400, Média 500, Seminegrito 600), espaço entre letras (-2% a +15%), negrito (`N`) e
  **· Espaços**: espaços como pontos e tabulações como setas, no roteiro e nos cards, como o `draw_white_space` do
  Sublime Text, e um **¶** nas linhas em branco. Desenhados pelo EVR (e não pela opção `ShowTabsAndSpaces` do Qt,
  que usa a cor do texto e atrapalhava a leitura), na cor do texto com 35% de opacidade, só nas linhas visíveis.
  Começa desligado; também em Exibir → Mostrar espaços; gravado nas preferências.
- **Clique** abre as opções; **a roda do mouse** sobre o valor passa para o vizinho, sem abrir nada. Os botões não
  tiram o foco do texto.
- **Atalhos:** `Ctrl+=` (ou `Ctrl++`), `Ctrl+-` e `Ctrl+0` (tamanho padrão), em Exibir.
- **Desempenho:** o valor muda na barra na hora, mas o texto só é refeito 150 ms depois do último pedido. Refazer um
  roteiro de 50 mil palavras leva centenas de milissegundos; a cada passo da roda, a tela travaria.
- **Onde fica:** tamanho, peso e espaço vão em `exibicao`, no mesmo arquivo dos perfis, e valem para todos os
  perfis. Um valor estranho volta ao padrão sem invalidar o arquivo (os perfis não se perdem). O negrito continua
  sendo do perfil e engrossa o peso escolhido em 300, até 900.
- **Cards:** acompanham o roteiro na proporção do padrão (11 para 14), arredondada a meio ponto.

### Cores personalizadas

> **Proteção contra perda (04/12):** um ajuste do Escuro foi perdido com "Restaurar padrão", que não pedia
> confirmação, e as preferências não tinham cópias. Agora Restaurar padrão e Excluir perfil perguntam antes (Enter
> escolhe Não), e cada gravação que muda o arquivo guarda o anterior em `perfis-copias/`, ao lado do `perfis.json`
> (até 30 cópias).

Pedido do usuário em 04/12/2026, implementado antes de resolver o desempenho.

- **Perfis** (Exibir → Cor do tema): fundo, texto e negrito. Novo, editar, excluir e **Próximo perfil (F9)**. Claro e
  Escuro podem ser ajustados e restaurados. As outras cores da tela são misturas do fundo com o texto
  (`aparencia.cores_da_tela`). Ficam em `~/.config/EVR-prototipo/perfis.json`; um arquivo ilegível é renomeado, e
  nunca sobrescrito. O protótipo agora abre no último perfil escolhido.
- **Cores do card** (Editar → Cards → Cores do card, `Alt+C`): valem só para o perfil atual; "Seguir o perfil" as
  remove. Cada mudança é um passo do histórico. O card movido inteiro mantém as cores; um trecho tirado dele vira
  um card sem cores próprias. Levar o card ao texto descarta as cores, e desfazer as recupera.
- **Formato:** `cor-PERFIL="#FUNDO #TEXTO PESO"` na abertura do card.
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
