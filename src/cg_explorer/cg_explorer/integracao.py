"""Regras de sincronização e conferência de posição, sem dependência de ROS."""

from .mapa import Posicao, somar


class FiltroLeituras:
    """Aceita somente publicações posteriores à confirmação do movimento."""

    def __init__(self, corte_ns: int):
        self.corte_ns = corte_ns

    def aceitar(self, publicacao_ns: int) -> bool:
        if publicacao_ns <= 0:
            raise ValueError("O middleware não informou a marca de tempo da publicação.")
        return publicacao_ns > self.corte_ns


class Referencial:
    """Relaciona a origem relativa da DFS à grade absoluta do simulador.

    A primeira resposta calibra a origem; as seguintes conferem a odometria.
    Não usa a posição do alvo retornada pelo serviço para decidir movimentos.
    """

    def __init__(self):
        self.origem: Posicao | None = None

    def conferir(self, relativa: Posicao, absoluta: Posicao) -> None:
        if self.origem is None:
            self.origem = (absoluta[0] - relativa[0], absoluta[1] - relativa[1])
        esperada = somar(self.origem, relativa)
        if absoluta != esperada:
            raise ValueError(f"Posição divergente: esperada {esperada}, recebida {absoluta}.")
