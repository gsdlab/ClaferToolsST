Clafer Tools for Sublime Text 4
===============================

Thank you for installing Clafer Tools.

To finish the installation:

1. Install Java 21 or later and add `java` to `PATH`. Place the Java Clafer tools
   (`claferc.jar`, `clafersg.jar`, and `alloy6.2.0.jar` for Alloy validation) together
   in a folder. Alloy instances require Clafer Tools 0.6.1 with static Alloy and
   solver compiler-option support. For legacy Haskell compilation, install that
   compiler separately and select `"compiler": "clafer"` explicitly when needed.
2. Either add that folder to `PATH`, or set `tools_path` to it in
   `Preferences > Package Settings > Clafer Tools > Settings`.
3. Install the package `Terminus` with Package Control, to run the instance generators.

Usage, in a Clafer model (`.cfr`):

* `Tools > Build` (`ctrl+b`) compiles the model and shows the compiler's errors in it;
  the variant `Validate` (`ctrl+shift+b`) also validates the generated outputs.
* `ctrl+i, g, a` runs the Alloy-based instance generator (clafersg --backend alloy),
  `ctrl+i, g, c` the Choco-solver-based one (clafersg), in a Terminus tab.
* The Command Palette has the same commands under `Clafer:`.
