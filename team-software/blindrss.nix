# BlindRSS (github.com/serrebidev/BlindRSS-Rust): the recipe is the package.nix in its own repository.
{ callPackage, src }:
callPackage "${src}/package.nix" { }
