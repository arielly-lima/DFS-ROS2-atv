"""Exportação do mapa parcial e das evidências da exploração."""

from dataclasses import asdict
import json
from pathlib import Path

from .dfs import NavegadorDFS


def salvar(pasta: Path, navegador: NavegadorDFS, detalhes: dict) -> Path:
    """Salva células conhecidas em JSON e uma visualização em texto."""
    pasta.mkdir(parents=True, exist_ok=True)
    celulas = navegador.mapa.celulas
    dados = {
        **detalhes,
        "algoritmo": "DFS",
        "estado_dfs": navegador.estado.value,
        "posicao_relativa": navegador.posicao,
        "visitados": sorted(navegador.visitados),
        "pilha": navegador.pilha,
        "movimento_pendente": asdict(navegador.pendente) if navegador.pendente else None,
        "quantidade_visitadas": len(navegador.visitados),
        "quantidade_conhecidas": len(celulas),
        "celulas": [
            {"linha": linha, "coluna": coluna, "tipo": tipo}
            for (linha, coluna), tipo in sorted(celulas.items())
        ],
    }
    destino = pasta / "relatorio.json"
    destino.write_text(json.dumps(dados, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    menor_linha = min(pos[0] for pos in celulas)
    maior_linha = max(pos[0] for pos in celulas)
    menor_coluna = min(pos[1] for pos in celulas)
    maior_coluna = max(pos[1] for pos in celulas)
    linhas = [
        "# parede; . livre; T alvo; ? desconhecido; R robô; * robô no alvo",
        f"Canto superior esquerdo no referencial local: ({menor_linha}, {menor_coluna})",
        "",
    ]
    simbolos = {"b": "#", "f": ".", "t": "T"}
    for linha in range(menor_linha, maior_linha + 1):
        texto = []
        for coluna in range(menor_coluna, maior_coluna + 1):
            posicao = (linha, coluna)
            valor = celulas.get(posicao)
            simbolo = simbolos.get(valor, "?")
            if posicao == navegador.posicao:
                simbolo = "*" if valor == "t" else "R"
            texto.append(simbolo)
        linhas.append("".join(texto))
    (pasta / "mapa.txt").write_text("\n".join(linhas) + "\n", encoding="utf-8")
    return destino
