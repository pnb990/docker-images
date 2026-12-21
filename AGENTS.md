<!--
SPDX-FileCopyrightText: 2026 Pierre-Noel Bouteville <pnb990@gmail.com>

SPDX-License-Identifier: BSD-3-Clause
-->

# Agent instructions

<!-- Created from lib_ext/coding-rules/templates/AGENTS.md by setup.sh; this
copy belongs to the project and is edited freely. setup.sh only adds the
entry of a language chosen later. -->

This project follows the shared coding rules of `soft-lib/coding-rules`,
pinned in `lib_ext/coding-rules` (RG27): a submodule in a project, a clone at
the commit its workflows call in a library. Rules are cited by ID: `RG`
general, `RC` C, `RF` firmware, `RP` Python, `RR` Rust, `RT`
TypeScript.

If `lib_ext/coding-rules/` is missing or empty, ask the user, then run
`git submodule update --init lib_ext/coding-rules` and
`lib_ext/coding-rules/setup.sh` in a project; in a library,
`git clone ssh://forgejo@gitbtv.ddns.net:443/soft-lib/coding-rules.git
lib_ext/coding-rules` and `lib_ext/coding-rules/setup.sh --library`.

## Shared rules

Listed, not imported: they stay out of the context of every agent session,
and are read when the code is checked against them.

- lib_ext/coding-rules/general/rules.md
- lib_ext/coding-rules/python/rules.md

## Project rules

What this section adds (rules of its own, documented divergences) takes
precedence over the shared rules (RG1).
