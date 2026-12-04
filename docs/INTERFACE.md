# Interface: PySide6 ou Tk com ttkbootstrap

> **Decisão: PySide6.** A forma de distribuição ainda precisa ser definida. Consulta feita em 30/11/2026. Este resumo **não é orientação jurídica**: antes de vender ou
> distribuir o EVR, confirme a forma de distribuição com um especialista.

## Comparação

| | PySide6 | Tk 9 + ttkbootstrap |
|---|---|---|
| Licença | LGPLv3, GPL ou comercial | ttkbootstrap: MIT e outras (Apache-2.0 ou BSD-2-Clause), segundo o PyPI; conferir também Tcl/Tk e Pillow |
| Código fechado | Possível com a LGPLv3, se **todas** as exigências forem cumpridas | Em geral mais simples; manter os avisos das licenças |
| Visual | Mais recursos para desenho, sombras e animações | Temas prontos; o editor e os desenhos próprios dão mais trabalho |
| Arrastar e soltar | Incluído | Precisa ser criado; com outros programas, normalmente exige outra biblioteca |
| Código do PMT | Parte da interface pode ser adaptada | Precisa ser refeita |
| Tamanho | Maior; medir o pacote final | Menor; medir o pacote final |
| Testado para o EVR | Ainda não | Só a abertura, dois temas e alguns widgets (ttkbootstrap 2.2.7, Tk 9.0.4) |

**Recomendação:** PySide6, se a forma de distribuição for compatível com a LGPLv3. Ele combina melhor com o visual
desejado e permite adaptar partes do PMT. Se a prioridade for ter menos obrigações de licença, Tk com ttkbootstrap.

## PySide6 com a LGPLv3

A LGPLv3 **não exige abrir o código do EVR** se ele usar a biblioteca como uma parte separada e cumprir as condições.
Também permite vender o programa. Na prática:

1. Instalar `PySide6-Essentials`, e não `PySide6`, que traz também os módulos adicionais. Usar só `QtCore`, `QtGui` e
   `QtWidgets`, que não estão na lista de módulos disponíveis apenas com a GPL.
2. Conferir **os arquivos do pacote final**, inclusive plugins, e as licenças de terceiros. Excluir um módulo Python
   não garante que a biblioteca correspondente ficou fora. **Exemplo encontrado:** `PySide6-Essentials` 6.12.0 para
   Linux traz `platforminputcontexts/libqtvirtualkeyboardplugin.so`. O Qt Virtual Keyboard está na lista de módulos
   só com GPL, e o EVR não o usa. Excluir esse plugin e as bibliotecas dele, e confirmar isso em cada versão.
3. Distribuir em pasta, com as bibliotecas do Qt, do PySide6 e do Shiboken em arquivos separados e substituíveis.
   Evitar ligação estática. Não usar arquivo único sem avaliação específica.
4. Informar com destaque o uso dessas bibliotecas e incluir os textos da LGPLv3 e da GPLv3. Se o programa mostrar
   avisos de direitos autorais, incluir também os delas e indicar onde estão as licenças.
5. Fornecer o código-fonte correspondente às versões distribuídas dessas bibliotecas, ou uma oferta escrita válida
   para obtê-lo, **mesmo sem modificá-las**.
6. Permitir a troca dessas bibliotecas por versões modificadas compatíveis e a engenharia reversa para depurar essas
   mudanças. Os termos do EVR não podem proibir isso. Quando exigido, fornecer as informações de instalação.
7. Avaliar antes lojas de aplicativos e aparelhos bloqueados: as regras deles podem entrar em conflito com a LGPLv3.

Fazer essa verificação a cada versão publicada. A licença comercial do Qt é uma alternativa paga.

## Fontes

- [Licenças do Qt e módulos só com GPL](https://doc.qt.io/qt-6/licensing.html)
- [Obrigações da LGPL, segundo o Qt](https://www.qt.io/licensing/open-source-lgpl-obligations)
- [Texto da LGPLv3](https://www.gnu.org/licenses/lgpl-3.0.html)
- [PySide6](https://pypi.org/project/PySide6/) e [PySide6-Essentials](https://pypi.org/project/PySide6-Essentials/)
- [ttkbootstrap](https://pypi.org/project/ttkbootstrap/)

A página do Qt lista os módulos disponíveis só com a GPL. A conclusão sobre `QtCore`, `QtGui` e `QtWidgets` vem de
eles **não estarem nessa lista**; não foi encontrada uma declaração separada para cada um. A definição de
"informações de instalação" na GPLv3 não foi consultada.
