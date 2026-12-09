#!/bin/bash
# The clean Windows machine for 0.1's test: Windows 11 Home from Microsoft's ordinary ISO, in VirtualBox.
# 4 cores, 8 GB of memory, a 64 GB disk, EFI with Secure Boot and TPM 2.0 (Windows 11 needs them), NAT only.
# Unattended setup with a local account: no product key, no activation, no Microsoft account.
# The only shared folder is read-only and holds only the Alankar installer.
# Usage: make_vm.sh ISO_PATH PASSWORD_FILE   (the password file stays in build/, which git ignores)
set -u
V="/c/Program Files/Oracle/VirtualBox/VBoxManage.exe"
ISO="$1"; PASSWORD_FILE="$2"
NAME=alankar-clean-win11
BASE="$(cygpath -wa /c/dev/alankar/build/clean-machine/vm)"
SHARE="$(cygpath -wa /c/dev/alankar/build/clean-machine/share)"
mkdir -p /c/dev/alankar/build/clean-machine/vm /c/dev/alankar/build/clean-machine/share
"$V" createvm --name "$NAME" --ostype Windows11_64 --basefolder "$BASE" --register || exit 2
"$V" modifyvm "$NAME" --cpus 4 --memory 8192 --vram 128 --graphicscontroller vboxsvga --firmware efi \
    --tpm-type 2.0 --nic1 nat --audio-enabled off --usb-ohci off --clipboard-mode disabled --drag-and-drop disabled || exit 2
DISK="$BASE\\$NAME\\$NAME.vdi"
"$V" createmedium disk --filename "$DISK" --size 65536 --format VDI || exit 2
"$V" storagectl "$NAME" --name SATA --add sata --controller IntelAhci --portcount 2 || exit 2
"$V" storageattach "$NAME" --storagectl SATA --port 0 --device 0 --type hdd --medium "$DISK" || exit 2
"$V" sharedfolder add "$NAME" --name alankar-installer --hostpath "$SHARE" --readonly --automount || exit 2
"$V" unattended install "$NAME" --iso="$ISO" --image-index=1 --user=tester --full-user-name="Alankar Tester" \
    --password-file="$PASSWORD_FILE" --locale=en_US --country=US --time-zone=UTC --hostname=alankar-clean.local \
    --install-additions --start-vm=headless || exit 2
"$V" showvminfo "$NAME" --machinereadable | grep -E '^(cpus|memory|firmware|tpm_type|nic1|SharedFolder|secure)'
