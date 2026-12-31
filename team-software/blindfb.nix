# BlindFB (github.com/serrebidev/BlindFB): the recipe is the package.nix in its own repository.
{ callPackage, src }:
callPackage "${src}/package.nix" { }
