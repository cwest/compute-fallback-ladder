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
# Withdraw the fake accelerator capacity so you can watch the ladder descend.
set -euo pipefail

CLUSTER="${CLUSTER:-cfl-demo}"
NODE="${CLUSTER}-control-plane"
ACCEL_LABEL="cfl.dev/accelerator"
ACCEL_RESOURCE="cfl.dev~1accelerator-units"

echo "removing accelerator label and fake capacity from '${NODE}'..."
kubectl label node "${NODE}" "${ACCEL_LABEL}-" 2>/dev/null || true

kubectl proxy --port=8001 >/dev/null 2>&1 &
PROXY_PID=$!
trap 'kill "${PROXY_PID}" 2>/dev/null || true' EXIT
sleep 2
curl -sf --header "Content-Type: application/json-patch+json" \
  --request PATCH \
  --data "[{\"op\": \"remove\", \"path\": \"/status/capacity/${ACCEL_RESOURCE}\"}]" \
  "http://localhost:8001/api/v1/nodes/${NODE}/status" >/dev/null 2>&1 || true

# Wait until the resource is gone from allocatable so a demo run does not race.
echo "waiting for the fake accelerator to clear from node allocatable..."
for _ in $(seq 1 30); do
  got="$(kubectl get node "${NODE}" -o jsonpath='{.status.allocatable.cfl\.dev/accelerator-units}')"
  if [ -z "${got}" ]; then
    break
  fi
  sleep 1
done

echo "done. run:  python -m examples.kubernetes.demo   (it should now pick 'cpu')"
