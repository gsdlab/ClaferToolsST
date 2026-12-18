Clafer Tools
============

v0.6.1

Integration of the [Clafer compiler and instance generators](https://www.clafer.org) into [Sublime Text 4](https://www.sublimetext.com/).

Contributors
------------

* [Michał Antkiewicz](https://github.com/mantkiew), Main developer.

Features and Usage
------------------

In a Clafer model (`.cfr`):

* Syntax highlighting of keywords, operators, comments, strings and numbers, compiler directives
  (`//# OPTIONS` on the first line, `//# FRAGMENT`, `//# GRAPH`, `//# STATS`, `//# SUMMARY`),
  and embedded Alloy and JavaScript (`[alloy| … |]`, `[choco| … |]`).
* Compilation `ctrl+b` (`Tools > Build`): the compiler's errors are shown in the model, at their position,
  and its output in a panel. An error in a file that the model imports (`--import`, Clafer 0.5.4) is shown at the start
  of the model, with the file and the position in it, and in that file if it is open; double-click the error's underlined
  position in the panel, or press `F4`, to open the file at the error. The variant `Validate` (`ctrl+shift+b`) also validates the generated outputs
  with the bundled Alloy validator (and native validation for explicit output).
* Instance generation in a [Terminus](https://packagecontrol.io/packages/Terminus) tab:
  * Alloy-based instance generator (clafersg --backend alloy) `ctrl+i, g, a`
  * Choco-based instance generator (clafersg) `ctrl+i, g, c`
* The Command Palette has the same commands under `Clafer:`.

Installation
------------

1. Install [Sublime Text 4](https://www.sublimetext.com/download).
2. In Sublime Text, install the packages `Clafer Tools` and `Terminus` with Package Control:
   `Tools > Command Palette > Package Control: Install Package`.
3. Install Java 21 or later and add `java` to `PATH`. Use a Java 0.6.1 candidate built from
   [the Java tools](https://github.com/gsdlab/chocosolver) with `claferc.jar` and `clafersg.jar`
   together in a folder. [Java release packaging](https://github.com/gsdlab/chocosolver/pull/127)
   also supplies `alloy6.2.0.jar`, required to validate Alloy output. The historical binary
   distributions may contain only the Haskell compiler; select it explicitly as described below.
4. Either add that folder to `PATH`, or set `tools_path` to it in
   `Preferences > Package Settings > Clafer Tools > Settings`.

Settings
--------

* `tools_path`: the folder containing `claferc.jar`, `clafersg.jar` and `alloy6.2.0.jar`.
  Empty (the default): search `PATH`. Within each folder, prefer the `claferc` and `clafersg` launchers
  (`claferc.cmd` and `clafersg.cmd` on Windows), falling back to their jars when a launcher is absent.
  An earlier folder takes precedence over a later one.
* `compiler`: `claferc` (the default) for Java, or `clafer` for legacy Haskell.
  A missing Java compiler is reported; it does not select Haskell automatically.
* `clafer_args`: the arguments of the selected compiler; the model is added at the end.
  Default: `["-m", "alloy", "-m", "clafer", "-m", "html", "--self-contained"]`.
  Validate adds `--validate` and `--tooldir` using the selected compiler's directory.

Migration from older settings
-----------------------------

Existing user settings override package defaults. Remove `"-m", "choco"` from custom
`clafer_args` when switching to Java. The Choco instance command already reads `.cfr`
directly; it needs no generated `.js`. Existing `.js` models remain supported by
`clafersg`. Other custom compiler arguments are passed through unchanged.

For a workflow that still requires JavaScript export or an older installation, select
Haskell explicitly in the package's user settings:

```json
{
    "compiler": "clafer",
    "clafer_args": ["-m", "alloy", "-m", "choco", "-m", "html", "--self-contained"]
}
```

Keep that compiler separately installed and set `tools_path` to its bundle when needed.
The **Alloy instance command** runs `clafersg --backend alloy --repl` and no longer
requires `claferIG`. It requires Clafer Tools 0.6.1 with static Alloy and solver
compiler-option support. Compilation and both instance commands prefer the tools' launchers, preserving their Java options
and native solver setup, and use the jar only as a fallback.


Development
-----------

`syntax_test_clafer.cfr` tests the syntax: open it and run `Tools > Build With… > Syntax Tests`.

`python -m unittest discover -s tests -v` checks command selection, path precedence,
legacy settings, validation arguments and source-based instance generation. Set
`CLAFER_TEST_BUNDLE` to an unpacked Java release bundle (`clafer-tools-<version>/` of
`clafer-tools-java-<version>.tar.gz` or `.zip`, with `claferc.jar`, `clafersg.jar`,
`clafersg`, `clafersg.cmd` and `alloy6.2.0.jar`) to also compile and validate an imported model, check its diagnostics,
and run static and temporal Alloy sessions through both the launcher and jar fallback. The Sublime UI and Terminus dispatch
are stubbed; the captured command runs the real Java compiler, solver and validator.
CI runs the tests on Linux, Windows and Apple Silicon without the bundle. The integration
check with the bundle runs in the integration CI of the `clafer-tools` repository, with the
Java tools at the revision its submodule pointers name.
