# Fenrir Voice (github.com/joshknnd1982/fenrir-voice): the recipe is the package.nix in its own repository.
{ callPackage, src }:
callPackage "${src}/package.nix" { }
