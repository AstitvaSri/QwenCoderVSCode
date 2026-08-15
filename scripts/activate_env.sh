#!/usr/bin/env bash
# Source this file from other project scripts:
#   source "${SCRIPT_DIR}/scripts/activate_env.sh"
# or from repo root:
#   source scripts/activate_env.sh
#
# Sets QWEN_ENV_DIR / PATH / PYTHON / PIP / VLLM for the qwen3-coder conda env.
# Does not require `conda activate` (works when conda hooks are missing).

# Allow re-source without error under `set -u`
: "${QWEN_ENV_NAME:=qwen3-coder}"

# Resolve repo root from this file: …/QwenCoderVSCode/scripts/activate_env.sh
_QWEN_SCRIPTS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
_QWEN_ROOT="$(cd "${_QWEN_SCRIPTS_DIR}/.." && pwd)"

# Prefer a writable project-local temp dir — /tmp is often blocked in sandboxes.
: "${QWEN_TEMP_DIR:=${_QWEN_ROOT}/TEMP}"
mkdir -p "${QWEN_TEMP_DIR}"
export QWEN_TEMP_DIR
export TMPDIR="${QWEN_TEMP_DIR}"
export TEMP="${QWEN_TEMP_DIR}"
export TMP="${QWEN_TEMP_DIR}"
# Some tools only honor TMPDIR; keep Python tempfile on the same path.
export PYTHONPYCACHEPREFIX="${QWEN_TEMP_DIR}/pycache"
mkdir -p "${PYTHONPYCACHEPREFIX}"

_qwen_resolve_env_dir() {
  if [[ -n "${QWEN_ENV_DIR:-}" && -x "${QWEN_ENV_DIR}/bin/python" ]]; then
    return 0
  fi

  local candidates=(
    "/terraDrive1/common/conda_envs/${QWEN_ENV_NAME}"
    "${HOME}/.conda/envs/${QWEN_ENV_NAME}"
    "${HOME}/miniconda3/envs/${QWEN_ENV_NAME}"
    "${HOME}/anaconda3/envs/${QWEN_ENV_NAME}"
    "/opt/conda/envs/${QWEN_ENV_NAME}"
  )

  local c
  for c in "${candidates[@]}"; do
    if [[ -x "${c}/bin/python" ]]; then
      QWEN_ENV_DIR="${c}"
      return 0
    fi
  done

  if command -v conda >/dev/null 2>&1; then
    local from_conda
    from_conda="$(conda env list 2>/dev/null | awk -v n="${QWEN_ENV_NAME}" '$1==n {print $NF; exit}')"
    if [[ -n "${from_conda}" && -x "${from_conda}/bin/python" ]]; then
      QWEN_ENV_DIR="${from_conda}"
      return 0
    fi
  fi

  return 1
}

if ! _qwen_resolve_env_dir; then
  echo "ERROR: conda env '${QWEN_ENV_NAME}' not found." >&2
  echo "  Searched common conda locations and 'conda env list'." >&2
  echo "  Create it with:  bash setup.sh" >&2
  echo "  Or set QWEN_ENV_DIR to your env path." >&2
  return 1 2>/dev/null || exit 1
fi

export QWEN_ENV_NAME QWEN_ENV_DIR
export PYTHON="${QWEN_ENV_DIR}/bin/python"
export PIP="${QWEN_ENV_DIR}/bin/pip"
export VLLM="${QWEN_ENV_DIR}/bin/vllm"

if [[ ! -x "${PYTHON}" ]]; then
  echo "ERROR: python missing in ${QWEN_ENV_DIR}" >&2
  return 1 2>/dev/null || exit 1
fi

# Put env binaries first so bare `python` / `vllm` resolve correctly.
case ":${PATH}:" in
  *":${QWEN_ENV_DIR}/bin:"*) ;;
  *) export PATH="${QWEN_ENV_DIR}/bin:${PATH}" ;;
esac

# Helpful for tools that look at CONDA_PREFIX / VIRTUAL_ENV-style vars.
export CONDA_PREFIX="${QWEN_ENV_DIR}"
export CONDA_DEFAULT_ENV="${QWEN_ENV_NAME}"

# Prefer `conda activate` when available (sets PS1/CONDA_PROMPT cleanly),
# but never fail if conda shell hooks are broken — PATH above is enough.
if [[ "${QWEN_SKIP_CONDA_ACTIVATE:-0}" != "1" ]] && command -v conda >/dev/null 2>&1; then
  # shellcheck disable=SC1091
  if eval "$(conda shell.bash hook 2>/dev/null)"; then
    conda activate "${QWEN_ENV_NAME}" >/dev/null 2>&1 || true
    # Re-assert absolute paths in case activate pointed elsewhere.
    export PYTHON="${QWEN_ENV_DIR}/bin/python"
    export PIP="${QWEN_ENV_DIR}/bin/pip"
    export VLLM="${QWEN_ENV_DIR}/bin/vllm"
    case ":${PATH}:" in
      *":${QWEN_ENV_DIR}/bin:"*) ;;
      *) export PATH="${QWEN_ENV_DIR}/bin:${PATH}" ;;
    esac
  fi
fi

if [[ "${QWEN_ENV_QUIET:-0}" != "1" ]]; then
  echo "[env] ${QWEN_ENV_NAME} -> ${QWEN_ENV_DIR}"
  echo "[env] python: $(${PYTHON} -c 'import sys; print(sys.executable)')"
fi
