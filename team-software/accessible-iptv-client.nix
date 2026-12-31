# Accessible IPTV Client (github.com/serrebidev/Accessible-IPTV-Client-Rust): the recipe is the package.nix in its own repository.
{ callPackage, src }:
callPackage "${src}/package.nix" { }
