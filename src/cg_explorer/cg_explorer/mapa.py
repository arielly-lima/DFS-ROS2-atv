"""Mapa de ocupação construído somente a partir de observações locais."""

from collections.abc import Mapping


Posicao = tuple[int, int]

# A ordem de inserção define a prioridade da DFS.
DIRECOES = {
    "up": (-1, 0),
    "right": (0, 1),
    "down": (1, 0),
    "left": (0, -1),
}
SENSORES = {
    **DIRECOES,
    "up_left": (-1, -1),
    "up_right": (-1, 1),
    "down_left": (1, -1),
    "down_right": (1, 1),
}


def somar(posicao: Posicao, deslocamento: Posicao) -> Posicao:
    """Aplica um deslocamento em (linha, coluna)."""
    return posicao[0] + deslocamento[0], posicao[1] + deslocamento[1]


class MapaDescoberto:
    """Posições ausentes do dicionário representam células desconhecidas.

    O robô é guardado separadamente, pois sua passagem não altera a natureza
    livre da célula. O símbolo 't' continua registrado quando ele chega ao alvo.
    """

    def __init__(self, inicio: Posicao = (0, 0)):
        self.celulas: dict[Posicao, str] = {inicio: "f"}

    def observar(self, posicao: Posicao, leituras: Mapping[str, str]) -> None:
        """Registra as oito leituras de uma mesma posição no referencial local.

        Observações incompatíveis com o mapa estático geram erro, sem alterar
        parcialmente o mapa. Isso ajuda a detectar leituras fora de posição.
        """
        if set(leituras) != set(SENSORES):
            raise ValueError("Forneça exatamente as oito leituras dos sensores.")
        if any(valor not in ("b", "f", "r", "t") for valor in leituras.values()):
            raise ValueError("Os sensores devem conter apenas b, f, r ou t.")

        atualizacoes = {posicao: self.celulas.get(posicao, "f")}
        if atualizacoes[posicao] == "b":
            raise ValueError("A posição do robô coincide com uma parede conhecida.")

        for sensor, deslocamento in SENSORES.items():
            vizinho = somar(posicao, deslocamento)
            valor = leituras[sensor]
            if valor == "r":
                # 'r' é uma ocupação temporária sobre uma célula transitável.
                valor = "t" if self.celulas.get(vizinho) == "t" else "f"
            atualizacoes[vizinho] = valor

        for celula, valor in atualizacoes.items():
            anterior = self.celulas.get(celula)
            if anterior is not None and anterior != valor:
                raise ValueError(
                    f"Observação contraditória em {celula}: {anterior} -> {valor}."
                )
        self.celulas.update(atualizacoes)

    def transitavel(self, posicao: Posicao) -> bool:
        """Somente células conhecidas como livres ou alvo permitem movimento."""
        return self.celulas.get(posicao) in ("f", "t")
