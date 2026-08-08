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
# Create a kind cluster and advertise a FAKE accelerator on its node so the
# vendor-neutral KubernetesProbe sees obtainable accelerator capacity. A laptop
# kind node has no real GPU, so we (a) apply an accelerator label and (b) PATCH
# the node's status to advertise a fake extended resource -- the standard,
# device-plugin-free way to give the scheduler accelerator capacity for a test.
set -euo pipefail

CLUSTER="${CLUSTER:-cfl-demo}"
NODE="${CLUSTER}-control-plane"
ACCEL_LABEL="cfl.dev/accelerator"
ACCEL_VALUE="demo-gpu"
ACCEL_RESOURCE="cfl.dev~1accelerator-units"   # ~1 is JSON-Pointer-escaped '/'
ACCEL_UNITS="${ACCEL_UNITS:-1}"

if ! kind get clusters 2>/dev/null | grep -qx "${CLUSTER}"; then
  echo "creating kind cluster '${CLUSTER}'..."
  kind create cluster --name "${CLUSTER}" --wait 120s
else
  echo "reusing existing kind cluster '${CLUSTER}'"
fi

echo "waiting for node '${NODE}' to be Ready..."
kubectl wait --for=condition=Ready "node/${NODE}" --timeout=120s

echo "labelling node with ${ACCEL_LABEL}=${ACCEL_VALUE}..."
kubectl label node "${NODE}" "${ACCEL_LABEL}=${ACCEL_VALUE}" --overwrite

echo "advertising fake accelerator capacity (${ACCEL_UNITS} units)..."
# Advertise the extended resource on the node's status via a raw JSON-patch.
kubectl proxy --port=8001 >/dev/null 2>&1 &
PROXY_PID=$!
trap 'kill "${PROXY_PID}" 2>/dev/null || true' EXIT
sleep 2
curl -sf --header "Content-Type: application/json-patch+json" \
  --request PATCH \
  --data "[{\"op\": \"add\", \"path\": \"/status/capacity/${ACCEL_RESOURCE}\", \"value\": \"${ACCEL_UNITS}\"}]" \
  "http://localhost:8001/api/v1/nodes/${NODE}/status" >/dev/null

# The kubelet mirrors an extended resource from capacity into allocatable, but
# not instantly -- poll until the probe would actually see it, so a demo run
# immediately after setup does not race the status reconciliation.
echo "waiting for the fake accelerator to appear in node allocatable..."
for _ in $(seq 1 30); do
  got="$(kubectl get node "${NODE}" -o jsonpath='{.status.allocatable.cfl\.dev/accelerator-units}')"
  if [ "${got}" = "${ACCEL_UNITS}" ]; then
    break
  fi
  sleep 1
done
got="$(kubectl get node "${NODE}" -o jsonpath='{.status.allocatable.cfl\.dev/accelerator-units}')"
if [ "${got}" != "${ACCEL_UNITS}" ]; then
  echo "ERROR: accelerator capacity did not settle in allocatable (got '${got}')" >&2
  exit 1
fi

echo "done. the node now advertises ${ACCEL_UNITS} unit(s) of cfl.dev/accelerator-units."
echo "run:  python -m examples.kubernetes.demo"
