#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Tests the main tool functionality."""

import contextlib
import glob
import inspect
import io
import json
import logging
import os
import re
import runpy
import signal
import sys
import types
import warnings

from absl.testing import absltest
from absl.testing import parameterized

from dftimewolf import config
from dftimewolf.cli import dftimewolf_recipes
from dftimewolf.lib import module as dftw_module
from dftimewolf.lib import resources, errors
from dftimewolf.lib import spanner_telemetry
from dftimewolf.lib.modules import manager as modules_manager
from dftimewolf.lib.validators import manager as validators_manager

# The following import makes sure validators are registered.
from dftimewolf.lib import validators # pylint: disable=unused-import
from tests.lib import test_lib


# This test recipe requires two args: Anything for arg1, and the word 'Second'
# for arg2. The value for arg1 will be substituted into 'other_arg' in arg2.
NESTED_ARG_RECIPE = {
    'name': 'nested_arg_recipe',
    'short_description': 'Short description.',
    'preflights': [],
    'modules': [],
    'args': [
      ['arg1', 'Argument 1', None],
      ['arg2', 'Argument 2', None,  {'format': 'regex',
                                     'regex': '^Second$',
                                     'other_arg': '@arg1'}]
    ]
}

NESTED_ARG_RECIPE_ARGS = [
    resources.RecipeArgument(*arg) for arg in NESTED_ARG_RECIPE['args']]  # pyrefly: ignore[bad-argument-type]

OPTIONAL_ARG_RECIPE = {
    'name': 'optional_arg_recipe',
    'short_description': 'Short description.',
    # This recipe deliberately has no test_params field
    'preflights': [],
    'modules': [],
    'args': [
        ['mandatory_arg', 'Mandatory Argument', None],
        ['--optional_arg', 'Optional Argument', None,
            {'format': 'regex', 'regex': '^Second$'}]
    ]
}

OPTIONAL_ARG_RECIPE_ARGS = [
    resources.RecipeArgument(*arg) for arg in OPTIONAL_ARG_RECIPE['args']]  # pyrefly: ignore[bad-argument-type]

NO_ARG_RECIPE = {
    'name': 'no_arg_recipe',
    'short_description': 'Short description.',
    'test_params': '',
    'preflights': [],
    'modules': [],
    'args': []
}


def _CreateToolObject():
  """Creates a DFTimewolfTool object instance."""
  tool = dftimewolf_recipes.DFTimewolfTool()
  tool.LoadConfiguration()
  try:
    tool.ReadRecipes()
  except KeyError:
    # Prevent conflicts from other tests where recipes are still registered.
    pass
  return tool


def _EnumerateRecipeNames():
  """Enumerate recipe names for the purposes of generating parameterised tests.
  """
  tool = _CreateToolObject()
  # pylint: disable=protected-access
  for recipe in tool._recipes_manager.GetRecipes():
    yield (f'_{recipe.name}', recipe.name)


class MainToolTest(parameterized.TestCase):
  """Tests for main tool functions."""

  ARG_NEEDLE = re.compile(r'@([-_a-z0-9]+)')

  def setUp(self):
    self.tool = _CreateToolObject()

  def testSetupLogging(self):
    """Tests the SetupLogging function."""
    dftimewolf_recipes.SetupLogging(True)
    logger = logging.getLogger('dftimewolf')
    root_logger = logging.getLogger()
    self.assertEqual(len(logger.handlers), 2)
    self.assertEqual(len(root_logger.handlers), 0)

  def testToolWithArbitraryRecipe(self):
    """Tests that recipes are read and valid, and an exec plan is logged."""
    # We want to ensure that recipes are loaded (10 is arbitrary)
    # pylint: disable=protected-access
    self.assertGreater(len(self.tool._recipes_manager._recipes), 10)

    self.tool.SelectRecipe('upload_ts')
    args_parser = self.tool.GenerateArgsParserForRecipe()
    params = vars(args_parser.parse_args(['/tmp/test']))
    self.tool.ApplyArgs(params)

    self.tool.LogExecutionPlan()

  @parameterized.named_parameters(_EnumerateRecipeNames())
  def testRecipeSetupArgs(self, recipe_name):
    """Parameterised version of _testRecipeSetupArgs."""
    self._testRecipeSetupArgs(recipe_name)

  def _testRecipeSetupArgs(self, recipe_name):
    """Checks that a recipes passes the correct arguments to their modules."""
    # We want to access the tool's state object to load recipes and go through
    # modules.
    # pylint: disable=protected-access
    recipe = self.tool._recipes_manager.Recipes()[recipe_name]

    self.tool._module_runner.Initialise(recipe.contents,
                                        dftimewolf_recipes.MODULES)

    modules = recipe.contents['modules']
    preflights = recipe.contents.get('preflights', [])
    for module in modules + preflights:
      runtime_name = module.get('runtime_name', module['name'])

      if runtime_name in self.tool._module_runner._module_pool:
        setup_func = self.tool._module_runner._module_pool[runtime_name].SetUp
        expected_args = set(inspect.getfullargspec(setup_func).args)
        expected_args.remove('self')
        provided_args = set(module['args'])

        missing_args = sorted(list(expected_args - provided_args))
        unexpected_args = sorted(list(provided_args - expected_args))
        expected_args = sorted(list(expected_args))
        provided_args = sorted(list(provided_args))

        error_message = (
            f'Error in {recipe.name}. Argument mismatch for preflight or '
            f'module "{runtime_name}":\n'
            f' Expected: {expected_args}\n'
            f' Provided: {provided_args}'
        )
        if missing_args:
          error_message += f'\n Missing arguments: {missing_args}'
        if unexpected_args:
          error_message += f'\n Unexpected arguments: {unexpected_args}'

        self.assertListEqual(expected_args, provided_args, error_message)

  @parameterized.named_parameters(_EnumerateRecipeNames())
  def testRecipeValidators(self, recipe_name):
    """Parameterised version of _testRecipeValidators."""
    self._testRecipeValidators(recipe_name)

  def _testRecipeValidators(self, recipe_name):
    """Tests that a recipe does not specify invalid validators."""
    # pylint: disable=protected-access
    recipe = self.tool._recipes_manager.Recipes()[recipe_name]

    self.tool._module_runner.Initialise(recipe.contents,
                                        dftimewolf_recipes.MODULES)

    test_params = recipe.GetTestParams()
    if test_params:
      self.tool.SelectRecipe(recipe_name)
      args_parser = self.tool.GenerateArgsParserForRecipe()
      params = vars(args_parser.parse_args(test_params))
      self.tool.ApplyArgs(params)
    else:
      self.fail('No test_params in recipe')

    self.tool._module_runner.Initialise(recipe.contents,
                                        dftimewolf_recipes.MODULES)
    for arg in recipe.args:
      if arg.validation_params:
        self.assertIn(
            arg.validation_params['format'],
            validators_manager.ValidatorsManager.ListValidators(),
            f'Error in {recipe.name}:{arg.switch} - '
            f'Invalid validator {arg.validation_params["format"]}.')

  def testNoArgRecipeValidation(self):
    """Tests recipe validation when there are no args."""
    # pylint: disable=protected-access
    no_arg_recipe = resources.Recipe(
        str(NO_ARG_RECIPE.__doc__),
        NO_ARG_RECIPE,
        [])
    self.tool._recipes_manager.RegisterRecipe(no_arg_recipe)
    self.tool._module_runner.Initialise(NO_ARG_RECIPE,
                                        dftimewolf_recipes.MODULES)

    test_params = no_arg_recipe.GetTestParams()

    self.tool.SelectRecipe(no_arg_recipe.name)
    args_parser = self.tool.GenerateArgsParserForRecipe()
    params = vars(args_parser.parse_args(test_params))
    self.tool.ApplyArgs(params)

  def testRecipeWithNoTestParams(self):
    """Tests that a recipe with no test params specified generates an error."""
    # pylint: disable=protected-access
    optional_arg_recipe = resources.Recipe(
        str(OPTIONAL_ARG_RECIPE.__doc__),
        OPTIONAL_ARG_RECIPE,
        OPTIONAL_ARG_RECIPE_ARGS)
    self.tool._recipes_manager.RegisterRecipe(optional_arg_recipe)
    self.tool._module_runner.Initialise(OPTIONAL_ARG_RECIPE,
                                        dftimewolf_recipes.MODULES)

    with self.assertRaisesRegex(resources.NoTestParamsError,
                                'No test parameters specified in recipe'):
      optional_arg_recipe.GetTestParams()

  def testRecipeWithNestedArgs(self):
    """Tests that a recipe with args referenced in other args is populated."""
    # pylint: disable=protected-access
    nested_arg_recipe = resources.Recipe(
        str(NESTED_ARG_RECIPE.__doc__),
        NESTED_ARG_RECIPE,
        NESTED_ARG_RECIPE_ARGS)
    self.tool._recipes_manager.RegisterRecipe(nested_arg_recipe)
    self.tool._module_runner.Initialise(NESTED_ARG_RECIPE,
                                        dftimewolf_recipes.MODULES)

    self.tool.SelectRecipe('nested_arg_recipe')
    args_parser = self.tool.GenerateArgsParserForRecipe()
    params = vars(args_parser.parse_args(['First', 'Second']))
    self.tool.ApplyArgs(params)

    # Check the nested arg 'First' has been inserted into the 'other_arg' value
    # of 'arg2'
    for arg in NESTED_ARG_RECIPE_ARGS:
      if arg.switch == 'arg2':
        self.assertEqual(arg.validation_params['other_arg'], 'First')

  def testFailingArgValidation(self):
    """Tests that a recipe fails when args don't validate."""
    # pylint: disable=protected-access
    nested_arg_recipe = resources.Recipe(
        str(NESTED_ARG_RECIPE.__doc__),
        NESTED_ARG_RECIPE,
        NESTED_ARG_RECIPE_ARGS)
    self.tool._recipes_manager.RegisterRecipe(nested_arg_recipe)
    self.tool._module_runner.Initialise(NESTED_ARG_RECIPE,
                                        dftimewolf_recipes.MODULES)

    with self.assertRaisesRegex(
        errors.CriticalError, 'At least one argument failed validation'):
      self.tool.SelectRecipe('nested_arg_recipe')
      args_parser = self.tool.GenerateArgsParserForRecipe()
      params = vars(args_parser.parse_args(['First', 'Not Second']))
      self.tool.ApplyArgs(params)

  def testDryRun(self):
    """Tests setting the dry_run flag."""
    # pylint: disable=protected-access
    nested_arg_recipe = resources.Recipe(
        str(NESTED_ARG_RECIPE.__doc__),
        NESTED_ARG_RECIPE,
        NESTED_ARG_RECIPE_ARGS)
    self.tool._recipes_manager.RegisterRecipe(nested_arg_recipe)
    self.tool._module_runner.Initialise(NESTED_ARG_RECIPE,
                                        dftimewolf_recipes.MODULES)

    self.tool.SelectRecipe('nested_arg_recipe')
    args_parser = self.tool.GenerateArgsParserForRecipe()
    params = vars(args_parser.parse_args(['--dry_run', 'First', 'Second']))
    self.tool.ApplyArgs(params)

    self.assertTrue(self.tool.dry_run)

  @parameterized.named_parameters(
      ('no_value', ['First']),
      ('valid', ['First', '--optional_arg', 'Second'])
  )
  def testOptionalArguments(self, args_list):
    """Tests handling of optional arguments."""
    # pylint: disable=protected-access
    optional_arg_recipe = resources.Recipe(
        str(OPTIONAL_ARG_RECIPE.__doc__),
        OPTIONAL_ARG_RECIPE,
        OPTIONAL_ARG_RECIPE_ARGS)
    self.tool._recipes_manager.RegisterRecipe(optional_arg_recipe)
    self.tool._module_runner.Initialise(OPTIONAL_ARG_RECIPE,
                                        dftimewolf_recipes.MODULES)

    self.tool.SelectRecipe('optional_arg_recipe')
    args_parser = self.tool.GenerateArgsParserForRecipe()
    params = vars(args_parser.parse_args(args_list))
    self.tool.ApplyArgs(params)

  def testOptionalArgumentsFailure(self):
    """Tests handling of optional arguments."""
    # pylint: disable=protected-access
    optional_arg_recipe = resources.Recipe(
        str(OPTIONAL_ARG_RECIPE.__doc__),
        OPTIONAL_ARG_RECIPE,
        OPTIONAL_ARG_RECIPE_ARGS)
    self.tool._recipes_manager.RegisterRecipe(optional_arg_recipe)
    self.tool._module_runner.Initialise(OPTIONAL_ARG_RECIPE,
                                        dftimewolf_recipes.MODULES)

    self.tool.SelectRecipe('optional_arg_recipe')
    args_parser = self.tool.GenerateArgsParserForRecipe()
    params = vars(args_parser.parse_args(
        ['First', '--optional_arg', 'not_second']))
    with self.assertRaises(errors.CriticalError):
      self.tool.ApplyArgs(params)

  @parameterized.named_parameters(_EnumerateRecipeNames())
  def testArgumentUsedButNotDefined(self, recipe_name):
    """Parameterised version of _testArgumentUsedButNotDefined."""
    self._testArgumentUsedButNotDefined(recipe_name)

  def _testArgumentUsedButNotDefined(self, recipe_name):
    """Tests that interpolated params to modules are actually defined."""
    # pylint: disable=protected-access
    recipe = self.tool._recipes_manager.GetRecipe(recipe_name)

    haystack = '\n'.join((json.dumps(recipe.contents.get('modules', '')),
                          json.dumps(recipe.contents.get('preflights', ''))))

    needle = self.ARG_NEEDLE

    defined_args = [arg.switch.replace('--', '') for arg in recipe.args]

    missing_args: set[str] = set()

    for match in re.findall(needle, haystack):
      if match not in defined_args:
        missing_args.add(match)

    if missing_args:
      self.fail(
          f'In recipe {recipe_name}, the following args were used, but were not'
          ' defined in the recipe: ' + ', '.join(missing_args))

  def testRecipeNamesMatchFilename(self):
    """Tests that recipe names match their filenames."""
    tool = dftimewolf_recipes.DFTimewolfTool()
    recipe_dir = os.path.join(tool._data_files_path, 'recipes')  # pylint: disable=protected-access

    recipe_files = glob.glob('*.json', root_dir=recipe_dir)

    for recipe_file in recipe_files:
      with self.subTest(recipe_file):
        with open(os.path.join(recipe_dir, recipe_file)) as fh:
          content = json.load(fh)
          self.assertEqual(f'{content["name"]}.json',
                           recipe_file,
                           'Recipe name does not match filename')


class _GreetingModule(dftw_module.BaseModule):
  """A module that publishes a greeting, or fails."""

  def __init__(self, *args, **kwargs):
    super().__init__(*args, **kwargs)
    self.greeting_name = ''
    self.fail_on_process = False

  def SetUp(self, name, fail):  # pylint: disable=arguments-differ
    self.greeting_name = name
    self.fail_on_process = fail

  def Process(self):
    if self.fail_on_process:
      self.ModuleError('failed', critical=True)
    self.PublishMessage(f'Hello {self.greeting_name:s}')


def _GreetingRecipe():
  """Returns a recipe that runs _GreetingModule."""
  return resources.Recipe('description', {
      'name': 'greeting',
      'preflights': [],
      'modules': [{
          'name': '_GreetingModule', 'wants': [],
          'args': {'name': '@name', 'fail': '@fail'}}]
  }, [
      resources.RecipeArgument('name', 'Name', None),
      resources.RecipeArgument('--fail', 'Fail', False)])


class _ToolTestCase(absltest.TestCase):
  """Base class that isolates the tool from the configuration of the host."""

  # pylint: disable=protected-access

  def setUp(self):
    super().setUp()
    test_lib.ReplaceAttribute(self, config.Config, '_extra_config', {})
    self._directory = test_lib.CreateTemporaryDirectory(self)
    self._environ = {'HOME': self._directory, 'USERPROFILE': self._directory}
    test_lib.ReplaceAttribute(self, os, 'environ', self._environ)


class DFTimewolfToolPathsTest(_ToolTestCase):
  """Tests data paths, configuration and recipes of the tool."""

  # pylint: disable=protected-access

  def _CreateTool(self):
    """Creates a tool."""
    return dftimewolf_recipes.DFTimewolfTool(workflow_uuid='uuid')

  def testConfigurationFromEnvironment(self):
    """Tests the configuration paths of the argument and the environment."""
    first = os.path.join(self._directory, 'first')
    second = os.path.join(self._directory, 'second')
    for path, content in ((first, '{"key": 1, "other": 2}'),
                          (second, '{"key": 3}')):
      with open(path, 'w', encoding='utf-8') as file_object:
        file_object.write(content)
    self._environ['DFTIMEWOLF_CONFIG'] = second
    self._environ['DFTIMEWOLF_DATA'] = self._directory

    tool = dftimewolf_recipes.DFTimewolfTool(config_path=first)

    self.assertEqual(tool._data_files_path, self._directory)
    self.assertEqual(config.Config.GetExtra()['key'], 3)
    self.assertEqual(config.Config.GetExtra()['other'], 2)

  def testBadConfigurationWarns(self):
    """Tests that a file that is not JSON only warns."""
    path = os.path.join(self._directory, 'bad')
    with open(path, 'w', encoding='utf-8') as file_object:
      file_object.write('{')
    tool = self._CreateTool()

    with self.assertLogs(dftimewolf_recipes.logger, level='WARNING') as logs:
      tool.LoadConfiguration(path)

    self.assertIn('Unable to read configuration', logs.output[-1])

  def testDataFilesPathFallbacks(self):
    """Tests the search order of the data files."""
    package = os.path.dirname(os.path.dirname(os.path.realpath(
        dftimewolf_recipes.__file__)))
    repository = os.path.dirname(package)
    candidates = [
        os.path.join(repository, 'data'),
        os.path.join(repository, 'share', 'dftimewolf'),
        os.path.join(sys.prefix, 'share', 'dftimewolf')]
    existing: list[str] = []
    tool = self._CreateTool()
    test_lib.ReplaceAttribute(
        self, dftimewolf_recipes, 'os', types.SimpleNamespace(
            environ=self._environ, path=types.SimpleNamespace(
                isdir=lambda path: path in existing, join=os.path.join,
                dirname=os.path.dirname, realpath=os.path.realpath)))

    for candidate in candidates:
      existing[:] = [candidate]
      tool._DetermineDataFilesPath()
      self.assertEqual(tool._data_files_path, candidate)

    existing.clear()
    tool._DetermineDataFilesPath()
    self.assertEqual(
        tool._data_files_path, tool._DEFAULT_DATA_FILES_PATH)

  def testHelpText(self):
    """Tests the help text with and without recipes."""
    tool = self._CreateTool()
    self.assertEqual(tool.GenerateHelpText(), '\nNo recipes found.')

    tool._recipes_manager.RegisterRecipe(_GreetingRecipe())
    self.assertEqual(
        tool.GenerateHelpText(),
        f'\nAvailable recipes:\n\n {"greeting":<35s}No description\n')

  def testReadRecipes(self):
    """Tests additional directories, and that some recipe is needed."""
    self._environ['DFTIMEWOLF_DATA'] = self._directory
    tool = self._CreateTool()
    with self.assertRaisesRegex(RuntimeError, 'No recipes loaded'):
      tool.ReadRecipes()

    extra = os.path.join(self._directory, 'extra')
    os.mkdir(extra)
    with open(os.path.join(extra, 'a.json'), 'w', encoding='utf-8') as file_object:
      json.dump({'name': 'a', 'description': 'd', 'args': []}, file_object)
    tool.ReadRecipes([extra])
    self.assertEqual(list(tool._recipes_manager.Recipes()), ['a'])

  def testArgumentErrors(self):
    """Tests validator errors, which are collected."""
    tool = self._CreateTool()
    tool._recipe = resources.Recipe('', {'name': 'r'}, [
        resources.RecipeArgument('value', '', None, {'format': 'unknown'})])
    tool._running_args = {'value': 'x'}

    with self.assertLogs(dftimewolf_recipes.logger, level='CRITICAL') as logs:
      with self.assertRaisesRegex(errors.CriticalError, 'failed validation'):
        tool._ValidateArguments()

    self.assertIn('Argument validation error: "value"', logs.output[0])


class DFTimewolfToolAccessorTest(_ToolTestCase):
  """Tests accessors of the tool."""

  # pylint: disable=protected-access

  def testRecipeDefaultsAndModuleErrors(self):
    """Tests the argument defaults and the errors of modules."""
    tool = dftimewolf_recipes.DFTimewolfTool()
    tool._recipe = _GreetingRecipe()

    self.assertEqual(tool.GetRecipeDefaults(), {'name': None, 'fail': False})
    self.assertEqual(tool.GetModuleErrors(), {})


class _LoggingTestCase(_ToolTestCase):
  """Base class that restores the loggers and closes the log files."""

  def setUp(self):
    super().setUp()
    test_lib.UseTemporaryDirectory(self)
    for logger in (logging.getLogger(), dftimewolf_recipes.logger):
      self.addCleanup(setattr, logger, 'handlers', logger.handlers)
    self.addCleanup(
        dftimewolf_recipes.logger.setLevel, dftimewolf_recipes.logger.level)
    self.addCleanup(self._CloseHandlers)

  def _CloseHandlers(self):
    """Closes the log file."""
    for handler in dftimewolf_recipes.logger.handlers:
      if isinstance(handler, logging.FileHandler):
        handler.close()


class RunAsScriptTest(_LoggingTestCase):
  """Tests running the module as a script."""

  def setUp(self):
    super().setUp()
    self.addCleanup(
        signal.signal, signal.SIGINT, signal.getsignal(signal.SIGINT))

  def testHelp(self):
    """Tests that help exits with 0 and handles Ctrl+C."""
    test_lib.ReplaceAttribute(self, sys, 'argv', ['dftimewolf', '--help'])
    stderr = io.StringIO()
    with contextlib.redirect_stdout(io.StringIO()):
      with contextlib.redirect_stderr(stderr), warnings.catch_warnings():
        warnings.simplefilter('ignore', RuntimeWarning)
        with self.assertRaises(SystemExit) as context:
          runpy.run_module(dftimewolf_recipes.__name__, run_name='__main__')

    self.assertEqual(context.exception.code, 0)
    self.assertIn('upload_ts', stderr.getvalue())
    self.assertEqual(
        # pyrefly: ignore
        signal.getsignal(signal.SIGINT).__name__, 'SignalHandler')


class RunToolTest(_ToolTestCase):
  """Tests the RunTool, Main and SignalHandler functions."""

  # pylint: disable=protected-access

  def setUp(self):
    super().setUp()
    test_lib.ReplaceAttribute(
        self, modules_manager.ModulesManager, '_module_classes',
        {'_GreetingModule': _GreetingModule})
    test_lib.ReplaceAttribute(
        self, dftimewolf_recipes, 'MODULES', {'_GreetingModule': __name__})
    tool_class = dftimewolf_recipes.DFTimewolfTool
    test_lib.ReplaceAttribute(
        self, tool_class, 'LoadConfiguration', lambda *unused_args: None)
    test_lib.ReplaceAttribute(
        self, tool_class, 'ReadRecipes',
        lambda tool: tool._recipes_manager.RegisterRecipe(_GreetingRecipe()))
    test_lib.ReplaceAttribute(
        self, dftimewolf_recipes.spanner_telemetry, 'GetTelemetry',
        lambda uuid: spanner_telemetry.BaseTelemetry(uuid=uuid))

  def _RunTool(self, *arguments):
    """Runs the tool; returns the return value, stdout and stderr."""
    test_lib.ReplaceAttribute(
        self, sys, 'argv', ['dftimewolf'] + list(arguments))
    stdout = io.StringIO()
    stderr = io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
      result = dftimewolf_recipes.RunTool()
    return result, stdout.getvalue(), stderr.getvalue()

  def testRun(self):
    """Tests that a recipe runs and its report is printed."""
    result, stdout, _ = self._RunTool('greeting', 'Wolf')

    self.assertEqual(result, 0)
    self.assertIn('_GreetingModule:\n  Hello Wolf\n', stdout)

  def testRunFailure(self):
    """Tests that a failed module gives 1."""
    result, stdout, _ = self._RunTool('greeting', 'Wolf', '--fail')

    self.assertEqual(result, 1)
    self.assertIn('Error encountered: failed', stdout)

  def testDryRun(self):
    """Tests that a dry run does not run modules."""
    result, stdout, _ = self._RunTool('greeting', 'Wolf', '--dry_run')
    self.assertEqual((result, stdout), (0, ''))

  def testHelp(self):
    """Tests help, which succeeds, and no arguments, which does not."""
    for arguments, expected_result in ((('--help',), 0), ((), 1)):
      result, _, stderr = self._RunTool(*arguments)
      self.assertEqual(result, expected_result)
      self.assertIn('Available recipes', stderr)

  def testUnknownRecipe(self):
    """Tests a recipe that does not exist."""
    with self.assertLogs(dftimewolf_recipes.logger, level='ERROR') as logs:
      result, _, stderr = self._RunTool('unknown')

    self.assertEqual(result, 1)
    self.assertIn('Recipe unknown not found', logs.output[0])
    self.assertIn('Available recipes', stderr)

  def testSetUpError(self):
    """Tests that an error before the run gives 1."""
    test_lib.ReplaceAttribute(
        self, dftimewolf_recipes.DFTimewolfTool, 'ApplyArgs',
        test_lib.Recorder(ValueError('bad arguments')))

    with self.assertLogs(dftimewolf_recipes.logger, level='CRITICAL') as logs:
      result, _, _ = self._RunTool('greeting', 'Wolf')

    self.assertEqual(result, 1)
    self.assertIn('bad arguments', logs.output[0])

  def testMain(self):
    """Tests that Main sets up logging and runs the tool."""
    setup_logging = test_lib.Recorder()
    test_lib.ReplaceAttribute(
        self, dftimewolf_recipes, 'SetupLogging', setup_logging)
    test_lib.ReplaceAttribute(
        self, dftimewolf_recipes, 'RunTool', test_lib.Recorder(3))

    self.assertEqual(dftimewolf_recipes.Main(), 3)
    self.assertEqual(setup_logging.calls, [((), {'stdout_log': True})])

  def testSignalHandler(self):
    """Tests that the signal handler exits with 1."""
    stderr = io.StringIO()
    with contextlib.redirect_stderr(stderr):
      with self.assertRaises(SystemExit) as context:
        dftimewolf_recipes.SignalHandler(2, None)
    self.assertEqual(context.exception.code, 1)
    self.assertIn('bailing', stderr.getvalue())


class SetupLoggingTest(_LoggingTestCase):
  """Tests the handlers that SetupLogging creates."""

  def testFileOnly(self):
    """Tests that only a file is used without stdout logging."""
    dftimewolf_recipes.SetupLogging()

    handlers = dftimewolf_recipes.logger.handlers
    self.assertEqual([type(item) for item in handlers], [logging.FileHandler])
    self.assertEqual(handlers[0].level, logging.DEBUG)

  def testDebugEnvironment(self):
    """Tests the level of the console with and without debugging."""
    for value, expected_level in (('', logging.INFO), ('1', logging.DEBUG)):
      self._environ['DFTIMEWOLF_DEBUG'] = value
      with contextlib.redirect_stdout(io.StringIO()) as stdout:
        dftimewolf_recipes.SetupLogging(True)
      self.assertEqual(
          dftimewolf_recipes.logger.handlers[1].level, expected_level)
      self.assertIn('Logging to stdout and', stdout.getvalue())
      self._CloseHandlers()


if __name__ == '__main__':
  absltest.main()
