# reloq-c-module.nix: ReLoq C on a Sona computer, when added in Sona Manager
# (sona add reloq-c). It comes from reloq-c.nix and is a Speech Dispatcher
# engine: for Linda's Speech Dispatcher choice, Orca, Fenrir and Sona Manager's
# Speech category. Try it in a terminal: spd-say -o reloq "Hello."

{ config, lib, pkgs, ... }:

let
  enabled = config.sona.programs.reloq-c.enable;
  voice = pkgs.callPackage ./reloq-c.nix { };
in
{
  config = lib.mkIf enabled {
    environment.systemPackages = [ voice ];
    services.speechd.config = lib.mkAfter ''
      AddModule "reloq" "${voice}/libexec/speech-dispatcher-modules/sd_reloq" "reloq.conf"
    '';
    environment.etc."speech-dispatcher/modules/reloq.conf".source =
      "${voice}/etc/speech-dispatcher/modules/reloq.conf";
  };
}
