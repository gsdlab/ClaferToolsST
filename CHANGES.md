# Release 0.7.1, Unreleased

* For Clafer 0.7.1.

* The solver is called by its project name, [Choco-solver](https://choco-solver.org/), instead of "Choco", in the menus and the README.

* README: update the list of contributors.

# Release 0.7.0, Dec 31, 2026

* For Clafer 0.7.0.

# Release 0.6.1, Dec 22, 2026

* Run the existing Alloy instance command and keybinding through Java clafersg, without requiring claferIG. Test static and temporal Alloy sessions through the Terminus command on Linux, Windows and Apple Silicon.

* Compile and validate with the Java compiler (`claferc`) by default, with explicit legacy compiler selection. Default outputs are Alloy, explicit Clafer and HTML; instance generation reads the source model directly.
* Prefer the `claferc` and `clafersg` launchers within each tools folder to preserve their Java options and native solver setup, with a jar fallback. Run Windows batch launchers through cmd with quoted paths and arguments, for compilation and in Terminus. Validation locates its tools beside the selected compiler.
* Preserve custom compiler arguments and document migration of JavaScript-export settings. Failed builds without source diagnostics now report failure in the status bar.
* Show Java source diagnostics in the model and output-panel links, including imported files, while retaining legacy diagnostic parsing.
