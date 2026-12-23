#!/bin/bash
# SPDX-FileCopyrightText: 2026 Pierre-Noel Bouteville <pnb990@gmail.com>
#
# SPDX-License-Identifier: BSD-3-Clause
#
# Run a package's debian/tests/ in a Debian VM, where its services start.
#
# Usage: autopkgtest-vm ./*.deb source/
# Needs /dev/kvm in the container (docker run --device /dev/kvm).

set -euo pipefail

VERSION=20261217-2695
SHA512=614fad3eb62fa8863cff30e27dd5728e61a815f07d31e1c369da9afa00f5109ce5cfbb156a62136872f488d6e1537be4939213af180664154528173596a4437a
URL=https://cloud.debian.org/images/cloud/trixie/$VERSION/debian-13-nocloud-amd64-$VERSION.qcow2

## @brief Download Debian's disk image and check it is the expected one.
download_disk() {
    curl -fsSL -o "$vm/disk.qcow2" "$URL"
    echo "$SHA512  $vm/disk.qcow2" | sha512sum --check
}

## @brief Let autopkgtest in: no question at first boot, and a root shell on
##        hvc1, where it expects one.
unlock_disk() {
    add_unit systemd.unit-dropin.systemd-firstboot.service \
        '[Unit]' 'ConditionPathExists=/nonexistent'
    add_unit systemd.unit-dropin.multi-user.target \
        '[Unit]' 'Wants=root-shell.service'
    add_unit systemd.extra-unit.root-shell.service \
        '[Service]' 'ExecStart=/bin/sh' 'TTYPath=/dev/hvc1' \
        'StandardInput=tty-fail' 'StandardOutput=tty' 'StandardError=tty'
}

## @brief Give the VM the package's own apt sources, if it has any, and the
##        address of their servers.
##
## A server on this machine (127.0.0.1) is 10.0.2.2, seen from the VM.
give_apt_sources() {
    local sources=/etc/apt/sources.list.d/caller.sources
    local file
    for file in "$sources" /etc/apt/preferences.d/caller; do
        [ ! -f "$file" ] || apt_options+=("--copy=$file:$file")
    done
    [ -f "$sources" ] || return 0
    hosts=$(sed -n 's|^URIs:.*://\([^:/ ]*\).*|\1|p' "$sources" |
        xargs -r getent ahostsv4 |
        awk '$3 { sub(/^127\..*/, "10.0.2.2", $1); print $1, $3 }')
}

## @brief Start the VM, install the package and run its tests.
## @param $@ The .deb files and the source tree, as autopkgtest takes them.
run_tests() {
    autopkgtest "$@" "${apt_options[@]}" \
        --setup-commands="echo '$hosts' >> /etc/hosts; apt-get update" \
        -- qemu --cpus 2 --qemu-options "$qemu_options" "$vm/disk.qcow2"
}

## @brief Delete the disk image, even after a failure.
delete_vm() {
    rm -r "$vm"
}

## @brief Add a systemd unit to the VM from qemu's command line, its disk
##        unchanged.
## @param $1 The systemd credential that carries the unit.
## @param $@ The lines of the unit.
add_unit() {
    local name=$1
    shift
    qemu_options+=" -smbios type=11,value=io.systemd.credential.binary:$name=$(printf '%s\n' "$@" | base64 -w0)"
}

if [ ! -c /dev/kvm ]; then
    echo "no /dev/kvm: add --device /dev/kvm to the container's options" >&2
    exit 1
fi

qemu_options=
apt_options=()
hosts=
vm=$(mktemp -d)
trap delete_vm EXIT

download_disk
unlock_disk
give_apt_sources
run_tests "$@"
