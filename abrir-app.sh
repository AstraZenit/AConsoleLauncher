#!/usr/bin/env bash
# Abre Universe en el perfil de desarrollo (.dev) desde la carpeta del proyecto.
# Uso: ./abrir-app.sh [argumentos de universe-ui, por ejemplo --fake --windowed]
set -euo pipefail
root="$(dirname "$(readlink -f "$0")")"
cd "$root"
export PATH="$HOME/.local/bin:$PATH"
export NP_RUNTIME=bwrap
export CARGO_NET_OFFLINE=true
# Nix Qt talks EGL through Nix's libglvnd: point it at the host's Mesa drivers.
if [ -f /usr/lib/libEGL_mesa.so.0 ]; then
    egl_json="$root/.dev/egl_mesa.json"
    egl_libs="$root/.dev/egl-libs"
    mkdir -p .dev
    printf '{\n  "file_format_version": "1.0.0",\n  "ICD": { "library_path": "/usr/lib/libEGL_mesa.so.0" }\n}\n' > "$egl_json"
    rm -rf "$egl_libs"
    mkdir -p "$egl_libs"
    while IFS= read -r line; do
        case "$line" in
            *"=> /"*) lib="${line#*=> }"; lib="${lib%% *}" ;;
            /*) lib="${line%% *}" ;;
            *) continue ;;
        esac
        [ -f "$lib" ] || continue
        name="${lib##*/}"
        case "$name" in
            libc.so.*|libm.so.*|libdl.so.*|libpthread.so.*|librt.so.*|libgcc_s.so.*|libstdc++.so.*|ld-linux*) continue ;;
        esac
        ln -sfn "$lib" "$egl_libs/$name"
    done < <(ldd /usr/lib/libEGL_mesa.so.0 2>/dev/null)
    export LIBGL_DRIVERS_PATH="${LIBGL_DRIVERS_PATH:-/usr/lib/dri}"
    export __EGL_VENDOR_LIBRARY_FILENAMES="${__EGL_VENDOR_LIBRARY_FILENAMES:-$egl_json}"
    export LD_LIBRARY_PATH="${LD_LIBRARY_PATH:+$LD_LIBRARY_PATH:}$egl_libs"
fi
if [ -f /usr/share/vulkan/icd.d/radeon_icd.json ]; then
    export VK_ICD_FILENAMES="${VK_ICD_FILENAMES:-/usr/share/vulkan/icd.d/radeon_icd.json}"
fi
mkdir -p .dev/state
if [ ! -f .dev/state/ui-memory.json ]; then
    printf '{"windowMode":"windowed","resolution":"1920x1080"}\n' > .dev/state/ui-memory.json
fi
exec just ui "$@"
