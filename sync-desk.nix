# sync-desk.nix: Sync Desk, Sona's own window for the Dropbox sync program
# (sync-desk/sync-desk). Dropbox's program has no window on Linux, only a
# tray icon. Whoever adds Dropbox with Sona Manager gets this too.
#
# Dropbox itself is not free software. It is downloaded from Dropbox when it
# first starts, and nothing of it is in Sona.

{ config, lib, pkgs, ... }:

lib.mkIf (builtins.elem "dropbox" config.sona.apps) {
  environment.systemPackages = [ (pkgs.callPackage ./sync-desk/package.nix { }) ];
}
