#!/bin/sh
# FullNight online installer for OpenATV. Run as root.
set -eu

case "${1:-}" in
    fhd|FHD) variant=fhd; skin=PLi-FullNight-FHD-stein17-Mod ;;
    wqhd|WQHD) variant=wqhd; skin=PLi-FullNight-WQHD-stein17-Mod ;;
    *) echo "Usage: sh install-fullnight.sh fhd|wqhd" >&2; exit 2 ;;
esac
[ "$(id -u)" = 0 ] || { echo "Please run as root." >&2; exit 1; }
for cmd in wget opkg sha256sum mktemp; do
    command -v "$cmd" >/dev/null 2>&1 || { echo "Missing command: $cmd" >&2; exit 1; }
done
base="https://github.com/stein17/Skins-for-openATV/releases/download/fullnight-current"
work="$(mktemp -d /tmp/fullnight.XXXXXX)"
trap 'rm -rf "$work"' EXIT
trap 'exit 1' HUP INT TERM
file="fullnight-$variant.ipk"
echo "Downloading $skin ..."
wget -O "$work/$file" "$base/$file"
wget -O "$work/SHA256SUMS.txt" "$base/SHA256SUMS.txt"
(
    cd "$work"
    grep "  $file\$" SHA256SUMS.txt > checksum.txt
    sha256sum -c checksum.txt
)

# Keep an additional copy of the user's generated XML files before opkg runs.
src="/usr/share/enigma2/$skin"
if [ -d "$src" ]; then
    backup="/etc/enigma2/fullnight-backups/$skin/$(date +%Y%m%d-%H%M%S)-$$"
    mkdir -p "$backup"
    for xml in active_skinparts.xml theme.xml progress_theme.xml; do
        [ ! -f "$src/$xml" ] || cp -p "$src/$xml" "$backup/"
    done
    echo "Settings backup: $backup"
fi
echo "Installing $skin ..."
opkg install "$work/$file"
echo "Installed package:"
opkg list-installed | grep "^enigma2-plugin-skins-plifullnight$variant-stein17-mod " || true
echo "Done. Select the skin if needed and restart the GUI manually."
