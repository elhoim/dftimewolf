#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Tests the localplaso processor."""

import os
import re
import types
import unittest
from unittest import mock

from absl.testing import parameterized
import docker

from dftimewolf.lib import errors
from dftimewolf.lib.processors import localplaso
from dftimewolf.lib.containers import containers
from tests.lib import modules_test_base
from tests.lib import test_lib


class LocalPlasoTest(modules_test_base.ModuleTestBase):
  """Tests for the local Plaso processor."""

  _module: localplaso.LocalPlasoProcessor  # pyrefly: ignore[bad-override-mutable-attribute]

  def setUp(self):
    self._InitModule(localplaso.LocalPlasoProcessor)
    super().setUp()

  # pylint: disable=invalid-name
  @mock.patch('os.path.isfile')
  @mock.patch('subprocess.Popen')
  @mock.patch('docker.from_env')
  def testProcessing(self, mock_docker, mock_Popen, mock_exists):
    """Tests that the correct number of containers is added."""
    mock_popen_object = mock.Mock()
    mock_popen_object.communicate.return_value = (None, None)
    mock_popen_object.wait.return_value = False
    mock_Popen.return_value = mock_popen_object
    mock_exists.return_value = True
    mock_docker().images.get.side_effect = docker.errors.ImageNotFound(
        message="")

    self._module.StoreContainer(
        containers.File(name='test', path='/notexist/test'))
    self._module.SetUp(timezone='', use_docker=False)
    self._ProcessModule()
    mock_Popen.assert_called_once()
    args = mock_Popen.call_args[0][0]  # Get positional arguments of first call
    self.assertEqual(args[10], '/notexist/test')
    plaso_path = args[9]  # Dynamically generated path to the plaso file
    self.assertEqual(
        self._module.GetContainers(containers.File)[0].path,
        plaso_path)

  @mock.patch('docker.from_env')
  def testProcessingDockerized(self, mock_docker):
    """Tests that plaso processing is called using Docker."""
    mock_docker.return_value = mock.Mock()
    self._module.StoreContainer(
        containers.File(name='test', path='/notexist/test'))
    self._module.SetUp(timezone='', use_docker=True)
    self._ProcessModule()
    mock_docker().containers.run.assert_called_once()
    args = mock_docker().containers.run.call_args[1]
    # Get the plaso output file name, which was dynamically generated
    match = re.match(r".*/([a-z0-9]+\.plaso).*", args['command'])
    self.assertIsNotNone(match)
    self.assertRegex(
        self._module.GetContainers(containers.File)[0].path,
        f".*/{match.group(1)}")

  @mock.patch.dict('os.environ', {'PATH': '/fake/path:/fake/path/2'})
  @mock.patch('os.path.isfile')
  def testPlasoCheck(self, mock_exists):
    """Tests that a plaso executable is correctly located."""
    mock_exists.return_value = True
    # We're testing module internals here.
    # pylint: disable=protected-access
    self._module._DeterminePlasoPath()
    self.assertEqual(
        self._module._plaso_path, '/fake/path/log2timeline.py')

  @mock.patch('os.path.isfile')
  @mock.patch('docker.from_env')
  def testPlasoCheckFail(self, mock_docker, mock_exists):
    """Tests that SetUp fails when no plaso executable is found."""
    mock_exists.return_value = False
    mock_docker().images.get.side_effect = docker.errors.ImageNotFound(
        message="")
    with self.assertRaises(errors.DFTimewolfError) as error:
      self._module.SetUp(timezone='', use_docker=False)
    self.assertEqual((
        'Could not run log2timeline.py from PATH or a local Docker image. '
        'To fix: \n'
        '  "apt install plaso-tools" or '
        '"docker pull log2timeline/plaso:latest"'),
                     error.exception.message)


class LocalPlasoErrorTest(modules_test_base.ModuleTestBase):
  """Tests errors of the local Plaso processor."""

  _module: localplaso.LocalPlasoProcessor  # pyrefly: ignore[bad-override-mutable-attribute]

  # pylint: disable=protected-access

  def setUp(self):
    super().setUp()
    self._InitModule(localplaso.LocalPlasoProcessor)
    test_lib.UseTemporaryDirectory(self)

  def _UseDocker(self, result):
    """Makes an image lookup return or raise the result."""
    images = types.SimpleNamespace(get=test_lib.Recorder(result))
    test_lib.ReplaceAttribute(
        self, localplaso, 'docker', types.SimpleNamespace(
            errors=docker.errors,
            from_env=lambda: types.SimpleNamespace(images=images)))

  def testCheckDockerImage(self):
    """Tests an image that exists, and a Docker error."""
    self._UseDocker('image')
    self.assertTrue(self._module._CheckDockerImage())

    self._UseDocker(docker.errors.DockerException('no daemon'))
    with self.assertLogs(self._module.logger, level='WARNING') as logs:
      self.assertFalse(self._module._CheckDockerImage())
    self.assertIn('Docker error: no daemon', logs.output[0])

  def testSetUpMissingImage(self):
    """Tests that a missing image raises."""
    self._UseDocker(docker.errors.ImageNotFound('missing'))
    with self.assertRaisesRegex(errors.DFTimewolfError, 'not found. To fix'):
      self._module.SetUp('', True)

  def testDeterminePlasoPathNotFound(self):
    """Tests a PATH without log2timeline."""
    directory = test_lib.CreateTemporaryDirectory(self)
    test_lib.ReplaceAttribute(self, localplaso, 'os', types.SimpleNamespace(
        environ={'PATH': directory}, pathsep=os.pathsep, path=os.path))
    self.assertFalse(self._module._DeterminePlasoPath())

  def _UsePopen(self, result):
    """Makes Popen return a process, or raise the error."""
    popen = test_lib.Recorder(result)
    test_lib.ReplaceAttribute(
        self, localplaso, 'subprocess',
        types.SimpleNamespace(Popen=popen, PIPE=-1))
    return popen

  @parameterized.named_parameters(
      ('not_started', OSError('cannot execute'), 'cannot execute'),
      ('failed', types.SimpleNamespace(
          communicate=lambda: (b'', b'boom'), wait=lambda: 1),
       'The log2timeline command plaso failed: .*boom'))
  def testLocalPlasoRunError(self, result, expected_message):
    """Tests a process that cannot start, or that fails."""
    self._UsePopen(result)
    with self.assertRaisesRegex(errors.DFTimewolfError, expected_message):
      self._module._LocalPlasoRun(['plaso'])

  def testProcessDirectory(self):
    """Tests a directory with a time zone."""
    popen = self._UsePopen(types.SimpleNamespace(
        communicate=lambda: (b'', b''), wait=lambda: 0))
    test_lib.ReplaceAttribute(
        self, self._module, '_DeterminePlasoPath', test_lib.Recorder(True))
    self._UpstreamStoreContainer(containers.Directory('name', '/directory'))
    self._module.SetUp('Europe/Paris', False)

    self._module.Process()

    command = popen.calls[0][0][0]
    self.assertEqual(
        command[1:6], ['-q', '--status_view', 'none', '-z', 'Europe/Paris'])
    self.assertEqual(command[-1], '/directory')
    self.assertEqual(
        # pyrefly: ignore[missing-attribute]
        [item.name for item in self._DownstreamGetContainer(containers.File)],
        ['name'])


if __name__ == '__main__':
  unittest.main()
