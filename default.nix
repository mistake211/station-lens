{ pkgs ? import <nixpkgs> {} }:
let
  files = pkgs.runCommand "station-lens-files" {} ''
    mkdir -p $out
    cp ${./app.mjs} $out/app.mjs
    cp ${./market.mjs} $out/market.mjs
    cp ${./contracts.mjs} $out/contracts.mjs
    cp ${./throttle.mjs} $out/throttle.mjs
    cp ${./account.mjs} $out/account.mjs
    cp ${./desktop.py} $out/desktop.py
    cp ${./worker.mjs} $out/worker.mjs
    cp ${./plan.mjs} $out/plan.mjs
  '';
  launcher = pkgs.writeShellApplication {
    name = "station-lens";
    runtimeInputs = [ pkgs.nodejs pkgs.xdg-utils (pkgs.python3.withPackages (ps: [ ps.pyqt6 ])) ];
    text = "exec node ${files}/app.mjs";
  };
  desktop = pkgs.makeDesktopItem {
    name = "station-lens";
    desktopName = "Station Lens";
    exec = "station-lens";
    icon = "utilities-system-monitor";
    categories = [ "Utility" ];
  };
in pkgs.symlinkJoin {
  name = "station-lens";
  paths = [ launcher desktop ];
  meta.mainProgram = "station-lens";
}
