#!/usr/bin/env bash
# サーバー初期設定（Ubuntu 24.04）。一度だけ実行する。
set -euo pipefail
sudo apt-get update -y
sudo apt-get install -y python3-pip python3-venv unzip jq
command -v aws >/dev/null || sudo snap install aws-cli --classic
[ -d ~/qd ] || python3 -m venv ~/qd
source ~/qd/bin/activate
pip install -q pandas numpy scipy pyyaml pytest scikit-learn requests
cd "$(dirname "$0")" && python -m pytest -q tests | tail -1
