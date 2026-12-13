# EVR

Editor de texto para roteiristas. O núcleo atende o roteiro falado: uma pessoa falando, com marcações no texto. Os
outros gêneros (TV, séries, cinema) vêm como extensões. O roteiro fica no **veio principal**; o que está fora
dele, mas é importante demais para apagar, fica guardado em **cards**.
Extensível por pacotes (Windows · Linux · macOS).

> **Para retomar o trabalho:** [docs/CONTINUAR.md](docs/CONTINUAR.md).
>
> **Estado: versão 0.1, a primeira para Linux e Windows.** Ainda inicial: guarde cópias dos roteiros importantes. O
> desempenho com roteiros muito longos ainda não atinge a meta. Como se chegou aqui: [docs/HISTORICO.md](docs/HISTORICO.md).
> O que está em **Decidido** foi definido; o restante é proposta e pode mudar.

## Rodar, testar e gerar o build

Exige [uv](https://docs.astral.sh/uv/). Na pasta do projeto:

```bash
uv run evr [ARQUIVO]                                 # abre o EVR (ARQUIVO: um projeto .evr, opcional)
QT_QPA_PLATFORM=offscreen uv run pytest -q           # testes, sem abrir janelas
uv run --group build pyinstaller evr.spec --noconfirm  # build em dist/EVR/ (no sistema em que rodar)
```

Os projetos ficam na pasta de dados do sistema: `~/.local/share/EVR` no Linux, `%APPDATA%\EVR` no Windows.

O GitHub Actions ([build.yml](.github/workflows/build.yml)) roda os testes no Linux e no Windows e gera os dois
builds. Numa tag `vX.Y.Z`, cria uma Release em rascunho com `EVR-linux-x86_64.tar.gz` e `EVR-windows-x86_64.zip`.
Licenças de terceiros: [licencas/TERCEIROS.md](licencas/TERCEIROS.md).

```
src/evr/       o programa (app.py é a entrada; visual.py, os temas e a mesa; janela.py, o editor)
testes/        testes automáticos (pytest)
ferramentas/   testes com mouse e teclado reais (Xephyr) e defeitos propositais
licencas/      textos e avisos das licenças, copiados para o build
docs/          decisões, histórico e o ponto de retomada
```

## Decidido

- **Nome:** EVR.
- **Público:** roteiristas. O núcleo atende quem escreve roteiros falados longos; os outros gêneros vêm como
  extensões.
- **Núcleo (o básico):** o veio principal com os cards e as **marcações no texto**, como no PMT-cross: etiquetas com
  legenda e cor, aplicadas a trechos do texto e dos cards. É o roteiro de uma pessoa falando.
- **Foco:** organizar ideias em cards.
- **Card:** texto que não está no veio principal, mas é importante o suficiente para não ser apagado.
- **Dois lados:** esquerda e direita são espaços livres para separar os cards. Quem escreve decide o que cada lado
  significa e pode mudar de ideia; o EVR não define categorias fixas.
- **Interface:** PySide6, com as [condições da LGPLv3](docs/INTERFACE.md).
- **Editor do roteiro:** `QTextEdit`.
- **Metadados do projeto (05/12, como no PMT-cross):** campos livres, chave → texto ou lista de textos, em
  Arquivo → Metadados…. Ficam no cabeçalho do roteiro (`[metadados]`, TOML). Confirmar o diálogo é um passo do
  histórico; chave repetida ou valor sem chave impedem salvar, com o motivo.
- **Formatação de trechos (mudou em 05/12; antes não havia):** negrito, itálico, sublinhado e marca-texto em trechos
  do roteiro e dos cards, pela **BarraFormato**, que aparece junto da seleção (inspirada na Minibarra de Ferramentas do Word) e por Ctrl+B,
  Ctrl+I, Ctrl+U; Ctrl+Espaço limpa. A formatação anda com o texto (mover para card, desfazer) e é gravada como
  Markdown (`**negrito**`, `*itálico*`). **Marcas digitadas continuam texto comum:** `#`, `**` e `:::` escritos à mão
  não formatam nada e não são apagados (no arquivo, são protegidos com `\`). Colar de outros programas traz só
  negrito, itálico, sublinhado e marca-texto. Em construção, por etapas: veja [CONTINUAR](docs/CONTINUAR.md).
- **Cards longos:** um card pode ter um texto enorme e, nesse caso, tem rolagem própria.
- **Tempo de fala (mudou em 04/12; antes não havia):** como a velocidade varia de pessoa para pessoa, ela é um ajuste
  visível em palavras por minuto (de 100 a 200, começando em 150), e todo tempo aparece como estimativa ("~"). Uma
  **sequência** é um bloco de linhas seguidas, sem linha vazia entre elas; a duração de cada uma fica na margem
  direita, na primeira linha do bloco (Exibir → Duração das sequências esconde). A barra de edição mostra o tempo do
  roteiro inteiro ou do trecho selecionado. Só conta o veio principal, não os cards.
- **Vídeo gravado e live desde o início (10/12):** o núcleo atende os dois usos do roteiro falado.
  - **Marcações do roteiro** (Editar → Marcações do roteiro): **não falado** (`Ctrl+Shift+N`; instruções de
    gravação, de edição ou de cena) e **título de seção** (`Ctrl+Shift+T`; vale para a linha inteira). Nenhum dos
    dois conta no tempo nem nas palavras. São estilos como o negrito: andam com o texto, entram no desfazer e são
    gravados como `%%não falado%%` e `§§título§§`.
  - **Tempo fixo** (`Ctrl+Shift+P`): `+M:SS` dentro de um trecho não falado ou de um título soma um tempo que não vem
    de palavras (intervalo, demonstração, perguntas do público). Na fala, o mesmo texto é texto comum.
  - **Escaleta e capítulos** (Exibir, `Ctrl+E`): cada seção com início e duração; na live, também o horário a partir
    da hora de início. Copia os capítulos (`M:SS Título`, para a descrição) ou a escaleta (tabulações).
    Os tempos são estimativas: num vídeo editado, os capítulos precisam ser conferidos no vídeo final.
  - **Exportar fala** (Arquivo, `Ctrl+Shift+E`): só o texto falado, em `.txt`, sem cards, títulos, trechos não
    falados nem formatação. Serve para teleprompter.
  - **Localizar** (`Ctrl+F`, `F3`, `Shift+F3`): no roteiro e nos cards, sem diferenciar maiúsculas nem acentos.
- **Layout do PMT:** o veio principal fica no centro, com divisórias que redimensionam as áreas. Cada coluna sem
  cards desaparece; sem nenhum card, o veio ocupa a largura toda. Com as duas, o padrão são três partes iguais.
- **Cor do tema:** o padrão é o escuro. Em Exibir → Cor do tema, há Claro, Sistema, Escuro e os perfis criados.
  Sistema acompanha o computador; se ele não informar a cor, vale o escuro.
- **Perfis de cor:** cada perfil tem cor de fundo, cor do texto e negrito. Claro e Escuro podem ser ajustados e
  restaurados, mas não excluídos; os outros são criados por quem escreve. As demais cores da tela são calculadas a
  partir do fundo e do texto. Um atalho alterna entre os perfis. Os perfis ficam nas preferências do computador.
- **Negrito:** é de exibição e vale para todo o texto. Não acrescenta marcas ao texto nem à exportação. Ele
  engrossa o peso escolhido (+300): fina com negrito continua mais fina que normal com negrito.
- **Cores do card:** cada card pode ter fundo, texto e negrito próprios, **um conjunto por perfil**. Sem cores para o
  perfil atual, o card segue o perfil. As cores ficam no roteiro e entram no histórico de desfazer.
- **Tela cheia:** o EVR sempre abre em tela cheia.
- **Menu superior:** Arquivo, Editar, Exibir e Ajuda, visível também em tela cheia: é o que as pessoas esperam
  encontrar e mostra que há mais recursos.
- **Etiqueta no card:** uma faixa colorida na borda, sem o nome. O papel fica livre para as cores do card.
- **Sem botão "Novo card":** os cards nascem de trechos do roteiro ou de outros cards. Um trecho selecionado em um
  card e levado para fora dele vira um novo card.
- **Extensões:** o editor pode receber novos recursos por pacotes. **Primeiro o básico**, completo sem extensões.
  Depois, cada gênero é uma extensão que acrescenta elementos próprios ao roteiro:
  - **TV:** os apresentadores e o que cada um fala.
  - **Séries e cinema:** o roteiro principal, com o registro das personas de cada personagem.
  - **IA** e **transcrição por voz**.
- **Projeto (13/12):** um projeto é **um arquivo só, `NOME.evr`**, que a pessoa move e copia como um objeto, em
  qualquer sistema. Por dentro é um banco **SQLite** com os arquivos do projeto na tabela `sqlar` (o formato "SQLite
  Archive", sem compressão): o roteiro (`roteiro.md`, no formato `evr/1`) e, depois, pastas, outros Markdown e
  pesquisas. Diário `DELETE` (nunca WAL: fora de uma gravação, o arquivo está sempre completo e sozinho),
  `application_id` próprio, `user_version` e `auto_vacuum` incremental. Quem tiver a ferramenta `sqlite3` extrai tudo
  sem o EVR (`sqlite3 ARQUIVO -Ax`); Arquivo → Exportar como pasta faz o mesmo pelo EVR.
  Um projeto novo nasce na pasta oculta do app (AppData no Windows, Application Support no macOS, `~/.local/share` no
  Linux) e é salvo sozinho. Arquivo → Salvar como **move** o projeto da pasta oculta para onde a pessoa escolher, e o
  salvamento automático passa a gravar lá; os recentes lembram o lugar. **Nenhum caminho fica dentro do arquivo:** o
  lugar do projeto é sempre onde ele foi aberto, então um projeto levado para outro computador ou sistema grava no
  lugar novo. Ao abrir, o EVR reabre o último projeto. Arquivo → Projetos lista os da pasta oculta e os recentes de
  outros lugares; ali se abre um arquivo, importa uma pasta, renomeia, manda para a lixeira ou apaga de vez.
- **Números das linhas:** cada linha escrita do roteiro (cada parágrafo, terminado com Enter) tem um número na margem
  esquerda; as linhas vazias não recebem número nem contam. Não depende da largura da coluna. É só de exibição: não
  entra no texto nem na exportação. Exibir → Números das linhas esconde.
- **Texto aparado:** no roteiro e nos cards, no máximo uma linha vazia seguida, nenhuma no começo ou no fim, e
  nenhum espaço no fim das linhas. É garantido enquanto se escreve (Enter, apagar, colar, recortar), sem mudar nada
  escondido: Enter a mais numa linha vazia não faz nada. Enter no começo de uma linha, quando a linha vazia
  acima dela seria aparada (no começo do texto ou depois de outra vazia), deixa o cursor nessa linha nova, para
  escrever ali (mudou em 10/12: antes não havia como criar uma nova linha 1). A linha do cursor é a exceção
  enquanto se está nela, e é aparada ao sair. Um Ctrl+Z desfaz a edição e o acabamento juntos. Textos antigos só mudam onde se edita, ou com
  Editar → Aparar texto.
- **Área útil:** o máximo de espaço para o texto, sem título na tela. O nome do roteiro fica na barra de
  título da janela e, em tela cheia (quando ela some), no canto da barra de menu. A situação (salvo, avisos) fica no
  mesmo canto; um problema ao salvar aparece em destaque. O menu superior continua sempre visível. O rodapé tem só a
  barra de edição, que Exibir → Barra de edição esconde.
- **Barra de edição:** uma linha baixa no rodapé, como uma barra de situação. Mostra as palavras do roteiro (ou do
  trecho selecionado) e os ajustes rápidos da exibição: perfil de cores, tamanho, peso (de extrafina a seminegrito),
  espaço entre letras, negrito e mostrar espaços (pontos e setas apagados, como no Sublime Text, e ¶ nas linhas
  em branco; começa desligado). Clicar num valor abre as opções; rolar o mouse sobre ele passa para o vizinho.
  `Ctrl+=`, `Ctrl+-` e `Ctrl+0` mudam o tamanho. Tamanho, peso e espaço valem para todos os perfis, são deste
  computador e nunca entram no roteiro; os cards acompanham o roteiro na mesma proporção.
- **Salvamento automático:** em segundo plano, depois de uma pausa na escrita ou a cada 30 s sem pausa, e ao fechar.
  Nunca grava por cima de uma mudança feita por outro programa, impede abrir o mesmo projeto em duas janelas e
  guarda cópias de segurança.
- **Repositório:** próprio, separado do PMT.

## Visão (proposta)

Cortar sem medo de perder: **tirar um trecho do roteiro não significa apagá-lo**. Quem escreve mantém o veio
principal enxuto e encontra, quando precisar, tudo o que decidiu guardar.

1. **Escrever** o veio principal como um texto contínuo.
2. **Guardar** em um card um trecho retirado do texto.
3. **Organizar** e encontrar os cards sem sair do roteiro.
4. **Aproveitar** um card, levando-o ao ponto certo do veio principal.

## Modelo do produto (proposta)

| Conceito | O que é |
|---|---|
| **Roteiro** | Um documento com o veio principal, os cards, as etiquetas e os metadados |
| **Veio principal** | O texto contínuo do roteiro; só ele conta no total de palavras |
| **Card** | Texto guardado fora do veio principal; não é uma seção nem um resumo dele |
| **Lado** | Esquerda ou direita; cada card fica em um deles, e o significado é livre |
| **Etiqueta** | Classificação de trechos do veio principal e de cards, independente do lado |

- **Nenhuma regra depende do significado do lado:** os dois oferecem os mesmos recursos, e os cards podem passar
  livremente de um para o outro.
- **Mover é o padrão:** o trecho sai de um lugar e entra no outro em uma só operação, com um só desfazer.
  Ele nunca some nem aparece nos dois lugares por acidente.
- **Copiar é explícito:** a cópia é independente do original.
- **Apagar é diferente de guardar:** um card apagado pode ser recuperado, mesmo depois de reabrir o roteiro,
  até ser excluído definitivamente.
- **Cards de qualquer tamanho:** o texto longo rola dentro do card, que pode ser ampliado até a altura do lado.
- **Ordem do roteiro:** títulos e marcações organizam o veio principal; os cards não definem a ordem do texto.

## Primeira versão (proposta)

**Entra**

- Veio principal em um editor de texto contínuo, com cards à esquerda e à direita
- Divisórias espelhadas: ao arrastar uma, a outra acompanha; duplo clique volta ao padrão. A proporção se mantém
  quando a janela muda de tamanho
- Mover ou copiar trechos entre o texto e os cards, com o mouse e pelo teclado. Durante o arraste, as colunas
  aparecem, e uma lupa e marcas mostram o destino
- Editar, reordenar e apagar cards, com recuperação
- Etiquetas no texto e nos cards
- Busca no texto e nos cards, com filtro por etiqueta
- Contagem de palavras do veio principal
- Rolagem dentro dos cards longos e opção de ampliá-los
- Abertura sempre em tela cheia
- Um único histórico de desfazer para texto, cards e etiquetas
- Salvamento automático, recuperação após queda e detecção de mudanças feitas fora do app
- Um arquivo por projeto (`.evr`), com o roteiro e os arquivos de apoio dentro
- Importação de `pmt-roteiro-longo/1`
- Exportação em Markdown só do veio principal; incluir os cards é uma opção
- Modelo simples para roteiro falado

**Fica fora**

- Quadro em que os cards formam a sequência do roteiro
- Roteiro de TV, de cinema ou de série, com elementos, formatação e paginação próprios (extensões)
- Roteiro em duas colunas (vídeo e áudio)
- Colaboração em tempo real, comentários e aprovação
- Controle do programa ao vivo e integração com sistemas de redação ou de exibição
- Teleprompter, gravação e edição de vídeo
- IA e ditado no núcleo (podem virar extensões)
- Instalação de extensões e catálogo: entram depois que o editor for útil sozinho

## Como saber se a primeira versão funciona

Alguém do público consegue, sem ajuda:

1. Tirar 30 trechos de um roteiro longo e guardá-los em cards, sem copiar e colar.
2. Encontrar um desses trechos e levá-lo a outro ponto do texto.
3. Desfazer e refazer essas mudanças sem perder nem duplicar conteúdo.
4. Recuperar um card apagado, mesmo depois de fechar e reabrir o roteiro.
5. Exportar o roteiro sem incluir cards por engano.
6. Recuperar o trabalho depois de um encerramento inesperado.

O fluxo precisa ser testado com um roteiro falado longo. Os gêneros das extensões são testados com elas.

## Princípios

1. **Nada importante se perde.** Nenhuma falha do app ou de uma extensão pode causar perda de texto ou de cards.
2. **O veio principal vem primeiro.** Os cards ficam por perto sem atrapalhar a escrita.
3. **Arquivos abertos.** O projeto é um SQLite com os arquivos dentro, no formato `sqlar`, que se extrai sem o EVR;
   o roteiro, lá dentro, é um Markdown legível. Exportar como pasta devolve tudo como arquivos comuns.
4. **Núcleo pequeno.** O que puder ser extensão, com uma API estável, não entra no núcleo.
5. **Completo sem extensões.** O fluxo principal não depende de nenhum pacote.
6. **Útil sem programar.** Modelos, etiquetas, temas e atalhos podem ser extensões sem código.
7. **Independente do PMT.** O EVR nunca importa o PMT; a integração, se houver, fica do lado do PMT.

## Direção técnica (proposta)

| Tema | Proposta |
|---|---|
| Linguagem e interface | Python 3.12+, e PySide6 (só `PySide6-Essentials`), com um único editor para o veio principal |
| Aparência | Temas próprios, claro e escuro, com as cores em um só lugar. A escolha deve ser lembrada ao reabrir; no protótipo, ele sempre abre no escuro |
| Formato | Partir de `pmt-roteiro-longo/1`; dados novos, como cards apagados, exigem nova versão e migração |
| Lados | Identificadores fixos (`esquerda` e `direita`) no arquivo, sem nomes |
| Largura do veio | Guardada no arquivo como proporção, como no PMT; no protótipo, vale só até fechar |
| Histórico | Mover entre texto e card é uma única operação do documento, e não duas mudanças na interface |
| API de extensões | Extensões recebem uma cópia do estado e devolvem operações; nunca acessam objetos da interface |
| Elementos de extensões | Um gênero acrescenta elementos ao roteiro (apresentadores e falas, personas). O núcleo e o formato precisam reservar espaço para eles **antes** de o formato ser fechado, para não exigir migração a cada extensão |
| Extensões | Sem código (TOML) e em Python |
| Isolamento | Processo separado antes de abrir um catálogo público. Protege de travamentos; **não é uma sandbox** |

## Fases

| Fase | Entrega |
|---|---|
| 0. Definição | Escopo validado com roteiros reais e [protótipo de mover, desfazer e reabrir](docs/HISTORICO.md) |
| 1. Núcleo | Documento, formato, operações e histórico, sem interface e com testes |
| 2. Editor | Primeira versão descrita acima |
| 3. Extensões | API, paleta de comandos e pacotes instalados de um arquivo |
| 4. Catálogo | Processo separado, busca, instalação e atualização |

## Decisões em aberto

- [ ] Significado do nome EVR
- [ ] Como organizar muitos cards no mesmo lado: só ordem e etiquetas ou também grupos
- [ ] Se o card guarda o lugar de onde saiu
- [ ] Se os cards pertencem a um roteiro ou podem ser usados em vários
- [ ] Como guardar cards apagados e quando excluí-los definitivamente
- [ ] Qual extensão de gênero vem primeiro (TV, séries ou cinema) e que tipo de programa de TV
- [ ] Marcações: por blocos de linhas, como no PMT, ou em qualquer trecho, até no meio de uma linha
- [ ] Como os elementos de uma extensão ficam no arquivo (por exemplo, falas ligadas a um apresentador)
- [ ] Trabalho individual ou em equipe na primeira versão
- [ ] Formatos de entrega além de Markdown (por exemplo, PDF ou DOCX)
- [ ] Referências: o que aproveitar de cada uma e o que evitar
- [ ] Como o PMT usará o EVR: dependência com versão fixa ou só troca de arquivos
- [ ] Aprovar ou ajustar o visual da tela de estudo
- [ ] Licença do EVR e forma de distribuição (código aberto ou fechado, instalador, lojas)
