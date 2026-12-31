# nfl-football-4.nix: NFL Football 4, an audio football game by Josh Kennedy,
# inspired by Jim Kitchen's game of that name (Sona Manager: All Software,
# Games; sona add nfl-football-4). It speaks through Speech Dispatcher.
#
# The recipe is package.nix in its own repository, one exact commit of it
# (program-versions.json). The game's code is under the MIT license. Jim
# Kitchen's 26 original sound files are in it too, and no license covers
# them: SOUNDS_NOTICE.txt there says where they come from. So the package is
# marked as not free, and it never goes into Sona's store of ready-built
# parts (ready-built.py, NEVER).

{ lib, callPackage, fetchFromGitHub
, sonaVersions ? import ./program-versions.nix lib }:

callPackage "${fetchFromGitHub {
  owner = "sona-linux";
  repo = "nfl-football-4-audio-game";
  inherit (sonaVersions.nfl-football-4) rev hash;
}}/package.nix" { }
