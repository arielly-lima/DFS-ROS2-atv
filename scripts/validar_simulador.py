"""Valida sensores e movimentos usando uma instância real do simulador ROS 2.

Execute após compilar e carregar install/setup.bash. Por padrão, usa uma tela
virtual do SDL; --gui abre uma janela por alguns segundos para testar o WSLg.
O domínio ROS 73 isola esta verificação das sessões normais do jogo.
"""

import argparse
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import time

import rclpy
from ament_index_python.packages import get_package_prefix
from cg_interfaces.msg import RobotSensors
from cg_interfaces.srv import MoveCmd
from rclpy.qos import qos_profile_sensor_data


def esperar(node, processo, condicao, descricao, timeout=15.0):
    """Processa callbacks até obter a condição esperada ou um erro explícito."""
    limite = time.monotonic() + timeout
    while time.monotonic() < limite:
        if processo.poll() is not None:
            raise RuntimeError("o simulador encerrou antes de terminar a validação")
        rclpy.spin_once(node, timeout_sec=0.05)
        if condicao():
            return
    raise RuntimeError(f"tempo esgotado: {descricao}")


def exigir(condicao, descricao):
    if not condicao:
        raise RuntimeError(descricao)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gui", action="store_true", help="testar janela real")
    args = parser.parse_args()

    os.environ["ROS_DOMAIN_ID"] = "73"
    ambiente = os.environ.copy()
    ambiente["SDL_AUDIODRIVER"] = "dummy"
    if args.gui:
        ambiente.pop("SDL_VIDEODRIVER", None)
    else:
        ambiente["SDL_VIDEODRIVER"] = "dummy"

    executavel = Path(get_package_prefix("cg")) / "lib" / "cg" / "maze"
    rclpy.init(args=[])
    node = rclpy.create_node("validacao_simulador")
    sensores = []

    # Mantém apenas a última leitura para não acumular mensagens a 100 Hz.
    def receber(msg):
        sensores[:] = [msg]

    assinatura = node.create_subscription(
        RobotSensors, "/culling_games/robot_sensors", receber,
        qos_profile_sensor_data,
    )
    cliente = node.create_client(MoveCmd, "/move_command")

    with tempfile.TemporaryFile(mode="w+") as log:
        processo = None
        try:
            processo = subprocess.Popen(
                [str(executavel), "--map", "test.csv"],
                env=ambiente, stdout=log, stderr=subprocess.STDOUT,
            )
            esperar(node, processo, cliente.service_is_ready, "serviço de movimento")
            esperar(node, processo, lambda: bool(sensores), "primeira leitura dos sensores")

            leitura = sensores[0]
            esperado = {
                "up": "b", "down": "f", "left": "b", "right": "f",
                "up_left": "b", "up_right": "b",
                "down_left": "b", "down_right": "f",
            }
            exigir(
                all(getattr(leitura, campo) == valor for campo, valor in esperado.items()),
                "as oito leituras iniciais diferem do esperado para test.csv",
            )
            print("OK: tópico recebido com QoS compatível e oito sensores corretos.")

            for direcao, sucesso, posicao in (
                ("up", False, (1, 1)),
                ("right", True, (1, 2)),
                ("left", True, (1, 1)),
            ):
                pedido = MoveCmd.Request()
                pedido.direction = direcao
                futuro = cliente.call_async(pedido)
                esperar(node, processo, futuro.done, f"resposta ao movimento {direcao}")
                resposta = futuro.result()
                exigir(resposta.success == sucesso, f"resultado inesperado para {direcao}")
                exigir(tuple(resposta.robot_pos) == posicao, f"posição incorreta após {direcao}")
                exigir(tuple(resposta.target_pos) == (13, 14), "posição inesperada do alvo")
                print(f"OK: {direcao}; success={resposta.success}; posição={posicao}.")

                # A resposta do serviço pode chegar antes de uma nova leitura.
                # Aguarda a observação da nova posição, sem usar tempo fixo.
                esquerda = "f" if direcao == "right" else "b"
                esperar(
                    node, processo, lambda: sensores[0].left == esquerda,
                    f"sensores após {direcao}",
                )

            if args.gui:
                limite = time.monotonic() + 3.0
                while time.monotonic() < limite:
                    exigir(processo.poll() is None, "a janela do simulador encerrou")
                    rclpy.spin_once(node, timeout_sec=0.1)
                print("OK: simulador executado com janela real pelo WSLg.")

            print("Validação concluída: sensores, parede, avanço e retorno funcionam.")
        except Exception:
            log.seek(0)
            print("Log do simulador:\n" + log.read())
            raise
        finally:
            if processo is not None and processo.poll() is None:
                processo.send_signal(signal.SIGINT)
                try:
                    processo.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    processo.kill()
                    processo.wait(timeout=5)
            node.destroy_subscription(assinatura)
            node.destroy_node()
            rclpy.shutdown()


if __name__ == "__main__":
    main()
