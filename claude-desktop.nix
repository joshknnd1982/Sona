# claude-desktop.nix: Claude Desktop, Anthropic's own app for Claude, with
# Chat and Claude Code in a window. Anthropic makes it for Ubuntu and Debian
# only (a beta, code.claude.com/docs/en/desktop-linux). This takes that
# official package and makes it run on NixOS.
#
# Nobody gets it unless they add it (sona-tools/catalog.json, "optional").
# From December 4 to 6, 2026 every Sona computer had it. It was taken out,
# because with a screen reader it was unstable and buggy at that time. Claude
# Chat and the Claude Code Window (sona-tools/sona-claude) are made for
# screen readers, and stay what Sona installs.
#
# The recipe comes from claude-desktop-debian, the community's project that
# packs the same app for other kinds of Linux (nix/claude-desktop.nix there,
# https://github.com/aaddrick/claude-desktop-debian), under the MIT License:
# Copyright (c) 2024 Claude Desktop Linux Maintainers, portions Copyright (c)
# 2019 k3d3. Its full text is in LICENSE-MIT there. Sona's own part is how the
# app is started (makeWrapper, below).
#
# The app doesn't update itself on Linux. The daily version refresh moves it
# (program-versions.json; newest_in_list in tools/refresh-programs.py).
{
  lib,
  stdenv,
  fetchurl,
  dpkg,               # unpacks the .deb file
  autoPatchelfHook,   # points the programs at NixOS's copies of the libraries they need
  addDriverRunpath,   # where NixOS keeps the graphics driver
  makeWrapper,
  asar,               # opens and closes the archive with the app's own code
  sonaVersions,
  alsa-lib,
  at-spi2-atk,
  at-spi2-core,
  bash,
  cairo,
  cups,
  dbus,
  expat,
  glib,
  gtk3,
  libayatana-appindicator,
  libcap_ng,
  libgbm,
  libGL,
  libnotify,
  libpulseaudio,
  libseccomp,
  libsecret,
  libuuid,
  libx11,
  libxcb,
  libxcomposite,
  libxdamage,
  libxext,
  libxfixes,
  libxkbcommon,
  libxrandr,
  libxtst,
  nspr,
  nss,
  pango,
  pciutils,
  pipewire,
  procps,
  systemd,
  wayland,
}:

let
  inherit (sonaVersions.claude-desktop) version hash;

  # The app starts these by their fixed places on Ubuntu, which NixOS does
  # not have. Each is replaced in the app's code by where NixOS has it.
  helpers = {
    "/usr/bin/secret-tool" = "${libsecret}/bin/secret-tool";
    "/usr/bin/busctl" = "${systemd}/bin/busctl";
    "/bin/ps" = "${procps}/bin/ps";
    "/usr/bin/pgrep" = "${procps}/bin/pgrep";
    "/bin/bash" = "${bash}/bin/bash";
  };
  # When a new version no longer has one of them, or writes it another way,
  # the build stops here, and does not leave a helper that can't start.
  replaceHelper = there: here: ''
    files=$(grep -rlF --include='*.js' '"${there}"' "$work/app" || true)
    if [[ -z $files ]]; then
      echo "claude-desktop: the app does not name ${there} any more" >&2
      exit 1
    fi
    for f in $files; do
      substituteInPlace "$f" --replace-fail '"${there}"' '"${here}"'
      changed+=("$f")
    done
    if grep -rqE "[\"'\`]${there}[\"'\`]" "$work/app"; then
      echo "claude-desktop: ${there} is still named in the app" >&2
      exit 1
    fi
  '';
in
stdenv.mkDerivation {
  pname = "claude-desktop";
  inherit version;

  src = fetchurl {
    url = "https://downloads.claude.ai/claude-desktop/apt/stable/pool/main/c/claude-desktop/claude-desktop_${version}_amd64.deb";
    inherit hash;
  };

  nativeBuildInputs = [ dpkg autoPatchelfHook makeWrapper asar ];
  buildInputs = [
    alsa-lib at-spi2-atk at-spi2-core cairo cups dbus expat glib gtk3
    libcap_ng libgbm libseccomp libxkbcommon nspr nss pango pipewire
    stdenv.cc.cc.lib systemd
    libx11 libxcb libxcomposite libxdamage libxext libxfixes libxrandr
  ];
  # Libraries the app only looks for once it is running.
  runtimeDependencies = map lib.getLib [
    libGL libayatana-appindicator libnotify libpulseaudio libsecret libuuid
    libxtst pciutils pipewire systemd wayland
  ];
  # The graphics libraries inside the app look for the driver themselves.
  appendRunpaths = [ "${lib.getLib libGL}/lib" "${addDriverRunpath.driverLink}/lib" ];
  preFixup = ''
    addAutoPatchelfSearchPath "$out/lib/claude-desktop"
  '';

  # Not "dpkg-deb -x": chrome-sandbox is marked to run as root, which isn't
  # allowed in a build. The app doesn't need it: its sandbox works without it
  # on NixOS, and stays on.
  unpackPhase = ''
    runHook preUnpack
    dpkg-deb --fsys-tarfile "$src" | tar -x --no-same-owner --no-same-permissions
    runHook postUnpack
  '';
  dontConfigure = true;
  dontBuild = true;
  dontStrip = true;

  # How the app is started:
  #   --force-renderer-accessibility  what is in its window is there for the
  #     screen reader from the first moment, and not only once it asked, as
  #     with Google Chrome (readable-programs.nix).
  #   --password-store  the sign-in is kept in the desktop's keyring. The app
  #     goes by the desktop's name, and does not know "Sona": it then said at
  #     every start that it can't keep the sign-in, with the keyring there.
  #     On KDE it finds KDE's own by itself.
  #   VK_ADD_DRIVER_FILES  where NixOS keeps the graphics driver for Vulkan.
  installPhase = ''
    runHook preInstall
    mkdir -p $out/share
    cp -a usr/lib $out/
    cp -a usr/share/applications usr/share/icons $out/share/
    makeWrapper $out/lib/claude-desktop/claude-desktop $out/bin/claude-desktop \
      --prefix VK_ADD_DRIVER_FILES : "${addDriverRunpath.driverLink}/share/vulkan/icd.d" \
      --run 'case ''${XDG_CURRENT_DESKTOP-} in *KDE*) ;; *) set -- --password-store=gnome-libsecret "$@" ;; esac' \
      --add-flags --force-renderer-accessibility
    runHook postInstall
  '';

  # The app's code is in one archive (app.asar), with some files beside it
  # (app.asar.unpacked). It is opened, changed and closed again, and the
  # files beside it must come out as they were. V8's ready-made form of each
  # changed file is left out: with it, the old code would run.
  postInstall = ''
    resources=$out/lib/claude-desktop/resources
    work=$(mktemp -d)
    changed=()
    asar extract "$resources/app.asar" "$work/app"

    ${lib.concatStrings (lib.mapAttrsToList replaceHelper helpers)}
    # "Open at login" writes a startup entry with the place of the program
    # itself. That goes past the starter below, and leads nowhere after an
    # update. With the name of the command, it stays right.
    f=$(grep -rlE --include='*.js' 'Exec=\$\{[A-Za-z_$][A-Za-z0-9_$]*\(process\.execPath\)\} --startup' "$work/app" || true)
    if [[ ! -f $f ]]; then
      echo "claude-desktop: the app writes its startup entry another way now" >&2
      exit 1
    fi
    sed -i -E 's/Exec=\$\{[A-Za-z_$][A-Za-z0-9_$]*\(process\.execPath\)\} --startup/Exec=claude-desktop --startup/' "$f"
    grep -qF 'Exec=claude-desktop --startup' "$f"
    changed+=("$f")

    for f in "''${changed[@]}"; do
      rm -f "$work/app/compile-cache/$(basename "$f")".*.jsc
    done

    (cd "$resources/app.asar.unpacked" && find . -type f | sort) > "$work/beside"
    beside="{$(sed "s|^\./|$work/app/|" "$work/beside" | paste -sd,)}"
    mkdir "$work/out"
    asar pack "$work/app" "$work/out/app.asar" --unpack "$beside"

    diff -r "$resources/app.asar.unpacked" "$work/out/app.asar.unpacked"
    asar list --is-pack "$work/out/app.asar" \
      | sed -n 's|^unpack *: /|./|p' | sort | diff "$work/beside" -
    while read -r f; do
      chmod --reference="$resources/app.asar.unpacked/$f" "$work/out/app.asar.unpacked/$f"
    done < "$work/beside"

    rm -r "$resources/app.asar" "$resources/app.asar.unpacked"
    mv "$work/out/app.asar" "$work/out/app.asar.unpacked" "$resources/"
    rm -r "$work"
  '';

  meta = {
    description = "Claude Desktop, Anthropic's app for Claude, with Chat and Claude Code";
    homepage = "https://claude.ai";
    license = lib.licenses.unfree;
    sourceProvenance = [ lib.sourceTypes.binaryNativeCode ];
    platforms = [ "x86_64-linux" ];
    mainProgram = "claude-desktop";
  };
}
