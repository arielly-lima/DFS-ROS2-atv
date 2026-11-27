"""Valida o jogo e o navegador como processos ROS reais, em domínio isolado.

O avaliador lê CSVs para conferir os resultados. O processo do navegador
recebe somente sensores e respostas do serviço, sem acessar esses arquivos.
"""

import argparse
import csv
from datetime import datetime
import json
import os
from pathlib import Path
import signal
import subprocess
import time
from zoneinfo import ZoneInfo

from ament_index_python.packages import get_package_prefix


RAIZ = Path(__file__).resolve().parents[1]


def exigir(condicao, mensagem):
    if not condicao:
        raise RuntimeError(mensagem)


def encerrar(processo):
    if processo is not None and processo.poll() is None:
        processo.send_signal(signal.SIGINT)
        try:
            processo.wait(timeout=5)
        except subprocess.TimeoutExpired:
            processo.kill()
            processo.wait(timeout=5)


def aguardar(navegador, jogo, timeout):
    limite = time.monotonic() + timeout
    while navegador.poll() is None:
        if jogo is not None and jogo.poll() is not None:
            raise RuntimeError("O simulador encerrou antes do navegador.")
        if time.monotonic() > limite:
            raise RuntimeError("O navegador ultrapassou o tempo total da validação.")
        time.sleep(0.05)


def carregar_relatorio(pasta):
    arquivos = list(pasta.glob("execucao-*/relatorio.json"))
    exigir(len(arquivos) == 1, f"Esperado um relatório em {pasta}; encontrados {len(arquivos)}.")
    return arquivos[0], json.loads(arquivos[0].read_text(encoding="utf-8"))


def conferir_mapa(nome, dados):
    with (RAIZ / "src" / "cg" / "maps" / nome).open(encoding="utf-8", newline="") as arquivo:
        grade = list(csv.reader(arquivo))
    inicio = next((l, c) for l, linha in enumerate(grade) for c, valor in enumerate(linha) if valor == "r")
    alvo = next((l, c) for l, linha in enumerate(grade) for c, valor in enumerate(linha) if valor == "t")
    exigir(dados["resultado"] == "alvo_alcancado", f"{nome}: {dados['resultado']}: {dados['erro']}")
    exigir(tuple(dados["origem_absoluta"]) == inicio, f"{nome}: origem incorreta.")
    exigir(tuple(dados["posicao_absoluta"]) == alvo, f"{nome}: posição final incorreta.")
    exigir(dados["comandos_enviados"] == dados["movimentos_confirmados"], "Existem movimentos não confirmados.")
    exigir(dados["movimento_pendente"] is None, "O navegador terminou com comando pendente.")
    for celula in dados["celulas"]:
        linha, coluna = celula["linha"] + inicio[0], celula["coluna"] + inicio[1]
        exigir(0 <= linha < len(grade) and 0 <= coluna < len(grade[0]), "Célula fora da grade.")
        esperado = grade[linha][coluna]
        esperado = "f" if esperado == "r" else esperado
        exigir(celula["tipo"] == esperado, f"{nome}: mapa incorreto em {(linha, coluna)}.")
    for movimento in dados["historico"]:
        relativa = movimento["para"]
        absoluta = [relativa[0] + inicio[0], relativa[1] + inicio[1]]
        exigir(movimento["posicao_absoluta"] == absoluta, "Odometria inconsistente no histórico.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mapas", nargs="+", help="nomes CSV; padrão: todos os mapas")
    parser.add_argument("--gui", action="store_true", help="abrir a janela real do jogo")
    parser.add_argument("--intervalo", type=float, default=0.0)
    parser.add_argument("--timeout", type=float, default=120.0)
    args = parser.parse_args()
    mapas = args.mapas or [p.name for p in sorted((RAIZ / "src" / "cg" / "maps").glob("*.csv"))]
    agora = datetime.now(ZoneInfo("America/Sao_Paulo"))
    pasta = RAIZ / "outputs" / "validacao_ros2" / agora.strftime("sessao-%Y%m%d-%H%M%S-%f")
    pasta.mkdir(parents=True)
    ambiente = os.environ.copy()
    ambiente["ROS_DOMAIN_ID"] = "74"
    ambiente["SDL_AUDIODRIVER"] = "dummy"
    if args.gui:
        ambiente.pop("SDL_VIDEODRIVER", None)
    else:
        ambiente["SDL_VIDEODRIVER"] = "dummy"
    exe_jogo = Path(get_package_prefix("cg")) / "lib" / "cg" / "maze"
    exe_dfs = Path(get_package_prefix("cg_explorer")) / "lib" / "cg_explorer" / "dfs"
    resumo = {"inicio": agora.isoformat(), "modo": "janela" if args.gui else "tela_virtual", "mapas": []}

    for nome in mapas:
        exigir(Path(nome).name == nome and nome.endswith(".csv"), "Informe apenas nomes de arquivos CSV.")
        destino = pasta / Path(nome).stem
        destino.mkdir()
        jogo = navegador = None
        with (destino / "jogo.log").open("w", encoding="utf-8") as log_jogo, (
            destino / "dfs.log"
        ).open("w", encoding="utf-8") as log_dfs:
            try:
                jogo = subprocess.Popen([str(exe_jogo), "--map", nome], env=ambiente, stdout=log_jogo, stderr=subprocess.STDOUT)
                navegador = subprocess.Popen([
                    str(exe_dfs), "--ros-args", "-p", f"saida:={destino}",
                    "-p", f"intervalo:={args.intervalo}",
                ], env=ambiente, stdout=log_dfs, stderr=subprocess.STDOUT)
                aguardar(navegador, jogo, args.timeout)
                exigir(navegador.returncode == 0, f"Falha na DFS. Consulte {destino / 'dfs.log'}")
                arquivo, dados = carregar_relatorio(destino)
                conferir_mapa(nome, dados)
                item = {
                    "mapa": nome, "resultado": dados["resultado"],
                    "movimentos": dados["movimentos_confirmados"],
                    "retornos": dados["retornos_confirmados"],
                    "visitadas": dados["quantidade_visitadas"],
                    "conhecidas": dados["quantidade_conhecidas"],
                    "duracao_segundos": dados["duracao_segundos"],
                    "relatorio": str(arquivo.relative_to(RAIZ)),
                }
                resumo["mapas"].append(item)
                (pasta / "resumo.json").write_text(json.dumps(resumo, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                print(f"OK {nome}: {item['movimentos']} movimentos, {item['retornos']} retornos, mapa conferido.", flush=True)
            finally:
                encerrar(navegador)
                encerrar(jogo)

    # Confere a parada por timeout sem nenhum simulador ativo.
    destino = pasta / "sem_simulador"
    destino.mkdir()
    with (destino / "dfs.log").open("w", encoding="utf-8") as log_dfs:
        processo = subprocess.Popen([
            str(exe_dfs), "--ros-args", "-p", f"saida:={destino}", "-p", "timeout:=1.0",
        ], env=ambiente, stdout=log_dfs, stderr=subprocess.STDOUT)
        try:
            aguardar(processo, None, 15.0)
            _, dados = carregar_relatorio(destino)
            exigir(processo.returncode != 0 and dados["resultado"] == "timeout", "Falha ao detectar ausência do jogo.")
            exigir(dados["comandos_enviados"] == 0, "Comando inesperado sem simulador.")
            resumo["timeout_sem_simulador"] = "validado"
            (pasta / "resumo.json").write_text(json.dumps(resumo, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print("OK: ausência de simulador detectada, relatório de timeout salvo.", flush=True)
        finally:
            encerrar(processo)

    print(f"Validação concluída. Resumo: {pasta / 'resumo.json'}", flush=True)


if __name__ == "__main__":
    main()
