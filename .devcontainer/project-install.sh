# shellcheck shell=bash
# SPDX-FileCopyrightText: 2026 Pierre-Noel Bouteville <pnb990@gmail.com>
#
# SPDX-License-Identifier: BSD-3-Clause
#
# The repository's own part of the image's post-create.sh, which sources it
# at the end (not executable on its own): log/step are defined there, the cwd
# and WORKSPACE_DIR are the workspace, and the submodules are already checked
# out. Each step wrapped in `step`.

# Git runs nothing on clone, so a fresh clone gets the links of the coding
# rules (CLAUDE.md, tool configurations) here; without a terminal, setup.sh
# keeps the languages AGENTS.md already imports.
step lib_ext/coding-rules/setup.sh

# Python dependencies (venv in ./.venv). A new repository has no uv.lock yet,
# and no pyproject.toml before its skeleton is written.
if [ -f uv.lock ]; then
    step uv sync --frozen
elif [ -f pyproject.toml ]; then
    step uv sync
fi
