#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Tests the local filesystem collector."""

import os
import unittest
from unittest import mock

from dftimewolf.lib import errors
from dftimewolf.lib.collectors import filesystem
from dftimewolf.lib.containers import containers
from tests.lib import modules_test_base
from tests.lib import test_lib


class LocalFileSystemTest(modules_test_base.ModuleTestBase):
  """Tests for the local filesystem collector."""

  def setUp(self):
    self._InitModule(filesystem.FilesystemCollector)
    super().setUp()

  @mock.patch('os.path.exists')
  def testOutput(self, mock_exists):
    """Tests that the module output is consistent with the input."""
    fake_paths = '/fake/path/1,/fake/path/2'
    self._module.SetUp(paths=fake_paths)
    mock_exists.return_value = True
    self._ProcessModule()
    files = self._module.GetContainers(containers.File)
    self.assertEqual(files[0].path, '/fake/path/1')
    self.assertEqual(files[0].name, '1')
    self.assertEqual(files[1].path, '/fake/path/2')
    self.assertEqual(files[1].name, '2')


class FilesystemCollectorPathsTest(modules_test_base.ModuleTestBase):
  """Tests paths that do not exist."""

  def setUp(self):
    super().setUp()
    self._InitModule(filesystem.FilesystemCollector)
    self._directory = test_lib.CreateTemporaryDirectory(self)

  def testSomeMissing(self):
    """Tests that missing paths are skipped with a warning."""
    missing = os.path.join(self._directory, 'missing')
    self._module.SetUp(paths=f'{missing:s}, {self._directory:s}')

    with self.assertLogs(self._module.logger, level='WARNING') as logs:
      self._ProcessModule()

    self.assertIn('does not exist', logs.output[0])
    files = self._DownstreamGetContainer(containers.File)
    # pyrefly: ignore[missing-attribute]
    self.assertEqual([item.path for item in files], [self._directory])

  def testAllMissing(self):
    """Tests that no existing path raises."""
    self._module.SetUp(paths=os.path.join(self._directory, 'missing'))
    with self.assertRaisesRegex(errors.DFTimewolfError, 'No valid paths'):
      self._module.Process()
    self.assertEqual(self._DownstreamGetContainer(containers.File), [])


if __name__ == '__main__':
  unittest.main()
