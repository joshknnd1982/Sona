{ lib, stdenvNoCC, makeWrapper, python3, gtk3, pango, gdk-pixbuf, at-spi2-core
, harfbuzz, glib, gobject-introspection, dropbox, writeScript
, # The program that syncs. NixOS's start script runs "pkill dropbox" when it
  # installs, which stops every Dropbox of this person, also one of a test
  # with a home folder of its own. This one stops only the one in this home.
  syncProgram ? "${dropbox.override {
    writeScript = name: text:
      assert lib.hasInfix "pkill dropbox || true" text;
      writeScript name (lib.replaceStrings [ "pkill dropbox || true" ] [ ''
        old=$(cat "$HOME/.dropbox/dropbox.pid" 2>/dev/null || true)
        if [ -n "$old" ] && [ "$(cat "/proc/$old/comm" 2>/dev/null)" = dropbox ]; then
            kill "$old" || true
        fi'' ] text);
  }}/bin/dropbox" }:

let
  python = python3.withPackages (p: [ p.pygobject3 ]);
  typelibs = lib.makeSearchPath "lib/girepository-1.0" (map lib.getLib [
    gtk3 pango gdk-pixbuf at-spi2-core harfbuzz glib gobject-introspection
  ]);
in
stdenvNoCC.mkDerivation {
  pname = "sync-desk";
  version = "1.0";
  dontUnpack = true;
  nativeBuildInputs = [ makeWrapper ];
  installPhase = ''
    runHook preInstall
    install -Dm755 ${./sync-desk} $out/libexec/sync-desk
    makeWrapper ${python}/bin/python3 $out/bin/sync-desk \
      --add-flags $out/libexec/sync-desk \
      --set-default SYNC_DESK_DROPBOX ${syncProgram} \
      --prefix GI_TYPELIB_PATH : ${typelibs}
    install -Dm644 /dev/stdin $out/share/applications/org.sona.SyncDesk.desktop <<'EOF'
    [Desktop Entry]
    Type=Application
    Name=Sync Desk
    Comment=Sign in, sync, and choose folders for your Dropbox account
    Exec=sync-desk
    Icon=folder-remote
    Terminal=false
    Categories=Network;FileTransfer;
    Keywords=dropbox;sync;cloud;files;
    EOF
    runHook postInstall
  '';
  meta = {
    description = "Sona's window for the Dropbox sync program";
    license = lib.licenses.gpl3Plus;
    mainProgram = "sync-desk";
  };
}
