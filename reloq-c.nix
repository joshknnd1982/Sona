# reloq-c.nix: ReLoq C, a speech synthesizer in the manner of Eloquence, in sixteen
# language variants, by Karl Eick and the ReLoq C contributors, with changes by
# joshknnd1982 (Sona Manager: "ReLoq C"; sona add reloq-c). Its own code is
# under GPL 3 or later. It also contains code and data that come from the
# original engine by way of OpenEVV, which that license does not cover; its
# NOTICE says so.
#
# The recipe is package.nix in its own repository, one exact commit of it
# (program-versions.json). It checks the engine as it is built: the module
# must load, say a sentence with every voice, obey every setting and stop at
# once. reloq-c-module.nix gives the voice to everybody on the computer.

{ lib, callPackage, buildEnv, fetchFromGitHub
, sonaVersions ? import ./program-versions.nix lib }:

let
  own = callPackage "${fetchFromGitHub {
    owner = "sona-linux";
    repo = "Reloq-C";
    inherit (sonaVersions.reloq-c) rev hash;
  }}/package.nix" { };
in
# Without the command and the menu entry that set a voice up for one person.
buildEnv {
  name = "sona-reloq-c-${sonaVersions.reloq-c.version}";
  paths = [ own ];
  pathsToLink = [ "/bin" "/etc" "/lib" "/libexec" "/share/doc" ];
  postBuild = "rm -f $out/bin/*-voice-setup $out/bin/*-linda-setup";
  inherit (own) meta;
  passthru = { inherit own; };
}
