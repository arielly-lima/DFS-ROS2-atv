#!/usr/bin/env bash
# Execute no Ubuntu 24.04: sudo bash scripts/instalar_ros.sh
set -euo pipefail

if [[ ${EUID} -ne 0 ]]; then
    echo 'Execute com sudo: sudo bash scripts/instalar_ros.sh' >&2
    exit 1
fi

source /etc/os-release
if [[ ${ID} != ubuntu || ${VERSION_ID} != 24.04 ]]; then
    echo 'Este roteiro foi preparado para Ubuntu 24.04 (ROS 2 Jazzy).' >&2
    exit 1
fi

export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y ca-certificates curl

# Pacote oficial que configura o repositório e suas chaves de assinatura.
# Referência: documentação de instalação do ROS 2 Jazzy no Ubuntu.
if ! dpkg-query -W -f='${Status}' ros2-apt-source 2>/dev/null | grep -q 'install ok installed'; then
    pacote_temporario=$(mktemp --suffix=.deb)
    trap 'rm -f -- "$pacote_temporario"' EXIT
    versao_fonte=$(curl --fail --silent --show-error --location \
        --output /dev/null --write-out '%{url_effective}' \
        https://github.com/ros-infrastructure/ros-apt-source/releases/latest)
    versao_fonte=${versao_fonte##*/}
    curl --fail --location --output "$pacote_temporario" \
        "https://github.com/ros-infrastructure/ros-apt-source/releases/download/${versao_fonte}/ros2-apt-source_${versao_fonte}.${UBUNTU_CODENAME}_all.deb"
    dpkg -i "$pacote_temporario"
fi

apt-get update
apt-get install -y \
    ros-jazzy-ros-base \
    ros-jazzy-rosidl-default-generators \
    python3-colcon-common-extensions \
    python3-pygame \
    python3-pytest \
    build-essential

echo 'Instalação concluída. Em cada terminal, execute: source /opt/ros/jazzy/setup.bash'
