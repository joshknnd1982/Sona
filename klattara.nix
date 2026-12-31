# klattara.nix: Klattara, a formant speech synthesizer for American English with five
# voices, by RetroBunn, with changes by joshknnd1982 (Sona Manager: "Klattara";
# sona add klattara). It is written in Rust and under the MIT license.
#
# The recipe is package.nix in its own repository, one exact commit of it
# (program-versions.json). It checks the engine as it is built: the module
# must load, say a sentence with every voice, obey every setting and stop at
# once. klattara-module.nix gives the voice to everybody on the computer.

{ lib, callPackage, buildEnv, fetchFromGitHub
, sonaVersions ? import ./program-versions.nix lib }:

let
  own = callPackage "${fetchFromGitHub {
    owner = "sona-linux";
    repo = "Klattara";
    inherit (sonaVersions.klattara) rev hash;
  }}/package.nix" { };
in
# Without the command and the menu entry that set a voice up for one person.
buildEnv {
  name = "sona-klattara-${sonaVersions.klattara.version}";
  paths = [ own ];
  pathsToLink = [ "/bin" "/etc" "/lib" "/libexec" "/share/doc" ];
  postBuild = "rm -f $out/bin/*-voice-setup $out/bin/*-linda-setup";
  inherit (own) meta;
  passthru = { inherit own; };
}
