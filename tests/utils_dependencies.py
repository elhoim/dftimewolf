# -*- coding: utf-8 -*-
"""Tests for the dependency helper and the script that checks dependencies."""

import configparser
import contextlib
import io
import os
import runpy
import sys
import types
import unittest

from tests.lib import test_lib
from utils import dependencies


def _Definition(name, is_optional=False, version_property=None):
  """Returns a dependency definition."""
  definition = dependencies.DependencyDefinition(name)
  definition.is_optional = is_optional
  definition.version_property = version_property
  return definition


class _HelperTestCase(unittest.TestCase):
  """Base class that creates a DependencyHelper with given definitions."""

  # pylint: disable=protected-access

  def _CreateHelper(self, *definitions):
    """Creates a helper. The reader is replaced, as it needs Python < 3.12."""
    test_lib.ReplaceAttribute(
        self, dependencies.DependencyDefinitionReader, 'Read',
        lambda unused_reader, unused_file: iter(definitions))
    return dependencies.DependencyHelper(configuration_file=__file__)

  def _UseModules(self, helper, modules):
    """Makes the helper import modules from a dictionary."""
    test_lib.ReplaceAttribute(self, helper, '_ImportPythonModule', modules.get)

  def _Output(self, function, *args, **kwargs):
    """Returns the result and the printed lines of a function."""
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
      result = function(*args, **kwargs)
    return result, output.getvalue().split('\n')


class DependencyDefinitionTest(unittest.TestCase):
  """Tests the definition and the reading of configuration values."""

  def testDefaults(self):
    """Tests a new definition."""
    definition = dependencies.DependencyDefinition('name')
    self.assertEqual(definition.name, 'name')
    self.assertFalse(definition.is_optional)
    self.assertIsNone(definition.minimum_version)

  def testGetConfigValue(self):
    """Tests a value that exists and one that does not."""
    parser = configparser.RawConfigParser()
    parser.read_string('[section]\nrpm_name: package\n')
    reader = dependencies.DependencyDefinitionReader()
    # pylint: disable=protected-access
    self.assertEqual(
        reader._GetConfigValue(parser, 'section', 'rpm_name'), 'package')
    self.assertIsNone(reader._GetConfigValue(parser, 'section', 'dpkg_name'))


class DependencyHelperModuleTest(_HelperTestCase):
  """Tests the checks of single modules."""

  # pylint: disable=protected-access

  def testInitialize(self):
    """Tests that definitions are stored by name."""
    definition = _Definition('name')
    helper = self._CreateHelper(definition)
    self.assertEqual(helper.dependencies, {'name': definition})

  def testMissingConfiguration(self):
    """Tests that a missing configuration file raises."""
    directory = test_lib.CreateTemporaryDirectory(self)
    with self.assertRaises(FileNotFoundError):
      dependencies.DependencyHelper(os.path.join(directory, 'missing.ini'))

  def testImportPythonModule(self):
    """Tests top level, nested and missing modules."""
    helper = self._CreateHelper()
    self.assertIs(helper._ImportPythonModule('os'), os)
    self.assertIs(helper._ImportPythonModule('os.path'), os.path)
    self.assertIsNone(helper._ImportPythonModule('does_not_exist'))

  def testCheckPythonModule(self):
    """Tests a missing module, and one with and without a version."""
    helper = self._CreateHelper()
    self._UseModules(
        helper, {'found': types.SimpleNamespace(__version__='1.0')})
    self.assertEqual(
        helper._CheckPythonModule(_Definition('absent')),
        (False, 'missing: absent'))
    self.assertEqual(
        helper._CheckPythonModule(_Definition('found')), (True, 'found'))
    self.assertEqual(
        helper._CheckPythonModule(
            _Definition('found', version_property='__version__')),
        (True, 'found version: 1.0'))

  def testCheckPythonModuleVersion(self):
    """Tests how versions are read and compared."""
    helper = self._CreateHelper()
    test_cases = [
        ('1.2.3', None, None, True, 'm version: 1.2.3'),
        ('2.0.rc1', None, None, True, 'm version: 2.0'),
        ('1.10', '1.9', '1.10', True, 'm version: 1.10'),
        ('1.9', '1.10', None, False,
         'm version: 1.9 is too old, 1.10 or later required'),
        ('2.1', None, '2.0', False,
         'm version: 2.1 is too recent, 2.0 or earlier required'),
        ('1..2', None, None, False, 'unable to parse module version: m 1..2'),
        ('1.0', 'x', None, False, 'unable to parse minimum version: m x'),
        ('1.0', None, 'y', False, 'unable to parse maximum version: m y'),
        ('', None, None, False,
         'unable to determine version information for: m')]
    for version, minimum, maximum, result, message in test_cases:
      with self.subTest(version=version, minimum=minimum, maximum=maximum):
        module_object = types.SimpleNamespace(version=version)
        self.assertEqual(
            helper._CheckPythonModuleVersion(
                'm', module_object, 'version', minimum, maximum),
            (result, message))

  def testCheckPythonModuleVersionFunction(self):
    """Tests a version function that exists and one that does not."""
    helper = self._CreateHelper()
    module_object = types.SimpleNamespace(GetVersion=lambda: 20240101)
    self.assertEqual(
        helper._CheckPythonModuleVersion(
            'm', module_object, 'GetVersion()', None, None),
        (True, 'm version: 20240101'))
    self.assertFalse(
        helper._CheckPythonModuleVersion(
            'm', module_object, 'Other()', None, None)[0])

  def testCheckSQLite3(self):
    """Tests which module is used for SQLite."""
    helper = self._CreateHelper()
    new = types.SimpleNamespace(sqlite_version='3.40.0')
    old = types.SimpleNamespace(sqlite_version='3.7.7')

    self._UseModules(helper, {'sqlite3': old})
    self.assertEqual(
        helper._CheckSQLite3(),
        (False, 'sqlite3 version: 3.7.7 is too old, 3.7.8 or later required'))

    self._UseModules(helper, {'sqlite3': old, 'pysqlite2.dbapi2': new})
    self.assertEqual(
        helper._CheckSQLite3(), (True, 'pysqlite2.dbapi2 version: 3.40.0'))

    self._UseModules(helper, {})
    self.assertEqual(helper._CheckSQLite3(), (False, 'missing: sqlite3.'))


class DependencyHelperCheckTest(_HelperTestCase):
  """Tests the checks of all dependencies and their output."""

  # pylint: disable=protected-access

  def testCheckDependencies(self):
    """Tests failed, optional and found dependencies."""
    helper = self._CreateHelper(
        _Definition('found'), _Definition('absent'),
        _Definition('extra', is_optional=True), _Definition('sqlite3'))
    self._UseModules(helper, {
        'found': True,
        'sqlite3': types.SimpleNamespace(sqlite_version='3.40.0')})

    result, lines = self._Output(helper.CheckDependencies)

    self.assertFalse(result)
    self.assertEqual(lines, [
        'Checking availability and versions of dependencies.',
        '[FAILURE]\tmissing: absent',
        '[OPTIONAL]\tmissing: extra',
        '[OK]\t\tfound',
        '[OK]\t\tsqlite3 version: 3.40.0',
        '', ''])

  def testOptionalMissing(self):
    """Tests that a missing optional dependency does not fail the check."""
    helper = self._CreateHelper(_Definition('extra', is_optional=True))
    self._UseModules(helper, {})

    result, _ = self._Output(helper.CheckDependencies)

    self.assertTrue(result)

  def testBackportsLZMA(self):
    """Tests that backports.lzma is used if lzma is missing."""
    helper = self._CreateHelper(_Definition('lzma'))
    self._UseModules(helper, {'backports.lzma': True})

    result, lines = self._Output(
        helper.CheckDependencies, verbose_output=False)

    self.assertTrue(result)
    self.assertEqual(lines[1:], ['[OK]', '', ''])

  def testCheckTestDependencies(self):
    """Tests the dependencies of the tests."""
    helper = self._CreateHelper(_Definition('found'))
    self._UseModules(helper, {'found': True, 'tool': True})
    helper._test_dependencies = {'tool': _Definition('tool')}

    result, lines = self._Output(
        helper.CheckTestDependencies, verbose_output=False)
    self.assertTrue(result)
    self.assertEqual(lines.count('[OK]'), 2)

    helper._test_dependencies['absent'] = _Definition('absent')
    result, lines = self._Output(helper.CheckTestDependencies)
    self.assertFalse(result)
    self.assertIn('[FAILURE]\tmissing: absent', lines)
    self.assertIn('[OK]\t\ttool', lines)

  def testCheckTestDependenciesStops(self):
    """Tests that the tests are not checked if a dependency is missing."""
    helper = self._CreateHelper(_Definition('absent'))
    self._UseModules(helper, {})

    result, lines = self._Output(helper.CheckTestDependencies)

    self.assertFalse(result)
    self.assertNotIn(
        'Checking availability and versions of test dependencies.', lines)


class CheckDependenciesScriptTest(unittest.TestCase):
  """Tests the check_dependencies.py script."""

  def testMain(self):
    """Tests that the script checks the dependencies."""
    check = test_lib.Recorder(True)
    helper = test_lib.Recorder(
        types.SimpleNamespace(CheckDependencies=check))
    test_lib.ReplaceAttribute(self, dependencies, 'DependencyHelper', helper)
    test_lib.ReplaceAttribute(self, sys, 'path', list(sys.path))
    path = os.path.join(
        os.path.dirname(dependencies.__file__), 'check_dependencies.py')

    runpy.run_path(path, run_name='__main__')

    self.assertEqual(helper.calls, [((), {})])
    self.assertEqual(check.calls, [((), {})])
    self.assertEqual(sys.path[0], '.')


if __name__ == '__main__':
  unittest.main()
