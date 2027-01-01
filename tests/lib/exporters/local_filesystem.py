#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Tests the local filesystem exporter."""

import os
import shutil
import types
import unittest
from unittest import mock

from dftimewolf.lib import errors
from dftimewolf.lib.containers import containers
from dftimewolf.lib.exporters import local_filesystem
from tests.lib import modules_test_base
from tests.lib import test_lib


FAKE_PATHS = {
    '/fake/evidence_directory': ['file1', 'file2'],
    '/fake/evidence_file': None
}


def FakeIsDir(string):
  """Fake isdir function for mocking purposes."""
  return bool(FAKE_PATHS[string])


def FakeListDir(string):
  """Fake listdir function for mocking purposes."""
  return FAKE_PATHS[string]


class LocalFileSystemTest(modules_test_base.ModuleTestBase):
  """Tests for the local filesystem exporter."""

  _module: local_filesystem.LocalFilesystemCopy  # pyrefly: ignore[bad-override-mutable-attribute]

  def setUp(self):
    self._InitModule(local_filesystem.LocalFilesystemCopy)
    super().setUp()

  @mock.patch('shutil.copytree', autospec=True)
  @mock.patch('shutil.copy2')
  @mock.patch('os.path.isdir', side_effect=FakeIsDir)
  @mock.patch('os.listdir', side_effect=FakeListDir)
  @mock.patch('tempfile.mkdtemp')
  # pylint: disable=unused-argument
  def testProcessCopy(self,
                      mock_mkdtemp,
                      unused_mocklistdir,
                      unused_mockisdir,
                      mock_copy2,
                      mock_copytree):
    """Tests that the module processes input and copies correctly."""
    mock_copytree.return_value = '/fake/destination'
    mock_copy2.return_value = '/fake/destination'

    self._module.StoreContainer(containers.File(
        name='description', path='/fake/evidence_directory'))
    self._module.StoreContainer(containers.File(
        name='description2', path='/fake/evidence_file'))
    mock_mkdtemp.return_value = '/fake/destination'

    self._module.SetUp()
    self._ProcessModule()

    mock_copytree.assert_has_calls([
        mock.call('/fake/evidence_directory',
                  '/fake/destination/evidence_directory',
                  dirs_exist_ok=True)
    ])
    mock_copy2.assert_called_with('/fake/evidence_file', '/fake/destination')

  @mock.patch('dftimewolf.lib.utils.Compress')
  @mock.patch('tempfile.mkdtemp')
  def testProcessCompress(self, mock_mkdtemp, mock_compress):
    """Tests that the module processes input and compresses correctly."""
    self._module.StoreContainer(containers.File(
        name='description', path='/fake/evidence_directory'))
    self._module.StoreContainer(containers.File(
        name='description2', path='/fake/evidence_file'))
    mock_mkdtemp.return_value = '/fake/random'
    mock_compress.return_value = '/fake/tarball.tgz'
    self._module.SetUp(compress=True)
    self._ProcessModule()
    mock_compress.assert_has_calls([
        mock.call('/fake/evidence_directory', '/fake/random'),
        mock.call('/fake/evidence_file', '/fake/random'),
    ])

  @mock.patch('tempfile.mkdtemp')
  def testSetup(self, mock_mkdtemp):
    """Tests that the specified directory is used if created."""
    mock_mkdtemp.return_value = '/fake/random'
    self._module.SetUp()
    # pylint: disable=protected-access
    self.assertEqual(self._module._target_directory, '/fake/random')

  @mock.patch('os.path.isdir')
  @mock.patch('shutil.copytree')
  def testSetupError(self, mock_copytree, mock_isdir):
    """Tests that an error is generated if target_directory is unavailable."""
    mock_copytree.side_effect = OSError('FAKEERROR')
    mock_isdir.return_value = False
    self._module.StoreContainer(
        containers.File(name='blah', path='/sourcefile'))
    self._module.SetUp(target_directory="/nonexistent")
    with self.assertRaises(errors.DFTimewolfError):
      self._ProcessModule()

  @mock.patch('os.makedirs')
  def testSetupManualDir(self, mock_makedirs):
    """Tests that the specified directory is used if created."""
    mock_makedirs.return_value = True
    self._module.SetUp(target_directory='/nonexistent')
    # pylint: disable=protected-access
    self.assertEqual(self._module._target_directory, '/nonexistent')


class LocalFileSystemCopyErrorTest(modules_test_base.ModuleTestBase):
  """Tests copying real files, and errors of LocalFilesystemCopy."""

  _module: local_filesystem.LocalFilesystemCopy  # pyrefly: ignore[bad-override-mutable-attribute]

  def setUp(self):
    super().setUp()
    self._InitModule(local_filesystem.LocalFilesystemCopy)
    self._directory = test_lib.CreateTemporaryDirectory(self)
    self._source = os.path.join(self._directory, 'source')
    with open(self._source, 'wb') as file_object:
      file_object.write(b'data')

  def _Store(self, path):
    """Stores an input container."""
    self._UpstreamStoreContainer(containers.File('name', path))

  def testCopyError(self):
    """Tests a source that does not exist."""
    self._module.SetUp(self._directory)
    self._Store(os.path.join(self._directory, 'missing'))
    with self.assertRaisesRegex(
        errors.DFTimewolfError, 'Could not copy files to'):
      self._module.Process()
    self.assertEqual(self._DownstreamGetContainer(containers.File), [])

  def testCopySameFile(self):
    """Tests copying a file on itself, which only warns."""
    self._module.SetUp(self._directory)
    self._Store(self._source)
    with self.assertLogs(self._module.logger, level='WARNING') as logs:
      self._module.Process()
    self.assertIn('are the same file', logs.output[0])
    self.assertEqual(self._DownstreamGetContainer(containers.File), [])

  def testCopyTreeError(self):
    """Tests errors while a directory is copied."""
    test_lib.ReplaceAttribute(
        self, local_filesystem, 'shutil', types.SimpleNamespace(
            copytree=test_lib.Recorder(shutil.Error('partial copy')),
            Error=shutil.Error, SameFileError=shutil.SameFileError))
    self._module.SetUp(os.path.join(self._directory, 'target'))
    self._Store(self._directory)
    with self.assertRaisesRegex(errors.DFTimewolfError, 'partial copy'):
      self._module.Process()

  def testCompressError(self):
    """Tests a source that cannot be compressed."""
    self._module.SetUp(self._directory, compress=True)
    self._Store(os.path.join(self._directory, 'missing'))
    with self.assertRaisesRegex(
        errors.DFTimewolfError, 'while compressing directory'):
      self._module.Process()


if __name__ == '__main__':
  unittest.main()
