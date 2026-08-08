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

"""Anchor pytest's rootdir at the repository root.

The example tests import the ``examples`` package (e.g.
``from examples.local.demo import ...``). ``examples`` is not an installed
distribution -- it lives at the repo root -- so it is only importable when the
repo root is on ``sys.path``. A root conftest.py makes pytest add the repo root
in its default ``prepend`` import mode, so the example tests resolve regardless
of the working directory pytest is invoked from (local or CI).
"""
