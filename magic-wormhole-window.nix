# magic-wormhole-window.nix: "Magic Wormhole", a window for sending and
# receiving files with magic-wormhole, by Storm Dragon of Stormux. It is
# for everyone, whatever their desktop.
#
# magic-wormhole-window/wormhole.py is the scripts/wormhole.py of I38
# (https://git.stormux.org/storm/I38, GPL 3 or later), unchanged, from
# commit a5bf9c670b7660539870fcb202aef505911ca323 of December 29, 2026.
# Sona has no more of I38 than this file, and does not follow newer ones:
# it is Sona's own to look after now.
#
# Send picks a file and shows the wormhole code to give the other person;
# Receive asks for their code and saves the file in ~/Downloads (the
# Settings tab changes the folder). It runs the wormhole
# command (magic-wormhole, in sona.nix) to do the work.

{ lib, stdenvNoCC, makeWrapper, python3, gtk3, pango, gdk-pixbuf
, at-spi2-core, harfbuzz, glib, gobject-introspection, magic-wormhole }:

let
  python = python3.withPackages (p: [ p.pygobject3 ]);
  typelibs = lib.makeSearchPath "lib/girepository-1.0" (map lib.getLib [
    gtk3 pango gdk-pixbuf at-spi2-core harfbuzz glib gobject-introspection
  ]);
in
stdenvNoCC.mkDerivation {
  pname = "magic-wormhole-window";
  version = "2026-12-29";

  dontUnpack = true;
  nativeBuildInputs = [ makeWrapper ];

  installPhase = ''
    runHook preInstall
    install -Dm755 ${./magic-wormhole-window/wormhole.py} $out/libexec/magic-wormhole-window/wormhole.py
    makeWrapper ${python}/bin/python3 $out/bin/magic-wormhole-window \
      --add-flags $out/libexec/magic-wormhole-window/wormhole.py \
      --prefix GI_TYPELIB_PATH : ${typelibs} \
      --prefix PATH : ${lib.makeBinPath [ magic-wormhole ]}
    install -Dm644 /dev/stdin $out/share/applications/magic-wormhole-window.desktop <<'EOF'
    [Desktop Entry]
    Type=Application
    Name=Magic Wormhole
    Comment=Send a file to someone, or receive one, with a short code (by Storm Dragon)
    Exec=magic-wormhole-window
    Icon=document-send
    Terminal=false
    Categories=Network;FileTransfer;
    Keywords=wormhole;send;receive;share;file;transfer;
    EOF
    runHook postInstall
  '';

  meta = {
    description = "Storm Dragon's window for magic-wormhole, from I38";
    homepage = "https://git.stormux.org/storm/I38";
    license = lib.licenses.gpl3Plus;
    mainProgram = "magic-wormhole-window";
  };
}
