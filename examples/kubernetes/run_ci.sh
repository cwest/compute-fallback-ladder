#!/usr/bin/env bash
# Copyright 2026 Casey West
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
# End-to-end check of the kubernetes example, run in CI against a real kind
# cluster: with fake accelerator capacity the ladder must pick 'gpu'; after
# withdrawing it, the ladder must descend to 'cpu'. Exits non-zero on any
# mismatch so CI fails loudly.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "${HERE}/../.." && pwd)"
cd "${ROOT}"

echo "== setup: kind cluster + fake accelerator =="
"${HERE}/setup.sh"

echo "== assert: ladder picks the GPU rung =="
out="$(python -m examples.kubernetes.demo)"
echo "${out}"
echo "${out}" | grep -q "chosen rung: gpu" || {
  echo "FAIL: expected the GPU rung while accelerator capacity is advertised" >&2
  exit 1
}

echo "== withdraw: remove fake accelerator =="
"${HERE}/withdraw.sh"

echo "== assert: ladder descends to the CPU rung =="
out="$(python -m examples.kubernetes.demo)"
echo "${out}"
echo "${out}" | grep -q "chosen rung: cpu" || {
  echo "FAIL: expected descent to the CPU rung after capacity withdrawal" >&2
  exit 1
}

echo "PASS: kubernetes example descended from gpu to cpu as capacity was withdrawn."
