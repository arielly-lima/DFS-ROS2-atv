"""Verifica os mapas fornecidos, sem depender de ROS 2 ou Pygame.

Este script usa os CSVs apenas para diagnóstico. O futuro navegador deverá
construir seu próprio mapa com os sensores, sem ler estes arquivos.
"""

import csv
from collections import deque
from pathlib import Path


MAPAS = Path(__file__).resolve().parents[1] / "src" / "cg" / "maps"
# As posições seguem o simulador: (linha, coluna).
DIRECOES = ((-1, 0), (1, 0), (0, -1), (0, 1))


def verificar_mapa(caminho):
    """Valida a estrutura e calcula a distância inicial até o alvo por BFS."""
    with caminho.open(encoding="utf-8", newline="") as arquivo:
        grade = list(csv.reader(arquivo))

    if not grade or not grade[0]:
        raise ValueError("mapa vazio")
    linhas, colunas = len(grade), len(grade[0])
    if any(len(linha) != colunas for linha in grade):
        raise ValueError("linhas com tamanhos diferentes")

    posicoes = {simbolo: [] for simbolo in "bfrt"}
    for linha, celulas in enumerate(grade):
        for coluna, simbolo in enumerate(celulas):
            if simbolo not in posicoes:
                raise ValueError(f"símbolo desconhecido: {simbolo!r}")
            posicoes[simbolo].append((linha, coluna))

    if len(posicoes["r"]) != 1 or len(posicoes["t"]) != 1:
        raise ValueError("o mapa precisa de exatamente um robô e um alvo")

    # O simulador consulta os oito vizinhos sem verificar os limites da grade.
    if any(
        grade[linha][coluna] != "b"
        for linha in range(linhas)
        for coluna in range(colunas)
        if linha in (0, linhas - 1) or coluna in (0, colunas - 1)
    ):
        raise ValueError("borda aberta: pode causar acesso fora da grade no jogo")

    inicio, alvo = posicoes["r"][0], posicoes["t"][0]
    fila = deque([inicio])
    distancias = {inicio: 0}
    while fila:
        linha, coluna = fila.popleft()
        for delta_linha, delta_coluna in DIRECOES:
            vizinho = (linha + delta_linha, coluna + delta_coluna)
            nova_linha, nova_coluna = vizinho
            if not (0 <= nova_linha < linhas and 0 <= nova_coluna < colunas):
                continue
            if grade[nova_linha][nova_coluna] == "b" or vizinho in distancias:
                continue
            distancias[vizinho] = distancias[(linha, coluna)] + 1
            fila.append(vizinho)

    if alvo not in distancias:
        raise ValueError("alvo inacessível a partir da posição inicial")

    livres = len(posicoes["f"]) + 2  # Inclui robô e alvo.
    return (
        f"{linhas}x{colunas}; início={inicio}; alvo={alvo}; "
        f"menor distância={distancias[alvo]} passos; "
        f"células acessíveis={len(distancias)}/{livres}"
    )


def main():
    """Exibe um diagnóstico por mapa e retorna erro se algum for inválido."""
    caminhos = sorted(MAPAS.glob("*.csv"))
    if not caminhos:
        print(f"ERRO: nenhum mapa encontrado em {MAPAS}")
        return 1

    falhas = 0
    for caminho in caminhos:
        try:
            resultado = verificar_mapa(caminho)
        except (OSError, ValueError, csv.Error) as erro:
            falhas += 1
            print(f"ERRO {caminho.name}: {erro}")
        else:
            print(f"OK {caminho.name}: {resultado}")

    print(f"\nResultado: {len(caminhos) - falhas}/{len(caminhos)} mapas válidos.")
    return 1 if falhas else 0


if __name__ == "__main__":
    raise SystemExit(main())
