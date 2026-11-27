"""DFS iterativa com retorno físico e confirmação de cada movimento."""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum

from .mapa import DIRECOES, MapaDescoberto, Posicao, somar


class Estado(str, Enum):
    EXPLORANDO = "explorando"
    ALVO_ALCANCADO = "alvo_alcancado"
    ESGOTADO = "esgotado"
    MOVIMENTO_FALHOU = "movimento_falhou"


@dataclass(frozen=True)
class Movimento:
    direcao: str
    destino: Posicao
    retorno: bool = False


class NavegadorDFS:
    """Decide movimentos sem acessar mapa completo, posição absoluta ou ROS.

    Protocolo: observar -> proximo_movimento -> confirmar_movimento.
    Após um avanço, o chamador deve fornecer sensores da nova posição.
    """

    def __init__(self, inicio: Posicao = (0, 0)):
        self.posicao = inicio
        self.mapa = MapaDescoberto(inicio)
        self.visitados = {inicio}
        self.pilha = [inicio]
        self.estado = Estado.EXPLORANDO
        self.pendente: Movimento | None = None
        self._precisa_observar = True

    def observar(self, leituras: Mapping[str, str]) -> None:
        """Atualiza o mapa, sem confundir células observadas com visitadas."""
        if self.estado != Estado.EXPLORANDO or self.pendente is not None:
            raise RuntimeError("Só observe durante a exploração, sem movimento pendente.")
        self.mapa.observar(self.posicao, leituras)
        self._precisa_observar = False

    def proximo_movimento(self) -> Movimento | None:
        """Escolhe um vizinho novo; quando não há alternativa, retorna ao pai."""
        if self.estado != Estado.EXPLORANDO:
            return None
        if self.pendente is not None:
            raise RuntimeError("Confirme o movimento pendente antes de pedir outro.")
        if self._precisa_observar:
            raise RuntimeError("Observe os sensores da posição atual antes de decidir.")

        for direcao, deslocamento in DIRECOES.items():
            vizinho = somar(self.posicao, deslocamento)
            if self.mapa.transitavel(vizinho) and vizinho not in self.visitados:
                self.pendente = Movimento(direcao, vizinho)
                return self.pendente

        if len(self.pilha) == 1:
            self.estado = Estado.ESGOTADO
            return None

        pai = self.pilha[-2]
        for direcao, deslocamento in DIRECOES.items():
            if somar(self.posicao, deslocamento) == pai:
                self.pendente = Movimento(direcao, pai, retorno=True)
                return self.pendente
        raise RuntimeError("A pilha contém um retorno que não é um vizinho cardinal.")

    def confirmar_movimento(self, sucesso: bool) -> None:
        """Aplica o deslocamento somente depois da resposta do atuador.

        Uma falha interrompe a busca preservando posição, pilha e mapa.
        Ela não prova que existe uma parede: o serviço também pode rejeitar
        comandos por outros motivos, como o encerramento do jogo.
        """
        if self.pendente is None:
            raise RuntimeError("Não há movimento pendente para confirmar.")
        movimento = self.pendente
        self.pendente = None
        self._precisa_observar = True

        if not sucesso:
            self.estado = Estado.MOVIMENTO_FALHOU
            return

        self.posicao = movimento.destino
        if movimento.retorno:
            self.pilha.pop()
        else:
            self.visitados.add(self.posicao)
            self.pilha.append(self.posicao)

        if self.mapa.celulas[self.posicao] == "t":
            self.estado = Estado.ALVO_ALCANCADO
