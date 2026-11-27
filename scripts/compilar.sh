#!/usr/bin/env bash
# Execute no Ubuntu: bash scripts/compilar.sh
set -eo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
if [[ ! -f /opt/ros/jazzy/setup.bash ]]; then
    echo 'ROS 2 Jazzy não encontrado. Execute primeiro o roteiro de instalação.' >&2
    exit 1
fi

source /opt/ros/jazzy/setup.bash
# A geração de interfaces falha quando o diretório de build contém espaços
# ou acentos. O código fica na pasta original; os artefatos ficam no Linux.
workspace_linux="${HOME}/ponderada-s7-ws"
mkdir -p -- "$workspace_linux"
colcon --log-base "$workspace_linux/log" build \
    --base-paths "$PWD/src" \
    --build-base "$workspace_linux/build" \
    --install-base "$workspace_linux/install" \
    --event-handlers console_direct+

echo 'Build concluído. Para usar os pacotes neste terminal:'
echo 'source /opt/ros/jazzy/setup.bash'
echo "source $workspace_linux/install/setup.bash"
