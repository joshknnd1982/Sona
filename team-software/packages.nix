# Optional Linux apps from the team repositories. Fetch the pinned sources
# only when the user installs an app.
#
# A program contributed by pull request (CONTRIBUTING.txt) needs no line
# here: its entry in catalog.json and its recipe, team-software/ID.nix,
# are enough. The recipe is called like a nixpkgs package (callPackage),
# and may also ask for:
#   app   its entry in catalog.json
#   src   its source, fetched from repo at rev and checked against hash
#
# pins: newer versions (rev, hash, version) for some entries, from daily app
# updates (sona.appCatalogPins, app-pins.nix).
{ pkgs, pins ? { } }:

let
  inherit (pkgs) lib;
  catalog = lib.mapAttrs (id: app: app // (pins.${id} or { }))
    (builtins.fromJSON (builtins.readFile ./catalog.json));
  srcFor = app: pkgs.fetchzip {
    url = "https://codeload.github.com/${app.repo}/tar.gz/${app.rev}";
    extension = "tar.gz";
    inherit (app) hash;
  };

  # Programs with a recipe file of their own and no line below.
  contributed = explicit: lib.mapAttrs (id: app:
    let
      recipe = ./. + "/${id}.nix";
      f = import recipe;
    in
    pkgs.callPackage recipe (builtins.intersectAttrs (lib.functionArgs f) {
      inherit app;
      src = srcFor app;
    })
  ) (lib.filterAttrs (id: _: !(explicit ? ${id}) && builtins.pathExists (./. + "/${id}.nix")) catalog);
  withContributed = explicit: explicit // contributed explicit;
in
withContributed {
  orca-bridge = pkgs.stdenvNoCC.mkDerivation {
    pname = "orca-bridge";
    inherit (catalog.orca-bridge) version;
    src = srcFor catalog.orca-bridge;
    nativeBuildInputs = [ pkgs.python3 pkgs.unzip ];
    dontBuild = true;
    installPhase = ''
      bash build-orca-ext.sh . "$TMPDIR/remote.orca-ext"
      mkdir -p "$out/share/orca-bridge"
      unzip "$TMPDIR/remote.orca-ext" -d "$out/share/orca-bridge/remote"
    '';
    meta.license = lib.licenses.lgpl21Plus;
  };
  freight-fate = pkgs.callPackage ./freight-fate.nix { };
  fun-with-language = pkgs.callPackage ./fun-with-language.nix {
    src = srcFor catalog.fun-with-language;
    inherit (catalog.fun-with-language) version;
  };
  accessible-waydroid = import ./virtual-machines/waydroid.nix {
    inherit pkgs;
    app = catalog.accessible-waydroid;
  };
  vmctl = import ./virtual-machines/vmctl.nix {
    inherit pkgs;
    app = catalog.vmctl;
    src = srcFor catalog.vmctl;
  };
}
