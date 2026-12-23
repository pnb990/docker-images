<!--
SPDX-FileCopyrightText: 2025 Pierre-Noel Bouteville  <pnb990@gmail.com>

SPDX-License-Identifier: BSD-3-Clause
-->

Docker Images Repository
========================

Central build of the container images shared by the firmware and python
projects. A generator turns a declarative configuration into Dockerfiles, and
a CI workflow builds them and pushes them to the registry.

Layout
------

| Path | Role |
| --- | --- |
| `config/default/config.yaml` | what to build: features, images, variants |
| `ressources/templates/*.j2` | one file per feature, plus the skeleton |
| `src/docker_images/` | generator |
| `images/*.Dockerfile` | **generated**, committed, consumed by the CI |
| `.forgejo/workflows/` | build and push, tests, REUSE lint |

Model: features, images, variants
---------------------------------

A **feature** is a self-contained snippet of Dockerfile (`locale`, `systemd`,
`git`, `build`, `python`, `uv`, `arm-13.2.rel1`, `arm-15.3.rel1`, `doxygen`,
`ci-runtime`, `dev`, `jlink`, `x11`, `pyqt6`, `node`, `xtensa-lx106`,
`debpkg`, `rust`, `probe-rs`, `rust-deb`). It installs what it needs itself,
so it can be reused by any image.

Every variant of every image starts with `locale`, `systemd` then `git`.
systemd is installed, not running: it is not PID 1, so the containers behave
as before, but `systemctl`, `systemd-analyze`, `systemd-sysusers` and
`systemd-tmpfiles` are there, for a package's maintainer scripts and for tests
that check units (`systemd-analyze verify`, `systemctl is-enabled`). It costs
about 20 MB, put everywhere rather than discovered missing project by project.
It is never PID 1: a test that needs it running uses a VM (`debian-pkg`,
below).

git comes from trixie-backports instead of trixie, whose 2.47 cannot read
relative-path worktrees. The build fails below 2.48, and otherwise takes the
version backports has that day. The source is removed from the image, so that
nothing else comes from backports unnoticed; the few libraries git needs from
there (libcurl's gnutls flavour and libnghttp3 among them) stay installed.
They clash with trixie's `libcurl4-gnutls-dev` and `libcurl4-openssl-dev`: a
project that needs one adds the backports source and installs it with
`-t trixie-backports`.

The two ARM toolchains are two features and two images,
`fw-arm-none-eabi-13.2.rel1` and `fw-arm-none-eabi-15.3.rel1`, with the same
variants: a project moves to the new toolchain by changing its image name.
Both features include `arm-none-eabi.j2`; only 15.3.rel1 checks the tarball
checksum, since adding one to 13.2.rel1 would rebuild its published layers.

An **image** picks a base image, and each of its **variants** lists the
features to stack, in order:

```yaml
images:
  fw-arm-none-eabi-13.2.rel1:
    from: "debian:trixie-slim"
    variants:
      base: [locale, build, python, uv, arm-13.2.rel1]
      ci: [locale, build, python, uv, arm-13.2.rel1, ci-runtime, clang]
      dev: [locale, build, python, uv, arm-13.2.rel1, ci-runtime, clang, dev]
      doc: [locale, build, python, uv, arm-13.2.rel1, ci-runtime, clang, doxygen]
```

The order matters twice:

- it is the order of the layers, so reordering a feature invalidates every
  layer after it and forces a full rebuild and re-push;
- read vertically, `base` is a prefix of `ci`, which is a prefix of both `dev`
  and `doc`. That common prefix is what lets the variants share the expensive
  layers,
  starting with the 1.2 GB ARM toolchain. The sharing itself comes from the
  build cache declared in the build workflow (`cache-from` / `cache-to`):
  identical instructions alone do not produce identical layers.

Which variant to consume:

| Variant | For |
| --- | --- |
| `base` | build only, no CI plumbing |
| `ci` | jobs running under the Forgejo runner (node, git, ssh), shellcheck, plus clang 21 (clang-format, clang-tidy) in the C images; every image but `node` also has uv, which the `standard.yaml` checks of soft-lib/coding-rules need |
| `dev` | devcontainers: probes, debuggers, non-root `dev` user, git >= 2.48, the lifecycle scripts |
| `doc` | the CI job that generates the doxygen documentation, and it only |
| `dev-x11` | `dev` plus an X11 client stack and tkinter, for the GUI tools |
| `dev-pyqt6` | `dev-x11` plus Qt 6 and its python bindings |

`doc` is `ci` plus `doxygen` and `graphviz`, 357 MB of which 293 MB is doxygen
alone (the Debian package depends on libclang). That is why it is a variant of
its own instead of a feature of `base`: only the documentation job pays for
it, no firmware build and no devcontainer does. It keeps the ARM toolchain
because the `doc` target of the projects is a target of their firmware CMake
project, so reaching it means configuring that project.

`dev-x11` is `dev` plus `python3-tk`, `xauth` and `x11-apps`, 11 MB. It exists
because Debian keeps `tkinter` out of the `python3` package -- `_tkinter`
drags in Tcl/Tk and X11, which a CI image has no use for -- and because it
cannot be installed from PyPI: it is a C extension of the standard library.
The container stays an X *client*; the display comes from the host through
`$DISPLAY` and the socket the devcontainer bind-mounts:

```jsonc
// .devcontainer/devcontainer.json
"containerEnv": { "DISPLAY": "${localEnv:DISPLAY}" },
"mounts": [
    "source=/tmp/.X11-unix,target=/tmp/.X11-unix,type=bind"
],
```

`xeyes` answers "is the display reachable at all" without involving python.

Mounting the socket is not enough by itself: an X server that accepts local
clients by user id (`SI:localuser:`, the common default) checks the uid on the
other end of the socket. The `dev` user is uid 1000, so it is let in when the
user on the host is uid 1000 too, and a shell that has become root in the
container is refused -- "Authorization required, but no authorization protocol
specified", which is the same message a missing cookie gives. If the uids
differ, forward the cookie instead: mount an `.Xauthority` and point
`XAUTHORITY` at it.

`dev-pyqt6` is `dev-x11` plus `python3-pyqt6`, 114 MB more: Qt 6 from Debian,
bindings included, no wheel to build. It pulls what the xcb platform plugin
needs on its own, `libxcb-cursor0` included. Debian installs the bindings in
`/usr/lib/python3/dist-packages`, which a uv project environment does not see:
either create it with `uv venv --system-site-packages`, or declare `pyqt6` /
`pyside6` in the project dependencies and let the PyPI wheel bring its own Qt
into `.venv` -- it still needs the system libraries this variant installs.
A script run with `/usr/bin/python3` needs no setup at all.

The `node` image is for JavaScript/TypeScript projects and VS Code
extensions. Its `node` feature installs a current Node LTS from the official
tarball (checksum verified) into `/usr/local`, plus `typescript`, `tsx` and
`@vscode/vsce` globally, all pinned by `ARG`. Debian trixie ships Node 20,
out of support since April 2026, which is why the apt package is not enough.
`ci` still carries `ci-runtime`'s apt node, shadowed on `PATH`. Its `dev`
variant follows `python3:dev`: `ci` plus `build` and `dev`.

The `fw-xtensa-lx106-esp-2020r3` image builds ESP8266 firmware. Its
`xtensa-lx106` feature installs Espressif's toolchain (checksum verified
against the SDK's own `tools/tools.json`) and ESP8266_RTOS_SDK pinned by
commit -- its last tag, v3.4, dates from 2021 while master still gets fixes.
The SDK's python tooling runs on its own uv-managed interpreter in
`$IDF_PYTHON_ENV_PATH`, reached through `/usr/local/bin/idf.py`, so it never
mixes with Debian's `python3` or a project's uv environment; its one extra pin
is `setuptools<80`, since the SDK imports `pkg_resources`. The image build
compiles the SDK's `hello_world`, so a broken chain is never pushed.
Espressif publishes the toolchain for x86 only: the image is amd64-only.

The `debian-pkg` image builds and checks Debian packages, for the `deb-build`
workflow of soft-lib/ci. Its `debpkg` feature installs `build-essential`
(required by `dpkg-buildpackage` even for an `Architecture: all` package),
`debhelper`, `dpkg-dev`, `lintian` and `autopkgtest` (the package's own
`debian/tests/`, run on the installed package). It also installs qemu, for
autopkgtest's `qemu` backend: a test that needs a service really started runs
in a VM with its own systemd, in a container given `--device /dev/kvm` and no
`--privileged`. The command `autopkgtest-vm ./*.deb source/` does it; it
downloads the VM's disk image, which is not included. A package's own
Build-Depends stay out of the image: the job installs them from its
`debian/control` with `apt-get build-dep -y ./`. The `dev` variant adds python,
uv and `dev` to `ci`, for the devcontainer of a package written in Python.

The `fw-rust` image builds Rust firmware for the Cortex-M4F
(pnbchrono-fw-rust). Its `rust` feature installs rustup from its versioned
archive (checksum verified) into `/usr/local/rustup` and `/usr/local/cargo`,
with a pinned stable toolchain, the `thumbv7em-none-eabihf` target, `rustfmt`,
`clippy` and `llvm-tools`, plus `flip-link` (the linker of embassy projects,
which turns a stack overflow into a fault) and `cargo-binutils`. Both
directories are world-writable, so a `rust-toolchain.toml` asking for another
toolchain works as any user; a devcontainer that wants its registry cache to
survive rebuilds sets its own `CARGO_HOME`, the tools staying on `PATH`. The
`dev` variant adds the `probe-rs` feature after `dev`: `probe-rs` and
`defmt-print`, built from crates.io with `--locked`, which makes its first
build long. The host still needs probe-rs's udev rules for the probe to be
reachable from the container.

The `deb-rust` image builds Debian packages of Rust programs, for amd64 and
arm64, for the `cargo-deb` workflow of soft-lib/ci (defmt-print-deb). It is
`debian-pkg`'s `debpkg`, then `fw-rust`'s `rust`, then the `rust-deb`
feature: the `x86_64-unknown-linux-gnu` and `aarch64-unknown-linux-gnu`
targets, the arm64 cross gcc (set as cargo's linker for that target) and
`cargo-deb`. arm64 is cross-compiled from the amd64 runner; the image build
links a hello world for it, so a broken cross chain is never pushed.

`dev` ends on `USER dev`. Only a feature that switches back to root itself can
be stacked on top of it, which is what `jlink`, `x11` and `probe-rs` do, and
why they come last.

**What `dev` gives a devcontainer.**

Every variant that runs a devcontainer has `dev`, so it carries what each of
them needs, instead of a feature that a new variant could forget:

- **git >= 2.48**, from trixie-backports (Debian trixie ships 2.47), for
  relative worktree links: the devcontainer mounts the parent of
  the workspace, and only relative links resolve on both sides.
- **The lifecycle scripts**, from `ressources/devcontainer/` into
  `/usr/local/share/devcontainer/`. They are versioned by the image tag that
  each repository pins, instead of being copied into it:

  | Script | Does |
  | --- | --- |
  | `post-create.sh` | checks the worktree links, sets up `XDG_RUNTIME_DIR` and the Claude Code volume, checks the submodules out, then sources `.devcontainer/project-install.sh` when the repository has one |
  | `post-start.sh` | in a library, clones the coding rules and moves them to the commit its workflows call (RG27 of soft-lib/coding-rules), then sources `.devcontainer/project-start.sh` when the repository has one (a service to start at every start, the container having no init) |
  | `check-git-worktree.sh` | fails on an absolute worktree link, saying what to run on the host |
  | `persist-claude-config.sh` | keeps the Claude Code login in the `claude-code-config` volume |

  ```jsonc
  // .devcontainer/devcontainer.json
  "postCreateCommand": "/usr/local/share/devcontainer/post-create.sh ${containerWorkspaceFolder}",
  "postStartCommand": "/usr/local/share/devcontainer/post-start.sh ${containerWorkspaceFolder}",
  ```

  They are the last layer of `dev`, so changing one rebuilds that layer and
  the features stacked after `dev`, never git.

The `jlink` feature is declared with **no variant using it**, and the template
is kept for the same reason. There used to be a `dev-jlink` variant; it was
removed for two reasons that point the same way. SEGGER restricts the
redistribution of the JLink `.deb`, so the image could never be pushed to the
registry at all -- and the J-Link runs on the host anyway, the devcontainer
reaching it over gdb, which needs nothing installed in the image.

Should that change, putting it back is one entry under `variants:`, then
regenerate:

```yaml
      dev-jlink:
        [locale, build, python, uv, arm-13.2.rel1, ci-runtime, dev, jlink]
```

Local usage
-----------

Requires `uv`, `git` and `docker`.

```bash
uv sync                          # create the environment from uv.lock
uv run docker-images             # regenerate images/
docker build -f images/python3.ci.Dockerfile -t local/python3:ci .
```

`images/` is generated but committed, because the build workflow reads it
directly. Never edit a file in there by hand: regenerate and commit the result.

Two things enforce that. In CI, `checks.yaml` runs
`tests/check_images_uptodate.sh` as its build step and fails when the committed
files are not what the generator produces. Locally, an optional hook asks the
same question before the commit rather than after the push:

```bash
git config core.hooksPath tools/git-hooks
```

It compares the generator's output against the **index**, so a forgotten
regeneration costs a `git add` instead of a red run and a fixup commit. It says
nothing when `uv` is missing -- CI stays the authority -- and
`git commit --no-verify` skips it for one commit.

Adding a feature or a variant
-----------------------------

1. Write `ressources/templates/<feature>.j2`, with its SPDX header inside a
   `{# ... #}` comment, and make it install its own dependencies.
2. Declare it under `features:` in `config/default/config.yaml`, then add it
   to the variants that need it, keeping the common prefix first.
3. If you add a variant, add it to the `variants` list of its image in the
   matrix of `.forgejo/workflows/build-images.yaml`, right after the variant
   whose layers it extends: one job builds an image's variants in that order,
   in a single builder, so each one reuses the layers of those before it.
4. `uv run docker-images`, check the diff under `images/`, commit both
   the template and the generated files. With the hook installed, forgetting
   this step stops the commit rather than the CI.

Published tags
--------------

Each build pushes, for one image and one variant:

| Tag | Moves? | For |
| --- | --- | --- |
| `<variant>-<date>-<commit>` | no | **what consumers pin** |
| `<variant>-<commit>` | no | the same image; kept so pins written before the date existed keep resolving |
| `<variant>-<branch>` | yes | trying a work branch out |
| `<variant>` and `<variant>-latest` | yes | default branch only |

`<commit>` is the commit that last touched *that Dockerfile*, not the head of
the push, so an image nothing changed keeps its tags. `<date>` is that same
commit's date, `YYYYMMDD`, and it is there because a hash has no order: the
question a pin raises is always "am I behind?", which `ci-20260822-53142d0...`
answers at a glance and `ci-53142d0...` does not.

Inside the image, `/etc/image-info` carries `IMAGE_COMMIT` and `IMAGE_DATE`
(RFC 3339 there, since `org.opencontainers.image.created` is defined that way).
That is what makes a floating tag traceable: a green run's log says exactly
which commit to pin.

Consumers should reference the dated commit tag: bumping an image is then a
reviewable commit in the project, and a rollback is a `git revert`.
