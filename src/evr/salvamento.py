"""Salvamento automático: grava o projeto em segundo plano, sem atrasar a digitação.

Grava depois de uma pausa (`PAUSA_MS`) ou, se a pessoa não parar de escrever, a cada `MAXIMO_MS`. Uma gravação por
vez: o que mudar durante uma gravação entra na seguinte, sempre com o estado mais recente. O estado do documento é
imutável, por isso pode ser lido pela outra thread sem cópia.

Depois de uma mudança externa, o salvamento automático para: gravar por cima perderia a mudança. Quem decide o que
fazer é a pessoa, pelo controle de projetos.
"""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QObject, QTimer, Signal

from evr.documento import Estado
from evr.projetos import MudancaExterna, Projeto

PAUSA_MS = 2000
MAXIMO_MS = 30_000


class SalvamentoAutomatico(QObject):
    situacao_mudou = Signal()                            # salvando, salvo, erro
    _terminou = Signal(int, object, object)              # (geração, estado, erro); vem da outra thread

    def __init__(self, projeto: Projeto, estado_atual: Callable[[], Estado], *,
                 pausa_ms: int = PAUSA_MS, maximo_ms: int = MAXIMO_MS):
        super().__init__()
        self.projeto = projeto
        self._estado_atual = estado_atual
        self.salvo: Estado = estado_atual()              # o que está no disco
        self.erro: Exception | None = None
        self.parado = False                              # depois de uma mudança externa
        self._gravando = False
        self._de_novo = False
        self._geracao = 0                                # resultados de antes de `finalizar` são ignorados
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="salvamento")
        self._pausa = QTimer(self, singleShot=True, interval=pausa_ms)
        self._maximo = QTimer(self, singleShot=True, interval=maximo_ms)
        self._pausa.timeout.connect(self.salvar)
        self._maximo.timeout.connect(self.salvar)
        self._terminou.connect(self._concluir)

    @property
    def pendente(self) -> bool:
        """Há mudanças que ainda não estão no disco."""
        atual = self._estado_atual()
        return atual is not self.salvo and atual != self.salvo

    @property
    def gravando(self) -> bool:
        return self._gravando

    def mudou(self) -> None:
        if self.parado:
            self.situacao_mudou.emit()
            return
        self._pausa.start()
        if not self._maximo.isActive():
            self._maximo.start()

    def salvar(self) -> None:
        """Começa uma gravação em segundo plano, se houver o que gravar."""
        self._pausa.stop()
        self._maximo.stop()
        if self.parado:
            return
        if self._gravando:
            self._de_novo = True
            return
        if not self.pendente:
            return
        estado = self._estado_atual()
        self._gravando = True
        self.situacao_mudou.emit()
        futuro = self._executor.submit(self.projeto.gravar, estado)
        geracao = self._geracao
        futuro.add_done_callback(lambda f: self._terminou.emit(geracao, estado, f.exception()))

    def _concluir(self, geracao: int, estado: Estado, erro: Exception | None) -> None:
        if geracao != self._geracao:
            return                                       # `finalizar` já gravou um estado mais novo
        self._gravando = False
        if erro is None:
            self.salvo, self.erro = estado, None
        else:
            self.erro = erro
            self.parado = isinstance(erro, MudancaExterna)
        self.situacao_mudou.emit()
        if self._de_novo:
            self._de_novo = False
            self.salvar()
        elif erro is None and self.pendente:
            self.mudou()                                 # mudou durante a gravação

    def finalizar(self, *, ignorar_mudanca_externa: bool = False) -> Exception | None:
        """Grava agora, esperando a thread. Usado ao fechar, ao trocar de projeto e em "Salvar agora".
        Devolve o erro, se houver; o projeto continua aberto."""
        self._pausa.stop()
        self._maximo.stop()
        self._executor.submit(lambda: None).result()     # espera a gravação em andamento
        self._geracao += 1
        self._gravando = self._de_novo = False
        if not self.pendente and not (self.parado and ignorar_mudanca_externa):
            return self.erro if self.parado else None
        estado = self._estado_atual()
        try:
            self.projeto.gravar(estado, ignorar_mudanca_externa=ignorar_mudanca_externa)
        except Exception as exc:                          # noqa: BLE001 - qualquer falha precisa chegar à pessoa
            self.erro, self.parado = exc, isinstance(exc, MudancaExterna)
            self.situacao_mudou.emit()
            return exc
        self.salvo, self.erro, self.parado = estado, None, False
        self.situacao_mudou.emit()
        return None

    def esperar(self) -> None:
        """Espera a gravação em andamento, sem começar outra. Antes de trocar o arquivo do projeto."""
        self._pausa.stop()
        self._maximo.stop()
        self._executor.submit(lambda: None).result()
        self._geracao += 1
        self._gravando = self._de_novo = False

    def recomecar(self) -> None:
        """Depois de "Salvar como": o arquivo novo já tem o estado atual."""
        self._geracao += 1
        self.salvo, self.erro, self.parado = self._estado_atual(), None, False
        self.situacao_mudou.emit()

    def encerrar(self) -> None:
        self._pausa.stop()
        self._maximo.stop()
        self._executor.shutdown(wait=True)
