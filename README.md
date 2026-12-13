# EVR

Editor de roteiros para quem escreve texto para ser falado, como vídeos e lives.

O roteiro fica no centro da tela. O que sai dele, mas é bom demais para apagar, vai para **cards** nas laterais.
Texto vai e volta entre o roteiro e os cards, arrastando ou pelo teclado, e tudo se desfaz num único histórico.

> **Versão 0.1, inicial.** Funciona e salva sozinho, mas ainda está em teste. Guarde cópias dos roteiros
> importantes. Com roteiros muito longos, o desempenho ainda não é o desejado.

## O que faz

- **Roteiro e cards:** mover ou copiar trechos entre o texto e os cards dos dois lados, com desfazer e refazer.
- **Projeto em um arquivo só (`.evr`):** o roteiro e os arquivos de apoio juntos, com salvamento automático.
- **Arquivos de apoio:** em abas, numa árvore de pastas, com a tela dividida para ler dois ao mesmo tempo.
- **Tempo de fala:** a duração estimada do roteiro e de cada trecho, na velocidade de leitura escolhida.
- **Também:** formatação básica, localizar, escaleta, metadados do projeto e temas claro e escuro.

## Baixar

Os executáveis ficam em [Releases](https://github.com/aatomo8/evr/releases):

| Sistema | Arquivo | Como abrir |
|---|---|---|
| Linux (x86_64) | `EVR-linux-x86_64.tar.gz` | Descompacte e rode `EVR/EVR` |
| Windows 10 ou 11 (64 bits) | `EVR-windows-x86_64.zip` | Descompacte e abra `EVR\EVR.exe` |

No Windows, o programa ainda não tem assinatura digital: na primeira vez, o sistema pode avisar que protegeu o
computador. Use "Mais informações" → "Executar assim mesmo".

Os projetos novos ficam em `~/.local/share/EVR` (Linux) ou `%APPDATA%\EVR` (Windows). Arquivo → Salvar como leva um
projeto para qualquer pasta.

## Rodar a partir do código

Exige [uv](https://docs.astral.sh/uv/):

```bash
git clone https://github.com/aatomo8/evr.git
cd evr
uv run evr                                             # abre o EVR
QT_QPA_PLATFORM=offscreen uv run pytest -q             # testes, sem abrir janelas
uv run --group build pyinstaller evr.spec --noconfirm  # gera o executável em dist/EVR/
```

```
src/evr/       o programa
testes/        testes automáticos
ferramentas/   testes com mouse e teclado reais (X11 com Xephyr)
docs/          planejamento, histórico e decisões técnicas
```

## Documentação

- [Planejamento](docs/PLANEJAMENTO.md): decisões de produto, propostas e fases.
- [Interface e licenças](docs/INTERFACE.md): por que PySide6 e como a LGPLv3 é cumprida.
- [Histórico](docs/HISTORICO.md): o protótipo e cada decisão até a versão 0.1.

## Licenças

Usa Qt e PySide6 (LGPLv3) e as fontes Literata e Atkinson Hyperlegible Next (SIL OFL 1.1). Avisos e textos completos
em [licencas/](licencas/TERCEIROS.md), que acompanham cada executável.
