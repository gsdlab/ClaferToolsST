"""Test command selection and the real compiler subprocess; only Sublime's UI is stubbed."""
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import sys
import subprocess
import tempfile
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = os.environ.get('CLAFER_TEST_BUNDLE')
JAVA = shutil.which('java')
SYSTEM_PATH = os.environ.get('PATH', os.defpath)
sublime = types.ModuleType('sublime')
sublime_plugin = types.ModuleType('sublime_plugin')
sublime_plugin.WindowCommand = type('WindowCommand', (), {})
sys.modules.update(sublime=sublime, sublime_plugin=sublime_plugin)
spec = importlib.util.spec_from_file_location('clafer_tools', ROOT / 'clafer_tools.py')
tools = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tools)
DEFAULTS = json.loads(re.sub(r'^\s*//.*$', '', (ROOT / tools.SETTINGS).read_text(encoding='utf-8'), flags=re.M))


class ImmediateThread:
    def __init__(self, target, args, daemon):
        self.target, self.args = target, args

    def start(self):
        self.target(*self.args)


class Settings(dict):
    def set(self, key, value):
        self[key] = value


class Panel:
    def __init__(self):
        self.output, self.configuration = '', Settings()

    def settings(self):
        return self.configuration

    def run_command(self, command, args):
        assert command == 'append'
        self.output += args['characters']


class View:
    def __init__(self, path):
        self.path = path

    def file_name(self):
        return str(self.path)

    def match_selector(self, point, selector):
        return selector == 'source.clafer'

    def is_valid(self):
        return True

    def is_dirty(self):
        return False


class Window:
    def __init__(self, view):
        self.view, self.panel, self.commands = view, Panel(), []

    def active_view(self):
        return self.view

    def create_output_panel(self, name):
        return self.panel

    def run_command(self, name, args):
        self.commands.append((name, args))


class ToolsTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='sublime tools ')
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name).resolve()
        self.bundle = self.directory / 'Java tools'; self.bundle.mkdir()
        self.config = dict(DEFAULTS, tools_path=str(self.bundle))
        self.messages, self.errors, self.diagnostics = [], [], []
        for target, value in (
            ('load_settings', lambda name: self.config),
            ('status_message', self.messages.append), ('error_message', self.errors.append),
            ('set_timeout', lambda fn: fn()), ('find_resources', lambda name: ['Terminus.sublime-settings'])):
            self.enterContext(patch.object(sublime, target, value, create=True))
        # Stub only the plugin's worker; Windows subprocess readers need real threads.
        self.enterContext(patch.object(tools, 'threading', types.SimpleNamespace(Thread=ImmediateThread)))
        self.enterContext(patch.object(tools, 'clear_errors'))
        self.enterContext(patch.object(tools, 'underline_links'))
        self.enterContext(patch.object(tools, 'show_errors', lambda w, v, e: self.diagnostics.extend(e)))
        # No real system compiler can be selected by an accidental lookup.
        self.enterContext(patch.dict(os.environ, {'PATH': '', 'JAVA_TOOL_OPTIONS': '-Dclafer.executable=missing-sublime-test-compiler'}))
        self.model = self.directory / 'models with spaces' / 'model & example.cfr'
        self.model.parent.mkdir()
        self.model.write_text('A\n', encoding='utf-8')
        self.window = Window(View(self.model))
        self.build = tools.ClaferBuildCommand(); self.build.window = self.window

    def executable(self, directory, name):
        path = directory / (name + ('.exe' if os.name == 'nt' else ''))
        path.write_bytes(b'placeholder')
        path.chmod(0o755)
        return path

    def test_default_does_not_choose_installed_legacy_compiler(self):
        self.executable(self.bundle, 'clafer')
        self.build.run()
        self.assertIn('claferc was not found', self.errors[0])
        self.assertEqual([], self.window.commands)

    def test_missing_java_is_actionable(self):
        (self.bundle / 'claferc.jar').touch()
        self.build.run()
        self.assertIn('Java 21', self.errors[0])

    def test_jar_preference_and_path_directory_precedence(self):
        first = self.directory / 'first'; first.mkdir()
        earlier = self.executable(first, 'claferc')
        self.executable(self.bundle, 'claferc')
        (self.bundle / 'claferc.jar').touch()
        self.config['tools_path'] = ''
        os.environ['PATH'] = os.pathsep.join(map(str, [first, self.bundle]))
        self.assertEqual([str(earlier)], tools.compiler_command()[0])
        self.config['tools_path'] = str(self.bundle)
        # The launcher beside the jar owns the JVM options.
        launcher = self.bundle / ('claferc.cmd' if os.name == 'nt' else 'claferc')
        launcher.touch(); launcher.chmod(0o755)
        with patch.object(tools.shutil, 'which', side_effect=AssertionError('Launcher owns Java lookup')):
            command, folder = tools.compiler_command()
        self.assertEqual([str(launcher)], command)
        self.assertEqual(str(self.bundle), folder)

    def test_compiler_launcher_precedes_jar_and_jar_is_the_fallback(self):
        launcher = self.bundle / ('claferc.cmd' if os.name == 'nt' else 'claferc')
        (self.bundle / 'claferc.jar').touch()
        with patch.object(tools.shutil, 'which', return_value='java-runtime'):
            self.assertEqual(['java-runtime', '-jar', str(self.bundle / 'claferc.jar')], tools.compiler_command()[0])
        launcher.touch(); launcher.chmod(0o755)
        with patch.object(tools.shutil, 'which', side_effect=AssertionError('Launcher owns Java lookup')):
            command, folder = tools.compiler_command()
        self.assertEqual([str(launcher)], command)
        self.assertEqual(str(self.bundle), folder)

    def test_windows_prefers_compiler_cmd_and_skips_unix_launcher(self):
        unix = self.bundle / 'claferc'; unix.touch(); unix.chmod(0o755)
        with patch.object(tools.os, 'name', 'nt'):
            self.assertEqual((None, None), tools.java_tool('claferc'))
        launcher = self.bundle / 'claferc.cmd'; launcher.touch()
        (self.bundle / 'claferc.jar').touch()
        with patch.object(tools.os, 'name', 'nt'):
            self.assertEqual([str(launcher)], tools.java_tool('claferc')[0])

    def test_compiler_launcher_receives_validation_and_literal_model_name(self):
        launcher = self.bundle / ('claferc.cmd' if os.name == 'nt' else 'claferc')
        (self.bundle / 'claferc.jar').touch()
        (self.bundle / 'capture.py').write_text(
            'import json, os, sys\nprint(json.dumps(dict(setup=os.environ["CLAFER_TEST_SETUP"], args=sys.argv[1:])))\nsys.exit(0)',
            encoding='utf-8')
        launcher.write_text(
            '@echo off\nset CLAFER_TEST_SETUP=from-launcher\n"%CLAFER_TEST_PYTHON%" "%~dp0capture.py" %*\nexit /b %errorlevel%\n'
            if os.name == 'nt' else
            '#!/bin/sh\nexport CLAFER_TEST_SETUP=from-launcher\nexec "$CLAFER_TEST_PYTHON" "$(dirname "$0")/capture.py" "$@"\n',
            encoding='utf-8')
        launcher.chmod(0o755)
        model = self.model.with_name('model & %CLAFER_TEST_LITERAL% ! ^.cfr')
        model.write_text('A\n', encoding='utf-8')
        self.window.view.path = model
        os.environ.update(PATH=SYSTEM_PATH, CLAFER_TEST_PYTHON=sys.executable, CLAFER_TEST_LITERAL='must-not-expand')
        self.build.run(validate=True)
        self.assertFalse(self.errors, self.errors)
        output = self.window.panel.output
        captured = json.loads(next(line for line in output.splitlines() if line.startswith('{')))
        self.assertEqual('from-launcher', captured['setup'])
        self.assertEqual(['--validate', '--tooldir=' + str(self.bundle)] + self.config.get('clafer_args', []) + [model.name],
                         captured['args'])

    def test_explicit_legacy_preserves_custom_arguments_and_validation(self):
        executable = self.executable(self.bundle, 'clafer')
        arguments = ['-m', 'choco', '-m', 'HTML', '--meta-data']
        self.config.update(compiler='clafer', clafer_args=arguments)
        with patch.object(self.build, 'compile') as compile:
            self.build.run(validate=True)
        command = compile.call_args.args[0]
        self.assertEqual([str(executable), '--validate'], command[:2])
        self.assertTrue(command[2].startswith('--tooldir='))
        self.assertTrue(os.path.samefile(command[2].split('=', 1)[1], self.bundle))
        self.assertEqual(arguments + [self.model.name], command[3:])
        self.assertEqual(['-m', 'choco', '-m', 'HTML', '--meta-data'], arguments)

    def test_java_validation_arguments_follow_jar_not_java_executable(self):
        (self.bundle / 'claferc.jar').touch()
        with patch.object(tools.shutil, 'which', return_value='java-runtime'), patch.object(self.build, 'compile') as compile:
            self.build.run(validate=True)
        command = compile.call_args.args[0]
        self.assertEqual(['java-runtime', '-jar', str(self.bundle / 'claferc.jar')], command[:3])
        self.assertEqual(['--validate', '--tooldir=' + str(self.bundle)], command[3:5])
        self.assertEqual(self.model.name, command[-1])
        self.assertNotIn('choco', command)

    def test_custom_validation_options_keep_their_precedence(self):
        (self.bundle / 'claferc.jar').touch()
        self.config['clafer_args'] = ['--tooldir=custom validator', '-m', 'alloy']
        with patch.object(tools.shutil, 'which', return_value='java-runtime'), patch.object(self.build, 'compile') as compile:
            self.build.run(validate=True)
        command = compile.call_args.args[0]
        self.assertGreater(command.index('--tooldir=custom validator'), command.index('--tooldir=' + str(self.bundle)))

    def test_instance_generation_uses_source_and_java_jar(self):
        (self.bundle / 'clafersg.jar').touch()
        command = tools.ClaferInstancesCommand(); command.window = self.window
        with patch.object(tools.shutil, 'which', return_value='java-runtime'):
            command.run()
        name, args = self.window.commands[-1]
        self.assertEqual('terminus_open', name)
        self.assertEqual(['java-runtime', '--enable-native-access=ALL-UNNAMED', '-jar', str(self.bundle / 'clafersg.jar'),
                          '--repl', '--prettify', '--file', self.model.name], args['cmd'])

    def test_alloy_command_keeps_keybinding_and_uses_java_solver(self):
        keymap = json.loads(re.sub(r'^\s*//.*$', '', (ROOT / 'Default.sublime-keymap').read_text(encoding='utf-8'), flags=re.M))
        commands = json.loads((ROOT / 'Default.sublime-commands').read_text(encoding='utf-8'))
        self.assertTrue(any(entry.get('keys') == ['ctrl+i', 'g', 'a'] and entry.get('command') == 'clafer_instances'
                            and entry.get('args') == {'backend': 'alloy'} for entry in keymap))
        self.assertTrue(any(entry.get('command') == 'clafer_instances'
                            and entry.get('args') == {'backend': 'alloy'} for entry in commands))
        (self.bundle / 'clafersg.jar').touch()
        self.executable(self.bundle, 'claferIG')
        command = tools.ClaferInstancesCommand(); command.window = self.window
        with patch.object(tools.shutil, 'which', return_value='java-runtime'):
            command.run(backend='alloy')
        name, args = self.window.commands[-1]
        self.assertEqual('terminus_open', name)
        self.assertEqual(['java-runtime', '--enable-native-access=ALL-UNNAMED', '-jar', str(self.bundle / 'clafersg.jar'),
                          '--backend', 'alloy', '--repl', '--prettify', '--file', self.model.name], args['cmd'])
        self.assertEqual(str(self.model.parent), args['cwd'])
        self.assertTrue(args['title'].endswith('(Alloy)'))
        self.assertFalse(args['auto_close'])

    def test_solver_launcher_precedes_jar_for_both_instance_commands(self):
        launcher = self.bundle / ('clafersg.cmd' if os.name == 'nt' else 'clafersg')
        launcher.touch(); launcher.chmod(0o755)
        (self.bundle / 'clafersg.jar').touch()
        command = tools.ClaferInstancesCommand(); command.window = self.window
        with patch.object(tools.shutil, 'which', side_effect=AssertionError('Launcher owns Java lookup')):
            self.assertEqual([str(launcher)], tools.java_tool('clafersg')[0])
            for backend in ('choco', 'alloy'):
                command.run(backend=backend)
                name, args = self.window.commands[-1]
                expected = [str(launcher)] + (['--backend', 'alloy'] if backend == 'alloy' else [])
                expected += ['--repl', '--prettify', '--file', self.model.name]
                self.assertEqual('terminus_open', name)
                if os.name == 'nt':
                    self.assertEqual(os.environ.get('COMSPEC', 'cmd.exe'), args['cmd'][0])
                    self.assertEqual(' '.join('"' + value + '"' for value in expected), args['env']['CLAFER_LAUNCHER_COMMAND'])
                else:
                    self.assertEqual(expected, args['cmd'])
        self.assertFalse(self.errors)

    def test_launcher_setup_and_literal_model_name_reach_the_terminal_process(self):
        launcher = self.bundle / ('clafersg.cmd' if os.name == 'nt' else 'clafersg')
        (self.bundle / 'clafersg.jar').touch()
        (self.bundle / 'capture.py').write_text(
            'import json, os, sys\nprint(json.dumps(dict(setup=os.environ["CLAFER_TEST_SETUP"], args=sys.argv[1:])))',
            encoding='utf-8')
        launcher.write_text(
            '@echo off\nset CLAFER_TEST_SETUP=from-launcher\n"%CLAFER_TEST_PYTHON%" "%~dp0capture.py" %*\nexit /b %errorlevel%\n'
            if os.name == 'nt' else
            '#!/bin/sh\nexport CLAFER_TEST_SETUP=from-launcher\nexec "$CLAFER_TEST_PYTHON" "$(dirname "$0")/capture.py" "$@"\n',
            encoding='utf-8')
        launcher.chmod(0o755)
        model = self.model.with_name('model & %CLAFER_TEST_LITERAL% ! ^.cfr')
        self.window.view.path = model
        os.environ.update(PATH=SYSTEM_PATH, CLAFER_TEST_PYTHON=sys.executable, CLAFER_TEST_LITERAL='must-not-expand')
        command = tools.ClaferInstancesCommand(); command.window = self.window
        command.run(backend='alloy')
        self.assertFalse(self.errors)
        name, args = self.window.commands[-1]
        result = subprocess.run(args['cmd'], cwd=args['cwd'], env=dict(os.environ, **args['env']),
                                text=True, encoding='utf-8', capture_output=True, timeout=10)
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        self.assertEqual(dict(setup='from-launcher', args=['--backend', 'alloy', '--repl', '--prettify', '--file', model.name]),
                         json.loads(result.stdout))

    def test_solver_launcher_respects_path_directory_precedence(self):
        first = self.directory / 'first'; first.mkdir()
        launcher_name = 'clafersg.cmd' if os.name == 'nt' else 'clafersg'
        launcher = self.bundle / launcher_name
        launcher.touch(); launcher.chmod(0o755)
        earlier_jar = first / 'clafersg.jar'; earlier_jar.touch()
        self.config['tools_path'] = str(first)
        os.environ['PATH'] = str(self.bundle)
        with patch.object(tools.shutil, 'which', return_value='java-runtime'):
            self.assertEqual(['java-runtime', '--enable-native-access=ALL-UNNAMED', '-jar', str(earlier_jar)],
                             tools.java_tool('clafersg')[0])
        earlier_jar.unlink()
        earlier_launcher = first / launcher_name
        earlier_launcher.touch(); earlier_launcher.chmod(0o755)
        (self.bundle / 'clafersg.jar').touch()
        self.assertEqual([str(earlier_launcher)], tools.java_tool('clafersg')[0])

    def test_windows_prefers_cmd_and_skips_unix_launcher(self):
        launcher = self.bundle / 'clafersg.cmd'
        unix = self.bundle / 'clafersg'; unix.touch(); unix.chmod(0o755)
        with patch.object(tools.os, 'name', 'nt'):
            self.assertEqual((None, None), tools.java_tool('clafersg'))
        launcher.touch()
        (self.bundle / 'clafersg.jar').touch()
        with patch.object(tools.os, 'name', 'nt'):
            self.assertEqual([str(launcher)], tools.java_tool('clafersg')[0])

    def test_alloy_does_not_fall_back_to_retired_executable(self):
        self.executable(self.bundle, 'claferIG')
        command = tools.ClaferInstancesCommand(); command.window = self.window
        command.run(backend='alloy')
        self.assertIn('clafersg was not found', self.errors[0])
        self.assertEqual([], self.window.commands)

    def test_alloy_jar_requires_java(self):
        (self.bundle / 'clafersg.jar').touch()
        command = tools.ClaferInstancesCommand(); command.window = self.window
        command.run(backend='alloy')
        self.assertIn('Java 21', self.errors[0])
        self.assertEqual([], self.window.commands)

    @unittest.skipUnless(BUNDLE, 'Set CLAFER_TEST_BUNDLE for real Alloy sessions')
    def test_real_alloy_static_and_temporal_sessions_with_jar(self):
        self.run_alloy_sessions(use_launcher=False)

    @unittest.skipUnless(BUNDLE, 'Set CLAFER_TEST_BUNDLE for real Alloy sessions')
    def test_real_alloy_static_and_temporal_sessions_with_launcher(self):
        self.run_alloy_sessions(use_launcher=True)

    def run_alloy_sessions(self, use_launcher):
        self.assertTrue(JAVA, 'Java must be installed for the integration test')
        bundle = self.bundle.with_name('Java tools & %CLAFER_TEST_LITERAL% ! bundle')
        self.bundle.rename(bundle); self.bundle = bundle
        self.config['tools_path'] = str(bundle)
        model = self.model.with_name('model & %CLAFER_TEST_LITERAL% ! ^ example.cfr')
        self.model.rename(model); self.model = model; self.window.view.path = model
        shutil.copyfile(Path(BUNDLE) / 'clafersg.jar', self.bundle / 'clafersg.jar')
        if use_launcher:
            launcher = 'clafersg.cmd' if os.name == 'nt' else 'clafersg'
            shutil.copy2(Path(BUNDLE) / launcher, self.bundle / launcher)
        os.environ['PATH'] = str(Path(JAVA).parent) + os.pathsep + SYSTEM_PATH
        os.environ['CLAFER_TEST_LITERAL'] = 'must-not-expand'
        command = tools.ClaferInstancesCommand(); command.window = self.window
        library = self.model.parent / 'library.cfr'
        library.write_text('abstract Base\n  extra ?\n', encoding='utf-8')
        self.model.write_text('//# OPTIONS --import=library.cfr\nFeature : Base\nassert [ no Feature.extra ]\n', encoding='utf-8')

        def run(input):
            command.run(backend='alloy')
            self.assertFalse(self.errors, self.errors)
            name, args = self.window.commands[-1]
            self.assertEqual('terminus_open', name)
            env = dict(os.environ, **args['env'])
            env.pop('JDK_JAVA_OPTIONS', None)
            env.pop('_JAVA_OPTIONS', None)
            result = subprocess.run(args['cmd'], cwd=args['cwd'], env=env, input=input,
                                    text=True, encoding='utf-8', capture_output=True, timeout=45)
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertNotRegex(result.stdout + result.stderr, r'Exception|Unknown command|Unhandled command|Unknown option')
            return result.stdout

        output = run('n\ncheck\nS 2\nr\nn\nq\n')
        self.assertIn('=== Instance 1 Begin ===', output)
        self.assertIn('Feature', output)
        self.assertIn('1 with a counterexample', output)
        self.assertIn('Global scope set to 2', output)
        self.model.write_text('//# OPTIONS --tl=2\nActive ?\n[ initially no Active ]\n[ X some Active ]\n', encoding='utf-8')
        output = run('tl 2\nn\nfork 1\nq\n')
        self.assertIn('=== Trace 1 Begin ===', output)
        self.assertIn('--- State 1 ---', output)
        self.assertIn('maximum trace length is 2', output)

    def test_unknown_compiler_is_not_silently_selected(self):
        self.config['compiler'] = 'typo'
        self.build.run()
        self.assertIn('compiler must be', self.errors[0])

    def test_empty_path_entries_do_not_search_working_directory(self):
        cwd_dir = self.directory / 'working dir'; cwd_dir.mkdir()
        (cwd_dir / 'claferc.jar').touch()
        self.executable(cwd_dir, 'claferc')
        self.config['tools_path'] = ''
        os.environ['PATH'] = os.pathsep
        previous = os.getcwd()
        os.chdir(cwd_dir)
        self.addCleanup(os.chdir, previous)
        self.assertEqual((None, None), tools.java_tool('claferc'))
        self.config['tools_path'] = str(self.bundle)
        os.environ['PATH'] = ''
        self.assertEqual((None, None), tools.java_tool('claferc'))

    def test_quoted_windows_path_entry_is_resolved(self):
        (self.bundle / 'claferc.jar').touch()
        self.config['tools_path'] = ''
        os.environ['PATH'] = '"{}"{}'.format(self.bundle, os.pathsep)
        with patch.object(tools.os, 'name', 'nt'), patch.object(tools.shutil, 'which', return_value='java-runtime'):
            command, folder = tools.java_tool('claferc')
        self.assertEqual(['java-runtime', '-jar', str(self.bundle / 'claferc.jar')], command)
        self.assertEqual(str(self.bundle), folder)

    def test_symlinked_jar_resolves_real_tooldir(self):
        real_jar = self.bundle / 'claferc.jar'
        real_jar.touch()
        links = self.directory / 'links'; links.mkdir()
        link = links / 'claferc.jar'
        try:
            link.symlink_to(real_jar)
        except OSError:
            self.skipTest('Symlinks are not permitted in this environment')
        self.config['tools_path'] = str(links)
        with patch.object(tools.shutil, 'which', return_value='java-runtime'):
            command, folder = tools.compiler_command()
        self.assertEqual(['java-runtime', '-jar', str(link)], command)
        self.assertEqual(str(self.bundle), folder)

    def test_native_and_legacy_diagnostic_locations(self):
        output = ("C:/models with spaces/lib.cfr:2:5: Unknown name\n"
                  "More detail\n"
                  "https://example.org:8080/lib.cfr:3:7: Missing superclafer (see other.cfr:9:1: note)\n"
                  "Compile error at old.cfr:4:9...\nOld message\n"
                  "Parse failed at line 6 column 2...\nParse message\n"
                  "Error...\nGeneral failure\n")
        self.assertEqual([
            ('C:/models with spaces/lib.cfr', 2, 5, 'Unknown name\nMore detail'),
            ('https://example.org:8080/lib.cfr', 3, 7, 'Missing superclafer (see other.cfr:9:1: note)'),
            ('old.cfr', 4, 9, 'Old message'),
            (None, 6, 2, 'Parse message'), (None, 0, 0, 'General failure')], tools.parse_errors(output))
        links = [m.groups() for m in re.finditer(tools.RESULT_FILE, output, re.M)]
        self.assertEqual([('C:/models with spaces/lib.cfr', '2', '5'),
                          ('https://example.org:8080/lib.cfr', '3', '7'), ('old.cfr', '4', '9')], links)

    @unittest.skipUnless(BUNDLE, 'Set CLAFER_TEST_BUNDLE for the real compiler integration')
    def test_real_compile_validate_and_imported_diagnostics(self):
        self.real_compile(use_launcher=False)

    @unittest.skipUnless(BUNDLE, 'Set CLAFER_TEST_BUNDLE for the real compiler integration')
    def test_real_compile_validate_and_imported_diagnostics_with_launcher(self):
        self.real_compile(use_launcher=True)

    def real_compile(self, use_launcher):
        self.assertTrue(JAVA, 'Java must be installed for the integration test')
        for name in ('claferc.jar', 'alloy6.2.0.jar'):
            shutil.copyfile(Path(BUNDLE) / name, self.bundle / name)
        if use_launcher:
            launcher = 'claferc.cmd' if os.name == 'nt' else 'claferc'
            shutil.copy2(Path(BUNDLE) / launcher, self.bundle / launcher)
        # The Unix launcher needs the system's readlink and dirname.
        os.environ['PATH'] = str(Path(JAVA).parent) + (os.pathsep + SYSTEM_PATH if use_launcher else '')
        library = self.model.parent / 'library.cfr'
        library.write_text('abstract Base\n  child ?\n', encoding='utf-8')
        self.model.write_text('//# OPTIONS --import=library.cfr\n// résumé\nA : Base\n[ some A.child ]\n', encoding='utf-8')
        self.build.run(validate=True)
        self.assertFalse(self.errors, self.errors)
        self.assertEqual('Clafer: compiled', self.messages[-1], self.window.panel.output)
        for suffix in ('.als', '.des.cfr', '.html'):
            self.assertTrue(self.model.with_suffix(suffix).is_file(), suffix)
        self.assertFalse(self.model.with_suffix('.js').exists())
        library.write_text('abstract Base\n  child : Missing\n', encoding='utf-8')
        self.build.run()
        self.assertTrue(self.diagnostics, self.window.panel.output)
        self.assertTrue(any('library.cfr' in (file or '') and line == 2 and 'Missing' in message
                            for file, line, column, message in self.diagnostics), self.diagnostics)
        self.assertNotEqual('Clafer: compiled', self.messages[-1])
        self.assertEqual(str(self.model.parent), self.window.panel.configuration['result_base_dir'])
        self.assertNotIn('missing-sublime-test-compiler, which could not be run', self.window.panel.output)


if __name__ == '__main__':
    unittest.main()
