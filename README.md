# EVR

Editor de texto para roteiristas. O núcleo atende o roteiro falado: uma pessoa falando, com marcações no texto. Os
outros gêneros (TV, séries, cinema) vêm como extensões. O roteiro fica no **veio principal**; o que está fora
dele, mas é importante demais para apagar, fica guardado em **cards**.
Extensível por pacotes (Windows · Linux · macOS).

> **Para retomar o trabalho:** [docs/CONTINUAR.md](docs/CONTINUAR.md).
>
> **Estado: planejamento.** Só há um [protótipo descartável](docs/PROTOTIPO.md) e uma [tela de estudo](prototipos/tela_estudo/estudo.py). O que está em **Decidido** foi definido;
> o restante é proposta e pode mudar.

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
- **Sem Markdown no editor por enquanto:** a exportação usa Markdown, e misturar os dois pode causar conflitos. No
  roteiro e nos cards, marcas como `#`, `**` e `:::` são texto comum: não formatam nada e não são apagadas.
- **Cards longos:** um card pode ter um texto enorme e, nesse caso, tem rolagem própria.
- **Sem tempo de fala:** ele varia de pessoa para pessoa, então o EVR não calcula nem mostra estimativas.
- **Layout do PMT:** o veio principal fica no centro, com divisórias que redimensionam as áreas. Cada coluna sem
  cards desaparece; sem nenhum card, o veio ocupa a largura toda. Com as duas, o padrão são três partes iguais.
- **Cor do tema:** o padrão é o escuro. Em Exibir → Cor do tema, há Claro, Sistema, Escuro e os perfis criados.
  Sistema acompanha o computador; se ele não informar a cor, vale o escuro.
- **Perfis de cor:** cada perfil tem cor de fundo, cor do texto e negrito. Claro e Escuro podem ser ajustados e
  restaurados, mas não excluídos; os outros são criados por quem escreve. As demais cores da tela são calculadas a
  partir do fundo e do texto. Um atalho alterna entre os perfis. Os perfis ficam nas preferências do computador.
- **Negrito:** é de exibição e vale para todo o texto. Não acrescenta marcas ao texto nem à exportação.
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
- **Projeto:** um projeto é uma **pasta com o roteiro (`roteiro.md`) dentro**; o nome do projeto é o da pasta. Um
  projeto novo nasce na pasta oculta do app (AppData no Windows, Application Support no macOS, `~/.local/share` no
  Linux) e é salvo sozinho. Arquivo → Salvar como cria a pasta do projeto onde a pessoa escolher, e o salvamento
  automático passa a gravar lá. Ao abrir, o EVR reabre o último projeto. Arquivo → Projetos lista as pastas da pasta
  oculta e os recentes de outros lugares.
- **Números das linhas:** cada linha escrita do roteiro (cada parágrafo, terminado com Enter) tem um número na margem
  esquerda; as linhas vazias não recebem número nem contam. Não depende da largura da coluna. É só de exibição: não
  entra no texto nem na exportação. Exibir → Números das linhas esconde.
- **Área útil:** o máximo de espaço para o texto, sem título nem rodapé na tela. O nome do roteiro fica na barra de
  título da janela e, em tela cheia (quando ela some), no canto da barra de menu. A situação (salvo, avisos) fica no
  mesmo canto; um problema ao salvar aparece em destaque. O menu superior continua sempre visível.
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
- Um arquivo por roteiro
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
3. **Arquivos abertos.** O roteiro é um Markdown legível em qualquer editor.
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
| 0. Definição | Escopo validado com roteiros reais e [protótipo de mover, desfazer e reabrir](docs/PROTOTIPO.md) |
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
