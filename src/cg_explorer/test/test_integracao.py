"""Regras usadas pelo nó ROS, testadas sem abrir conexões ROS."""

import json

import pytest

from cg_explorer.dfs import NavegadorDFS
from cg_explorer.integracao import FiltroLeituras, Referencial
from cg_explorer.relatorio import salvar


def test_leitura_atrasada_e_descartada_mesmo_chegando_apos_resposta():
    filtro = FiltroLeituras(100)
    assert not filtro.aceitar(99)
    assert not filtro.aceitar(100)
    assert filtro.aceitar(101)
    filtro.corte_ns = 200  # Um novo movimento foi confirmado.
    assert not filtro.aceitar(150)
    assert filtro.aceitar(201)


@pytest.mark.parametrize("timestamp", [0, -1])
def test_middleware_sem_timestamp_gera_erro(timestamp):
    with pytest.raises(ValueError, match="marca de tempo"):
        FiltroLeituras(100).aceitar(timestamp)


def test_origem_e_calibrada_uma_vez_e_deslocamentos_sao_conferidos():
    referencial = Referencial()
    referencial.conferir((0, 1), (10, 21))
    assert referencial.origem == (10, 20)
    referencial.conferir((-1, 1), (9, 21))
    with pytest.raises(ValueError, match="divergente"):
        referencial.conferir((-1, 1), (9, 22))
    assert referencial.origem == (10, 20)


def test_relatorio_preserva_alvo_visitados_e_posicao_final(tmp_path):
    navegador = NavegadorDFS()
    navegador.observar({
        "up": "b", "right": "t", "down": "b", "left": "b",
        "up_left": "b", "up_right": "b", "down_left": "b", "down_right": "b",
    })
    navegador.proximo_movimento()
    navegador.confirmar_movimento(True)
    arquivo = salvar(tmp_path / "execucao", navegador, {"resultado": "alvo_alcancado"})
    dados = json.loads(arquivo.read_text(encoding="utf-8"))
    assert dados["posicao_relativa"] == [0, 1]
    assert dados["quantidade_visitadas"] == 2
    assert {"linha": 0, "coluna": 1, "tipo": "t"} in dados["celulas"]
    assert dados["movimento_pendente"] is None
    assert "*" in (arquivo.parent / "mapa.txt").read_text(encoding="utf-8")


def test_relatorio_registra_movimento_sem_confirmacao(tmp_path):
    navegador = NavegadorDFS()
    navegador.observar({
        "up": "b", "right": "f", "down": "b", "left": "b",
        "up_left": "b", "up_right": "b", "down_left": "b", "down_right": "b",
    })
    navegador.proximo_movimento()
    arquivo = salvar(tmp_path, navegador, {"resultado": "timeout"})
    dados = json.loads(arquivo.read_text(encoding="utf-8"))
    assert dados["posicao_relativa"] == [0, 0]
    assert dados["movimento_pendente"]["destino"] == [0, 1]
    assert dados["quantidade_visitadas"] == 1
