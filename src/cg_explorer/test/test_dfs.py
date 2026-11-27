"""Confere a DFS com sensores e movimentos do Robot original, sem ROS/Pygame."""

import csv
from pathlib import Path

import pytest

from cg.Robot import Robot
from cg_explorer.dfs import Estado, NavegadorDFS
from cg_explorer.mapa import MapaDescoberto


MAPAS = Path(__file__).resolve().parents[2] / "cg" / "maps"


class GradeLocal:
    """Fornece ao Robot a mesma interface de grade usada por Maze.

    Apenas o ambiente de teste conhece a grade completa. O navegador recebe
    exclusivamente check_surroundings() e o resultado booleano de move().
    """

    def __init__(self, linhas):
        self.grade = [list(linha) for linha in linhas]

    def get_occupancy_grid(self):
        return self.grade.copy()

    def get_cell(self, posicao):
        return self.grade[posicao[0]][posicao[1]]

    def set_cell(self, posicao, valor):
        self.grade[posicao[0]][posicao[1]] = valor


def executar(linhas):
    """Executa até o alvo ou esgotamento, limitando passos para detectar loops."""
    grade = GradeLocal(linhas)
    robot = Robot(grade)
    origem = robot.pos
    navegador = NavegadorDFS()  # Não recebe origem absoluta nem posição do alvo.
    historico = []
    livres = sum(celula != "b" for linha in linhas for celula in linha)

    for _ in range(2 * livres + 1):
        navegador.observar(robot.check_surroundings())
        movimento = navegador.proximo_movimento()
        if movimento is None:
            break
        sucesso = robot.move(movimento.direcao)
        navegador.confirmar_movimento(sucesso)
        historico.append(movimento)
        assert sucesso, "A DFS tentou uma célula bloqueada no mapa estático."
        assert navegador.posicao == (robot.pos[0] - origem[0], robot.pos[1] - origem[1])
        assert navegador.pilha[-1] == navegador.posicao
        assert len(navegador.pilha) == len(set(navegador.pilha))
        if navegador.estado != Estado.EXPLORANDO:
            break
    else:
        pytest.fail("A DFS ultrapassou o limite de passos; pode existir um loop.")

    # Cada aresta da árvore DFS é percorrida no máximo na ida e na volta.
    assert len(historico) <= 2 * (livres - 1)

    # Compara o resultado com a verdade do ambiente, nunca fornecida à DFS.
    for (linha, coluna), valor in navegador.mapa.celulas.items():
        esperado = linhas[linha + origem[0]][coluna + origem[1]]
        assert valor == ("f" if esperado == "r" else esperado)
    return navegador, historico, robot


def leituras_fechadas():
    return {
        "up": "b", "right": "b", "down": "b", "left": "b",
        "up_left": "b", "up_right": "b", "down_left": "b", "down_right": "b",
    }


def test_mapa_converte_sensores_e_distingue_desconhecido():
    mapa = MapaDescoberto()
    leituras = leituras_fechadas()
    leituras.update(up="f", right="t", down_left="r")
    mapa.observar((0, 0), leituras)
    assert mapa.celulas[(-1, 0)] == "f"
    assert mapa.celulas[(0, 1)] == "t"
    assert mapa.celulas[(1, -1)] == "f"
    assert (3, 4) not in mapa.celulas
    assert not mapa.transitavel((3, 4))
    assert not mapa.transitavel((1, 0))


@pytest.mark.parametrize("alteracao", [{"up": "?"}, {"extra": "f"}])
def test_leitura_invalida_nao_altera_mapa(alteracao):
    mapa = MapaDescoberto()
    leituras = leituras_fechadas()
    leituras.update(alteracao)
    with pytest.raises(ValueError):
        mapa.observar((0, 0), leituras)
    assert mapa.celulas == {(0, 0): "f"}


def test_observacao_contraditoria_nao_altera_mapa_parcialmente():
    mapa = MapaDescoberto()
    leituras = {sensor: "f" for sensor in leituras_fechadas()}
    mapa.observar((0, 0), leituras)
    antes = mapa.celulas.copy()
    leituras["left"] = "b"  # Na nova posição, isso diria que o início é parede.
    with pytest.raises(ValueError, match="contraditória"):
        mapa.observar((0, 1), leituras)
    assert mapa.celulas == antes


def test_diagonais_livres_nao_sao_movimentos():
    navegador = NavegadorDFS()
    leituras = leituras_fechadas()
    for diagonal in ("up_left", "up_right", "down_left", "down_right"):
        leituras[diagonal] = "f"
    navegador.observar(leituras)
    assert len(navegador.mapa.celulas) == 9
    assert navegador.proximo_movimento() is None
    assert navegador.estado == Estado.ESGOTADO
    assert navegador.visitados == {(0, 0)}


def test_observar_nao_visita_e_planejar_nao_movimenta():
    navegador = NavegadorDFS()
    navegador.observar({sensor: "f" for sensor in leituras_fechadas()})
    assert len(navegador.mapa.celulas) == 9
    assert navegador.visitados == {(0, 0)}
    movimento = navegador.proximo_movimento()
    assert movimento.direcao == "up"  # Primeira alternativa da ordem definida.
    assert navegador.posicao == (0, 0)
    assert navegador.pilha == [(0, 0)]
    navegador.confirmar_movimento(True)
    assert navegador.posicao == (-1, 0)
    assert navegador.visitados == {(0, 0), (-1, 0)}
    assert navegador.pilha == [(0, 0), (-1, 0)]


def test_exige_observacao_e_confirmacao_na_ordem_correta():
    navegador = NavegadorDFS()
    with pytest.raises(RuntimeError, match="Observe"):
        navegador.proximo_movimento()
    leituras = leituras_fechadas()
    leituras["right"] = "f"
    navegador.observar(leituras)
    navegador.proximo_movimento()
    with pytest.raises(RuntimeError, match="pendente"):
        navegador.proximo_movimento()
    with pytest.raises(RuntimeError, match="pendente"):
        navegador.observar(leituras)
    navegador.confirmar_movimento(True)
    with pytest.raises(RuntimeError, match="Observe"):
        navegador.proximo_movimento()
    with pytest.raises(RuntimeError, match="pendente"):
        navegador.confirmar_movimento(True)


def test_falha_de_avanco_preserva_posicao_pilha_visitados_e_mapa():
    navegador = NavegadorDFS()
    leituras = leituras_fechadas()
    leituras["right"] = "f"
    navegador.observar(leituras)
    mapa_antes = navegador.mapa.celulas.copy()
    navegador.proximo_movimento()
    navegador.confirmar_movimento(False)
    assert navegador.posicao == (0, 0)
    assert navegador.pilha == [(0, 0)]
    assert navegador.visitados == {(0, 0)}
    assert navegador.mapa.celulas == mapa_antes
    assert navegador.estado == Estado.MOVIMENTO_FALHOU
    assert navegador.proximo_movimento() is None


def test_falha_de_retorno_nao_remove_posicao_da_pilha():
    robot = Robot(GradeLocal(["bbbbb", "brfbb", "bbbbb"]))
    navegador = NavegadorDFS()
    navegador.observar(robot.check_surroundings())
    movimento = navegador.proximo_movimento()
    navegador.confirmar_movimento(robot.move(movimento.direcao))
    navegador.observar(robot.check_surroundings())
    retorno = navegador.proximo_movimento()
    assert retorno.retorno
    assert retorno.direcao == "left"
    navegador.confirmar_movimento(False)
    assert navegador.posicao == (0, 1)
    assert navegador.pilha == [(0, 0), (0, 1)]
    assert navegador.estado == Estado.MOVIMENTO_FALHOU


def test_retorna_de_beco_e_explora_outro_ramo_ate_o_alvo():
    navegador, historico, robot = executar([
        "bbbbbbb",
        "bbbfbbb",
        "bbbfbbb",
        "bbbrftb",
        "bbbbbbb",
    ])
    assert [mov.direcao for mov in historico] == [
        "up", "up", "down", "down", "right", "right",
    ]
    assert [mov.retorno for mov in historico] == [False, False, True, True, False, False]
    assert navegador.estado == Estado.ALVO_ALCANCADO
    assert navegador.pilha == [(0, 0), (0, 1), (0, 2)]
    assert len(navegador.visitados) == 5
    assert robot.pos == (3, 5)
    assert navegador.mapa.celulas[(0, 2)] == "t"
    assert navegador.proximo_movimento() is None


def test_ciclo_e_explorado_sem_repeticao_infinita():
    navegador, historico, _ = executar([
        "bbbbb", "brffb", "bfbfb", "bfffb", "bbbbb",
    ])
    assert navegador.estado == Estado.ESGOTADO
    assert len(navegador.visitados) == 8
    assert len(historico) == 14
    assert navegador.posicao == (0, 0)
    assert navegador.pilha == [(0, 0)]


def test_alvo_inacessivel_termina_com_regiao_esgotada():
    navegador, historico, _ = executar(["bbbbbbb", "brfbtbb", "bbbbbbb"])
    assert navegador.estado == Estado.ESGOTADO
    assert len(navegador.visitados) == 2
    assert len(historico) == 2


def test_robo_isolado_encerra_sem_movimentos():
    navegador, historico, _ = executar(["bbb", "brb", "bbb"])
    assert navegador.estado == Estado.ESGOTADO
    assert historico == []


def test_corredor_longo_nao_depende_de_recursao():
    corredor = "br" + "f" * 1100 + "tb"
    navegador, historico, _ = executar(["b" * len(corredor), corredor, "b" * len(corredor)])
    assert navegador.estado == Estado.ALVO_ALCANCADO
    assert len(historico) == 1101


@pytest.mark.parametrize("caminho", sorted(MAPAS.glob("*.csv")), ids=lambda p: p.name)
def test_dfs_chega_ao_alvo_nos_mapas_fornecidos(caminho):
    with caminho.open(encoding="utf-8", newline="") as arquivo:
        linhas = list(csv.reader(arquivo))
    alvo = next(
        (linha, coluna)
        for linha, celulas in enumerate(linhas)
        for coluna, valor in enumerate(celulas)
        if valor == "t"
    )
    navegador, historico, robot = executar(linhas)
    assert navegador.estado == Estado.ALVO_ALCANCADO
    assert robot.pos == alvo
    print(
        f"{caminho.name}: {len(historico)} movimentos, "
        f"{sum(mov.retorno for mov in historico)} retornos, "
        f"{len(navegador.visitados)} células visitadas, "
        f"{len(navegador.mapa.celulas)} células conhecidas."
    )
