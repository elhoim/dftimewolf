# -*- coding: utf-8 -*-
"""Tests for the cloud token module."""

import subprocess
import unittest

from botocore import exceptions as boto_exceptions

from dftimewolf.lib import errors
from dftimewolf.lib.preflights import cloud_token
from tests.lib import modules_test_base
from tests.lib import test_lib


class _BotoSession(object):
  """A boto3 session stub, which has a client that records its use."""

  def __init__(self, error: Exception | None = None):
    self.profiles: list[str] = []
    self.services: list[str] = []
    self.get_caller_identity = test_lib.Recorder(error or {})

  # pylint: disable-next=invalid-name
  def Session(self, profile_name: str) -> '_BotoSession':
    """Stands in for boto3.session.Session."""
    self.profiles.append(profile_name)
    return self

  def client(self, service: str) -> '_BotoSession':  # pylint: disable=invalid-name
    """Stands in for Session.client."""
    self.services.append(service)
    return self


class GCPTokenCheckTest(modules_test_base.ModuleTestBase):
  """Tests the GCPTokenCheck preflight."""

  def setUp(self):
    super().setUp()
    self._InitModule(cloud_token.GCPTokenCheck)
    self._check_output = test_lib.Recorder(b'token')
    test_lib.ReplaceAttribute(
        self, cloud_token.subprocess, 'check_output', self._check_output)
    self._which = test_lib.Recorder('/path/gcloud')
    test_lib.ReplaceAttribute(self, cloud_token.shutil, 'which', self._which)

  def testSetUp(self):
    """Tests that SetUp asks gcloud for an access token."""
    self._module.SetUp('project')
    self._ProcessModule()
    self._module.CleanUp()

    self.assertEqual(self._check_output.calls, [((
        ['/path/gcloud', 'auth', 'application-default', 'print-access-token',
         '--project', 'project'],), {})])
    self._AssertNoErrors()

  def testSetUpWithoutProject(self):
    """Tests that SetUp does nothing without a project."""
    self._module.SetUp('')
    self.assertEqual(self._which.calls, [])
    self.assertEqual(self._check_output.calls, [])

  def testSetUpWithoutGcloud(self):
    """Tests that SetUp fails if gcloud is not installed."""
    test_lib.ReplaceAttribute(
        self, cloud_token.shutil, 'which', test_lib.Recorder(None))
    with self.assertRaisesRegex(
        errors.DFTimewolfError, 'Could not find path to gcloud'):
      self._module.SetUp('project')
    self.assertEqual(self._check_output.calls, [])

  def testSetUpInvalidCredentials(self):
    """Tests that SetUp fails if gcloud fails."""
    test_lib.ReplaceAttribute(
        self, cloud_token.subprocess, 'check_output',
        test_lib.Recorder(subprocess.CalledProcessError(1, 'gcloud')))
    with self.assertRaisesRegex(
        errors.DFTimewolfError, 'application credentials are invalid'):
      self._module.SetUp('project')


class AWSAccountCheckTest(modules_test_base.ModuleTestBase):
  """Tests the AWSAccountCheck preflight."""

  def setUp(self):
    super().setUp()
    self._InitModule(cloud_token.AWSAccountCheck)

  def _SetUpWithSession(self, session: _BotoSession) -> None:
    """Runs SetUp with a boto3 session stub."""
    test_lib.ReplaceAttribute(self, cloud_token, 'boto_session', session)
    self._module.SetUp('profile')

  def testSetUp(self):
    """Tests that SetUp calls the security token service."""
    session = _BotoSession()
    self._SetUpWithSession(session)
    self._ProcessModule()
    self._module.CleanUp()

    self.assertEqual(session.profiles, ['profile'])
    self.assertEqual(session.services, ['sts'])
    self.assertEqual(len(session.get_caller_identity.calls), 1)
    self._AssertNoErrors()

  def testSetUpProfileNotFound(self):
    """Tests that SetUp fails if the profile does not exist."""
    session = _BotoSession(boto_exceptions.ProfileNotFound(profile='profile'))
    with self.assertRaisesRegex(errors.DFTimewolfError, 'Profile not found'):
      self._SetUpWithSession(session)

  def testSetUpNoCredentials(self):
    """Tests that SetUp fails if there are no credentials."""
    session = _BotoSession(boto_exceptions.NoCredentialsError())
    with self.assertRaisesRegex(
        errors.DFTimewolfError, 'authentication is not configured'):
      self._SetUpWithSession(session)


if __name__ == '__main__':
  unittest.main()
