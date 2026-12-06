{ pkgs ? import <nixpkgs> {} }:

pkgs.mkShell {
	buildInputs = [
		pkgs.python314
		pkgs.geckodriver
		pkgs.python314Packages.selenium
		pkgs.python314Packages.rich
		pkgs.selenium-manager
		
	];

	shellHook = ''
	# alias run=""

	clear
	 '';
}
