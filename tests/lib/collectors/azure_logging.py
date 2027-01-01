#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Tests the Azure logging collector."""


import types
import unittest
from unittest import mock

from absl.testing import parameterized
from azure.core import exceptions as az_exceptions
from libcloudforensics import errors as lcf_errors

from dftimewolf.lib.collectors import azure_logging
from dftimewolf.lib.containers import containers
from dftimewolf.lib import errors
from tests.lib import modules_test_base
from tests.lib import test_lib


class AzureLogging(modules_test_base.ModuleTestBase):
  """Tests for the Azure logging collector."""

  _module: azure_logging.AzureLogsCollector  # pyrefly: ignore[bad-override-mutable-attribute]

  def setUp(self):
    self._InitModule(azure_logging.AzureLogsCollector)
    super().setUp()

  # pylint: disable=protected-access
  def testSetup(self):
    """Tests that attributes are properly set during setup."""
    self._module.SetUp(
        subscription_id='55c5ff71-b3e2-450d-89da-cb12c1a38d87',
        filter_expression='eventTimestamp ge \'2022-02-01\'',
        profile_name='profile1')
    self.assertEqual(
        self._module._subscription_id,
        '55c5ff71-b3e2-450d-89da-cb12c1a38d87')
    self.assertEqual(
        self._module._filter_expression,
        'eventTimestamp ge \'2022-02-01\'')
    self.assertEqual(
        self._module._profile_name, 'profile1')

  @mock.patch('libcloudforensics.providers.azure.internal.common.GetCredentials')  # pylint: disable=line-too-long
  @mock.patch('azure.mgmt.monitor.MonitorManagementClient')
  def testProcess(self, mock_monitor, mock_credentials):
    """Tests that the Azure monitor client is called with the correct args."""

    # Create mock objects with required attributes - not mocking Azure objects
    # directly as this leads to frail mocks based on version-dependent package
    # names like azure.mgmt.monitor.v2015_04_01.models._models_py3.EventData.
    mock_monitor_client = mock.MagicMock(spec=['activity_logs'])
    mock_activity_logs_client = mock.MagicMock(spec=['list'])
    mock_event_data = mock.MagicMock(spec=['as_dict'])

    mock_monitor_client.activity_logs = mock_activity_logs_client
    mock_activity_logs_client.list.return_value = iter([mock_event_data])
    mock_event_data.as_dict.return_value = {'log_entry': 1}

    mock_monitor.return_value = mock_monitor_client
    mock_credentials.return_value = ('_', 'Credentials')

    self._module.SetUp(
        subscription_id='55c5ff71-b3e2-450d-89da-cb12c1a38d87',
        filter_expression='eventTimestamp ge \'2022-02-01\'')
    self._ProcessModule()

    mock_monitor.assert_called_with(
        'Credentials', '55c5ff71-b3e2-450d-89da-cb12c1a38d87')
    mock_activity_logs_client.list.assert_called_with(
        filter='eventTimestamp ge \'2022-02-01\'')

    azure_containers = self._module.GetContainers(containers.File)
    self.assertTrue(azure_containers)
    self.assertEqual(azure_containers[0].name, 'AzureLogsCollector result')

    # Ensure DFTimewolfError is raised when creds aren't found.
    mock_credentials.side_effect = FileNotFoundError
    with self.assertRaises(errors.DFTimewolfError):
      self._ProcessModule()
    mock_credentials.side_effect = None

    # Ensure DFTimewolfError is raised when Azure libs raise an exception.
    mock_activity_logs_client.list.side_effect = (
        az_exceptions.HttpResponseError)
    with self.assertRaises(errors.DFTimewolfError):
      self._ProcessModule()


def _HttpResponseError(status_code):
  """Returns an Azure HTTP error with a status code."""
  error = az_exceptions.HttpResponseError(message='http error')
  error.status_code = status_code
  return error


class AzureLogsCollectorErrorTest(modules_test_base.ModuleTestBase):
  """Tests errors of the Azure logs collector."""

  def setUp(self):
    super().setUp()
    self._InitModule(azure_logging.AzureLogsCollector)
    test_lib.UseTemporaryDirectory(self)

  @parameterized.named_parameters(
      ('credentials',
       lcf_errors.CredentialsConfigurationError('no credentials', __name__),
       'Ensure credentials', 'no credentials'),
      ('authentication', az_exceptions.ClientAuthenticationError('denied'),
       'Ensure credentials', 'denied'),
      ('bad_request', _HttpResponseError(400), 'Badly formed', 'http error'),
      ('forbidden', _HttpResponseError(403), 'permissions', 'http error'),
      ('not_found', _HttpResponseError(404), 'Resource not found',
       'http error'))
  def testProcessError(self, error, hint, expected_message):
    """Tests that errors are explained and raised."""
    test_lib.ReplaceAttribute(
        self, azure_logging, 'lcf_common',
        types.SimpleNamespace(GetCredentials=test_lib.Recorder(error)))
    self._module.SetUp('subscription', 'filter')

    with self.assertRaisesRegex(errors.DFTimewolfError, expected_message):
      self._module.Process()

    self.assertEqual(len(self.messages), 2)
    self.assertIn(hint, self.messages[0].message)
    self.assertEqual(self._DownstreamGetContainer(containers.File), [])


if __name__ == '__main__':
  unittest.main()
