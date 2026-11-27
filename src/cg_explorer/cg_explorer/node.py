"""Conecta a DFS a RobotSensors e MoveCmd, com um comando por vez."""

from datetime import datetime
from pathlib import Path
import time
from zoneinfo import ZoneInfo

import rclpy
from cg_interfaces.msg import RobotSensors
from cg_interfaces.srv import MoveCmd
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy

from .dfs import Estado, NavegadorDFS
from .integracao import FiltroLeituras, Referencial
from .mapa import SENSORES
from .relatorio import salvar


class NavegadorROS(Node):
    """Executar junto ao simulador, no mesmo host e com controle exclusivo."""

    def __init__(self):
        super().__init__("navegador_dfs")
        self.declare_parameter("intervalo", 0.05)
        self.declare_parameter("timeout", 10.0)
        self.declare_parameter("saida", "outputs/dfs")
        self.intervalo = float(self.get_parameter("intervalo").value)
        self.timeout = float(self.get_parameter("timeout").value)
        if self.intervalo < 0 or self.timeout <= 0:
            raise ValueError("intervalo deve ser >= 0 e timeout deve ser > 0.")

        self.navegador = NavegadorDFS()
        self.referencial = Referencial()
        self.filtro = FiltroLeituras(time.time_ns())
        self.finalizado = False
        self.resultado = None
        self.historico = []
        self.descartadas = 0
        self.posicao_absoluta = None
        self.comandos = 0
        self._futuro = None
        self._inicio = time.monotonic()
        self._liberado_em = self._inicio
        self._prazo = self._inicio + self.timeout
        self._esperando = "sensores recentes e serviço /move_command"
        agora = datetime.now(ZoneInfo("America/Sao_Paulo"))
        self.inicio_iso = agora.isoformat()
        self.pasta = (
            Path(str(self.get_parameter("saida").value)).expanduser()
            / agora.strftime("execucao-%Y%m%d-%H%M%S-%f")
        )
        self.cliente = self.create_client(MoveCmd, "/move_command")
        self.assinatura = self.create_subscription(
            RobotSensors, "/culling_games/robot_sensors", self._receber,
            QoSProfile(depth=1, reliability=ReliabilityPolicy.BEST_EFFORT),
        )
        self.vigia = self.create_timer(0.1, self._verificar_timeout)
        self.get_logger().info("DFS iniciada: aguardando sensores e serviço de movimento.")

    def _verificar_timeout(self):
        if not self.finalizado and time.monotonic() > self._prazo:
            self.encerrar("timeout", f"Tempo esgotado aguardando {self._esperando}.")

    def _receber(self, msg, info):
        if self.finalizado or self._futuro is not None:
            return
        if time.monotonic() < self._liberado_em or not self.cliente.service_is_ready():
            return
        try:
            if not self.filtro.aceitar(info["source_timestamp"]):
                self.descartadas += 1
                return
            self.navegador.observar({campo: getattr(msg, campo) for campo in SENSORES})
            movimento = self.navegador.proximo_movimento()
            if movimento is None:
                self.encerrar(self.navegador.estado.value)
                return
            pedido = MoveCmd.Request()
            pedido.direction = movimento.direcao
            self._esperando = f"resposta ao comando {movimento.direcao}"
            self._prazo = time.monotonic() + self.timeout
            self._futuro = self.cliente.call_async(pedido)
            self.comandos += 1
            self._futuro.add_done_callback(self._confirmar)
        except (ValueError, RuntimeError) as erro:
            self.encerrar("erro_observacao", str(erro))

    def _confirmar(self, futuro):
        if self.finalizado:
            return
        self._futuro = None
        movimento = self.navegador.pendente
        try:
            resposta = futuro.result()
            # Campos int8[2] chegam como arrays NumPy no ROS 2. Convertemos
            # cada elemento para int, que também pode ser serializado em JSON.
            self.posicao_absoluta = tuple(int(valor) for valor in resposta.robot_pos)
            prevista = movimento.destino if resposta.success else self.navegador.posicao
            self.referencial.conferir(prevista, self.posicao_absoluta)
            self.historico.append({
                "direcao": movimento.direcao,
                "retorno": movimento.retorno,
                "sucesso": resposta.success,
                "de": self.navegador.posicao,
                "para": prevista,
                "posicao_absoluta": self.posicao_absoluta,
            })
            self.navegador.confirmar_movimento(resposta.success)
            # source_timestamp é o tempo de publicação DDS. Ambos os processos
            # usam o relógio de sistema do mesmo host, sem /use_sim_time.
            self.filtro.corte_ns = time.time_ns()
            self._liberado_em = time.monotonic() + self.intervalo
            self._prazo = self._liberado_em + self.timeout
            self._esperando = "sensores publicados após a confirmação do movimento"
            if self.navegador.estado != Estado.EXPLORANDO:
                self.encerrar(self.navegador.estado.value)
            elif len(self.historico) % 50 == 0:
                self.get_logger().info(
                    f"{len(self.historico)} movimentos; "
                    f"{len(self.navegador.visitados)} células visitadas."
                )
        except Exception as erro:
            # Se não pudemos confirmar a posição, não avançamos a odometria.
            if self.navegador.pendente is not None:
                self.navegador.confirmar_movimento(False)
            self.encerrar("erro_movimento", str(erro))

    def encerrar(self, resultado, erro=None):
        if self.finalizado:
            return
        self.finalizado = True
        self.resultado = resultado
        if self._futuro is not None:
            self._futuro.cancel()
        detalhes = {
            "resultado": resultado,
            "erro": erro,
            "inicio": self.inicio_iso,
            "duracao_segundos": round(time.monotonic() - self._inicio, 3),
            "origem_absoluta": self.referencial.origem,
            "posicao_absoluta": self.posicao_absoluta,
            "comandos_enviados": self.comandos,
            "movimentos_confirmados": sum(item["sucesso"] for item in self.historico),
            "retornos_confirmados": sum(
                item["sucesso"] and item["retorno"] for item in self.historico
            ),
            "leituras_antigas_descartadas": self.descartadas,
            "historico": self.historico,
        }
        try:
            destino = salvar(self.pasta, self.navegador, detalhes)
            self.get_logger().info(f"Execução encerrada: {resultado}. Relatório: {destino}")
        except (OSError, TypeError, ValueError) as falha:
            self.resultado = "erro_saida"
            self.get_logger().error(f"Não foi possível salvar o relatório: {falha}")
        if erro:
            self.get_logger().error(erro)


def main(args=None):
    rclpy.init(args=args)
    node = None
    try:
        node = NavegadorROS()
        while rclpy.ok() and not node.finalizado:
            rclpy.spin_once(node, timeout_sec=0.1)
    except (KeyboardInterrupt, ExternalShutdownException):
        if node is not None:
            node.encerrar("interrompido", "Execução interrompida pelo usuário.")
    finally:
        if node is not None:
            if not node.finalizado:
                node.encerrar("interrompido", "Contexto ROS encerrado.")
            node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()
    return 0 if node is not None and node.resultado == "alvo_alcancado" else 1
