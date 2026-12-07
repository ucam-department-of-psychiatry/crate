#!/bin/bash

# -----------------------------------------------------------------------------
# Setup
# -----------------------------------------------------------------------------

set -e

export PYTORCH_ALLOC_CONF=expandable_segments:True
# ... formerly PYTORCH_CUDA_ALLOC_CONF

SCRIPT_DIR=$( cd -- "$( dirname -- "${BASH_SOURCE[0]}" )" &> /dev/null && pwd )
Q_DIR="${SCRIPT_DIR}/questions"
DOC_DIR="${SCRIPT_DIR}/input_text"
OUT_DIR="${SCRIPT_DIR}/output/"

PYFILE="${SCRIPT_DIR}/demo_decision_models.py"

QFILES=(${Q_DIR}/*)
DOCFILES=(${DOC_DIR}/*)
TDDOCFILES=(${DOC_DIR}/td*)
# ... note: that syntax fails, giving a literal *, if the directory is empty.

# -----------------------------------------------------------------------------
# Just TD for a moment:
# -----------------------------------------------------------------------------

# JEV-9B is poor, regardless of careful prompt engineering. Not good enough.
# Although: not actually as bad as I first thought; perhaps I had a tokenizer
# problem.
#
# python "${PYFILE}" \
#     --model autotrust/JEV-9B \
#     --debug_force_model \
#     --questions "${Q_DIR}/q_tardive_dyskinesia.toml" \
#     --documents "${TDDOCFILES[@]}" \
#     --output "${OUT_DIR}/output_td_JEV-9B.json"

# autotrust/GEV-26B-Decide-NVFP4 is much better than JEV-9B. However...

# This is more like it:
#
# python "${PYFILE}" \
#     --model autotrust/GEV-26B-Decide \
#     --cpu \
#     --questions "${Q_DIR}/q_tardive_dyskinesia.toml" \
#     --documents "${TDDOCFILES[@]}" \
#     --output "${OUT_DIR}/output_td_GEV-26B-Decide.json"

# -----------------------------------------------------------------------------
# Everything
# -----------------------------------------------------------------------------

python "${PYFILE}" \
    --model autotrust/GEV-26B-Decide \
    --cpu \
    --questions "${QFILES[@]}" \
    --documents "${DOCFILES[@]}" \
    --output "${OUT_DIR}/output_all_GEV-26B-Decide.json" 
