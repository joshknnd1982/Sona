# klattara-module.nix: Klattara on a Sona computer, when added in Sona Manager
# (sona add klattara). It comes from klattara.nix and is a Speech Dispatcher
# engine: for Linda's Speech Dispatcher choice, Orca, Fenrir and Sona Manager's
# Speech category. Try it in a terminal: spd-say -o klattara "Hello."

{ config, lib, pkgs, ... }:

let
  enabled = config.sona.programs.klattara.enable;
  voice = pkgs.callPackage ./klattara.nix { };
in
{
  config = lib.mkIf enabled {
    environment.systemPackages = [ voice ];
    services.speechd.config = lib.mkAfter ''
      AddModule "klattara" "${voice}/libexec/speech-dispatcher-modules/sd_klattara" "klattara.conf"
    '';
    environment.etc."speech-dispatcher/modules/klattara.conf".source =
      "${voice}/etc/speech-dispatcher/modules/klattara.conf";
  };
}
