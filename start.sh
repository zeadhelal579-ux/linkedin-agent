#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$(realpath -- "$0")")"
mkdir -p runtime
if [[ "${1:-}" == --open ]]; then
  if ! curl --silent --fail http://127.0.0.1:8765/api/status >/dev/null; then
    nohup "$PWD/start.sh" >runtime/agent.log 2>&1 </dev/null &
    for _ in {1..40}; do
      curl --silent --fail http://127.0.0.1:8765/api/status >/dev/null && break
      sleep 0.5
    done
  fi
  exec xdg-open http://127.0.0.1:8765/
fi
exec 9>runtime/agent.lock
flock -n 9 || { echo 'LinkedIn Agent already running'; exit 1; }
export OLLAMA_HOST=127.0.0.1:18434 OLLAMA_MODELS="$PWD/runtime/models"
export OLLAMA_NO_CLOUD=1 OLLAMA_NUM_PARALLEL=1
export OLLAMA_MAX_LOADED_MODELS=1
# Keep partial downloads when Ollama restarts.
export OLLAMA_NOPRUNE=true
mkdir -p runtime/ollama-home
ollama_bin=ollama
nvidia_icd=/usr/share/vulkan/icd.d/nvidia_icd.json
gpu_runtime="$PWD/runtime/ollama-vulkan/usr/bin/ollama"
if [[ -x "$gpu_runtime" && -r "$nvidia_icd" ]] && nvidia-smi -L >/dev/null 2>&1; then
  ollama_bin="$gpu_runtime"
  export OLLAMA_VULKAN=1 VK_DRIVER_FILES="$nvidia_icd"
  export LD_LIBRARY_PATH="/usr/lib/ollama${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
fi
HOME="$PWD/runtime/ollama-home" "$ollama_bin" serve >runtime/ollama.log 2>&1 9>&- &
ollama_pid=$!
trap 'kill "$ollama_pid" 2>/dev/null || true' EXIT
for _ in {1..50}; do
  kill -0 "$ollama_pid" || { cat runtime/ollama.log; exit 1; }
  curl --silent --fail "http://$OLLAMA_HOST/api/tags" >/dev/null && break
  sleep 0.2
done
python3 -B agent/server.py 9>&-
