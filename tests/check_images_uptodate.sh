#!/bin/sh
# SPDX-FileCopyrightText: 2026 Pierre-Noel Bouteville <pnb990@gmail.com>
#
# SPDX-License-Identifier: BSD-3-Clause
#
# The Dockerfiles under images/ are generated from ressources/templates/ by
# src/docker_images/, but the build workflow consumes the committed files
# directly. Without this check, a hand edit of a generated file -- or a
# template change that was never regenerated -- goes unnoticed and gets
# published.
#
# This is the whole test suite of the repository, which is why it is what the
# checks.yaml caller passes as its `build:` input. A script is what a caller
# can name in one line, and what can be run by hand the same way CI runs it.

set -eu

cd "$(dirname "$0")/.."

uv run docker-images

readonly EXIT_OK=0
readonly EXIT_OUT_OF_DATE=1

status=$EXIT_OK

if [ -n "$(git status --porcelain images/)" ]; then
    echo "images/ is out of date."
    echo "Run: uv run docker-images, then commit images/."
    git status --porcelain images/
    git --no-pager diff -- images/
    status=$EXIT_OUT_OF_DATE
fi

exit "$status"
