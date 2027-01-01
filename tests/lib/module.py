#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Tests the SkipOnResumeIfComplete decorator of the base module."""

import unittest
from unittest import mock

from dftimewolf.lib import errors
from dftimewolf.lib import module
from tests.lib import modules_test_base
from tests.lib import test_lib


class _Copier(module.BaseModule):
  """A module with one decorated step, which counts its runs."""

  def __init__(self, *args, **kwargs):
    super().__init__(*args, **kwargs)
    self.runs = 0
    self.valid = True
    self.undone: list[str] = []

  def SetUp(self, *args, **kwargs) -> None:
    """Needs no set up."""

  def Process(self) -> None:
    """Has no process."""

  def _StillValid(self, result: str, name: str) -> bool:
    del result, name  # Unused.
    return self.valid

  def _Undo(self, result: str, name: str) -> None:
    del name  # Unused.
    self.undone.append(result)

  @module.SkipOnResumeIfComplete(still_valid=_StillValid, undo=_Undo)
  def Copy(self, name: str) -> str:
    """Returns the name of a new copy, or '' if the name is empty."""
    self.runs += 1
    return f'{name}-copy-{self.runs}' if name else ''


class SkipOnResumeIfCompleteTest(modules_test_base.ModuleTestBase):
  """Tests the SkipOnResumeIfComplete decorator."""

  _module: _Copier  # pyrefly: ignore[bad-override-mutable-attribute]

  def setUp(self):
    super().setUp()
    self._InitModule(_Copier)

  def testCliRunsEachCall(self):
    """Tests that a cache that keeps no resume keys runs each call."""
    self.assertEqual(self._module.Copy('disk'), 'disk-copy-1')
    self.assertEqual(self._module.Copy('disk'), 'disk-copy-2')

    self._ResumeModule()
    self.assertEqual(self._module.Copy('disk'), 'disk-copy-1')

  def testResumeSkipsACompleteCall(self):
    """Tests that a resumed run skips a complete call while it is valid."""
    self._KeepResumeKeys()
    self.assertEqual(self._module.Copy('disk'), 'disk-copy-1')

    self._ResumeModule()
    self.assertEqual(self._module.Copy('disk'), 'disk-copy-1')
    self.assertEqual(self._module.Copy('other'), 'other-copy-1')
    self.assertEqual(self._module.runs, 1)

    self._module.valid = False
    self.assertEqual(self._module.Copy('disk'), 'disk-copy-2')

  def testFalseResultIsNotRecorded(self):
    """Tests that a resumed run repeats a call that returned a false result."""
    self._KeepResumeKeys()
    self.assertEqual(self._module.Copy(''), '')

    self._ResumeModule()
    self.assertEqual(self._module.Copy(''), '')
    self.assertEqual(self._module.runs, 1)

  def testFailedRecordUndoesTheCall(self):
    """Tests that a failed record undoes the call and stops the module."""
    self._KeepResumeKeys()
    self.enter_context(
        mock.patch.object(self._cache, 'AddToCache',
                          side_effect=errors.DFTimewolfError('No record')))

    with self.assertRaisesRegex(errors.DFTimewolfError, 'No record'):
      self._module.Copy('disk')
    self.assertEqual(self._module.undone, ['disk-copy-1'])


class BaseModuleTest(modules_test_base.ModuleTestBase):
  """Tests methods of BaseModule."""

  _module: _Copier  # pyrefly: ignore[bad-override-mutable-attribute]

  def setUp(self):
    super().setUp()
    self._InitModule(_Copier)

  def testLogTelemetryNotStrings(self):
    """Tests that keys and values of telemetry must be strings."""
    with self.assertRaisesRegex(ValueError, 'keys must be strings'):
      self._module.LogTelemetry({1: 'value'})  # pyrefly: ignore[bad-argument-type]
    with self.assertRaisesRegex(ValueError, 'values must be strings'):
      self._module.LogTelemetry({'key': 1})  # pyrefly: ignore[bad-argument-type]
    self.assertEqual(self._telemetry.method_calls, [])

  def testCleanUp(self):
    """Tests that CleanUp publishes nothing."""
    self._module.CleanUp()
    self.assertEqual(self.messages, [])

  def testUnserializableArguments(self):
    """Tests that arguments that JSON cannot hold need a key function."""
    self._KeepResumeKeys()
    with self.assertRaisesRegex(TypeError, 'give SkipOnResumeIfComplete a key'):
      self._module.Copy(object())  # pyrefly: ignore[bad-argument-type]
    self.assertEqual(self._module.runs, 0)

  def testFailedUndo(self):
    """Tests that the record error is raised if the undo also fails."""
    self._KeepResumeKeys()
    test_lib.ReplaceAttribute(
        self, self._cache, 'AddToCache',
        test_lib.Recorder(errors.DFTimewolfError('No record')))
    test_lib.ReplaceAttribute(
        self, self._module, 'undone', None)  # append() now raises.

    with self.assertLogs(self._module.logger, level='ERROR') as logs:
      with self.assertRaisesRegex(errors.DFTimewolfError, 'No record'):
        self._module.Copy('disk')

    self.assertIn('Cannot undo Copy', logs.output[0])


if __name__ == '__main__':
  unittest.main()
