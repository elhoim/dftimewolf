#!/usr/bin/env python
"""Tests the Workspace audit collector."""

import json
import os
import types
from unittest import mock
import unittest
import datetime

from google.auth.exceptions import RefreshError

from dftimewolf.lib import errors
from dftimewolf.lib.collectors import workspace_audit
from dftimewolf.lib.containers import containers
from tests.lib import modules_test_base
from tests.lib import test_lib


class WorkspaceAuditCollectorTest(unittest.TestCase):
  """Tests for the Workspace audit collector."""

  def setUp(self):
    self.ws_collector = workspace_audit.WorkspaceAuditCollector(
        name='',
        cache_=mock.MagicMock(),
        container_manager_=mock.MagicMock(),
        telemetry_=mock.MagicMock(),
        publish_message_callback=mock.MagicMock())

  def testInitialization(self):
    """Tests that the collector can be initialized."""
    self.assertIsNotNone(self.ws_collector)

  @mock.patch.object(workspace_audit.WorkspaceAuditCollector, '_GetCredentials')
  @mock.patch.object(workspace_audit, 'datetime')
  def testSetUpDates(self, mock_datetime, unused_mock_get_credentials):
    """Tests that an exception is raised if the start time is too old."""

    # freeze time to 2023-01-01
    mock_datetime.datetime.now.return_value = datetime.datetime(
      2023, 1, 1, tzinfo=datetime.timezone.utc)
    mock_datetime.datetime.fromisoformat = datetime.datetime.fromisoformat
    mock_datetime.timedelta = datetime.timedelta

    # Assert that set up with old date fails
    with self.assertRaises(errors.DFTimewolfError) as error:
      self.ws_collector.SetUp(
        application_name='test',
        filter_expression='test',
        user_key='test',
        # This is > 6mo before 2023-01-01
        start_time=datetime.datetime(
            2022, 1,  1, 0, 0, 0, tzinfo=datetime.timezone.utc),
        end_time=datetime.datetime
        (2023, 1, 1, 0, 0, 0, tzinfo=datetime.timezone.utc)
      )
    self.assertEqual(
      error.exception.message,
      'Maximum gWorkspace retention is 6 months. Please choose a more recent '
      'start date (Earliest: 2022-07-05T00:00:00Z).')


class _Credentials(object):
  """An OAuth credentials stub."""

  def __init__(self, valid=True, expired=False, refresh_token=None):
    self.valid = valid
    self.expired = expired
    self.refresh_token = refresh_token
    self.refresh = test_lib.Recorder()

  def to_json(self):  # pylint: disable=invalid-name
    """Stands in for Credentials.to_json."""
    return '{"token": "saved"}'


class _AuditResource(object):
  """An audit API resource stub, which returns one response per page."""

  def __init__(self, *responses):
    self._responses = list(responses)
    self.list = test_lib.Recorder(self)
    self.requests = 0

  def activities(self):  # pylint: disable=invalid-name
    """Stands in for Resource.activities."""
    return self

  def execute(self):  # pylint: disable=invalid-name
    """Stands in for HttpRequest.execute."""
    response = self._responses[self.requests]
    self.requests += 1
    if isinstance(response, Exception):
      raise response
    return response

  def list_next(self, _request, _response):  # pylint: disable=invalid-name
    """Stands in for Resource.list_next."""
    return self if self.requests < len(self._responses) else None


class WorkspaceAuditCredentialsTest(modules_test_base.ModuleTestBase):
  """Tests how the Workspace audit collector gets credentials."""

  # pyrefly: ignore[bad-override-mutable-attribute]
  _module: workspace_audit.WorkspaceAuditCollector

  def setUp(self):
    super().setUp()
    self._InitModule(workspace_audit.WorkspaceAuditCollector)
    self._home = test_lib.CreateTemporaryDirectory(self)
    test_lib.ReplaceAttribute(
        self, workspace_audit.os.path, 'expanduser',
        lambda unused_path: self._home)
    self._credentials_path = os.path.join(
        self._home, '.dftimewolf_workspace_credentials.json')
    self._secrets_path = os.path.join(
        self._home, '.dftimewolf_workspace_client_secret.json')

  def _Write(self, path):
    """Writes an empty JSON file."""
    with open(path, 'w', encoding='utf-8') as file_object:
      file_object.write('{}')

  def _UseStoredCredentials(self, credentials):
    """Makes the credentials file load as the given credentials."""
    self._Write(self._credentials_path)
    loader = test_lib.Recorder(credentials)
    test_lib.ReplaceAttribute(
        self, workspace_audit, 'oauth2_credentials',
        types.SimpleNamespace(Credentials=types.SimpleNamespace(
            from_authorized_user_file=loader)))
    return loader

  def _GetCredentials(self):
    """Calls the method under test."""
    return self._module._GetCredentials()  # pylint: disable=protected-access

  def _ReadCredentialsFile(self):
    """Reads the credentials file."""
    with open(self._credentials_path, encoding='utf-8') as file_object:
      return json.load(file_object)

  def testStoredCredentials(self):
    """Tests that valid stored credentials are used."""
    credentials = _Credentials()
    loader = self._UseStoredCredentials(credentials)

    self.assertIs(self._GetCredentials(), credentials)
    self.assertEqual(
        loader.calls,
        [((self._credentials_path, self._module.SCOPES), {})])
    self.assertEqual(self._ReadCredentialsFile(), {})

  def testExpiredCredentials(self):
    """Tests that expired credentials are refreshed and saved."""
    credentials = _Credentials(valid=False, expired=True, refresh_token='t')
    self._UseStoredCredentials(credentials)

    self.assertIs(self._GetCredentials(), credentials)
    self.assertEqual(len(credentials.refresh.calls), 1)
    self.assertEqual(self._ReadCredentialsFile(), {'token': 'saved'})

  def testNewCredentials(self):
    """Tests the authorization flow with a client secret file."""
    self._Write(self._secrets_path)
    credentials = _Credentials()
    flow = types.SimpleNamespace(
        run_local_server=test_lib.Recorder(credentials))
    factory = test_lib.Recorder(flow)
    test_lib.ReplaceAttribute(
        self, workspace_audit, 'InstalledAppFlow',
        types.SimpleNamespace(from_client_secrets_file=factory))

    self.assertIs(self._GetCredentials(), credentials)
    self.assertEqual(
        factory.calls, [((self._secrets_path, self._module.SCOPES), {})])
    self.assertEqual(self._ReadCredentialsFile(), {'token': 'saved'})

  def testNoClientSecret(self):
    """Tests that a missing client secret file raises."""
    with self.assertRaisesRegex(
        errors.DFTimewolfError, 'No OAuth application credentials'):
      self._GetCredentials()
    self.assertFalse(os.path.exists(self._credentials_path))


class WorkspaceAuditProcessTest(modules_test_base.ModuleTestBase):
  """Tests processing of the Workspace audit collector."""

  # pyrefly: ignore[bad-override-mutable-attribute]
  _module: workspace_audit.WorkspaceAuditCollector

  def setUp(self):
    super().setUp()
    self._InitModule(workspace_audit.WorkspaceAuditCollector)
    test_lib.UseTemporaryDirectory(self)
    test_lib.ReplaceAttribute(
        self, self._module, '_GetCredentials',
        test_lib.Recorder('credentials'))

  def _UseResource(self, resource):
    """Makes the discovery library build the given resource."""
    build = test_lib.Recorder(resource)
    test_lib.ReplaceAttribute(
        self, workspace_audit, 'discovery',
        types.SimpleNamespace(build=build))
    return build

  def testProcess(self):
    """Tests that all pages of records are written."""
    now = datetime.datetime.now(tz=datetime.timezone.utc)
    start = now - datetime.timedelta(days=2)
    end = now - datetime.timedelta(days=1)
    resource = _AuditResource({'items': [{'id': 1}]}, {'items': [{'id': 2}]})
    build = self._UseResource(resource)
    self._module.SetUp('meet', 'abc-def-ghi', 'user', start, end)

    self._ProcessModule()

    self.assertEqual(build.calls, [
        (('admin', 'reports_v1'), {'credentials': 'credentials'})])
    self.assertEqual(resource.list.calls, [((), {
        'userKey': 'user', 'applicationName': 'meet',
        'filters': 'abcdefghi',
        'startTime': start.strftime('%Y-%m-%dT%H:%M:%SZ'),
        'endTime': end.strftime('%Y-%m-%dT%H:%M:%SZ')})])
    logs = self._DownstreamGetContainer(containers.WorkspaceLogs)
    self.assertEqual(len(logs), 1)
    self.assertEqual(
        # pyrefly: ignore[missing-attribute]
        (logs[0].application_name, logs[0].filter_expression,
         # pyrefly: ignore[missing-attribute]
         logs[0].user_key, logs[0].start_time, logs[0].end_time),
        ('meet', 'abcdefghi', 'user', start, end))
    # pyrefly: ignore[missing-attribute]
    with open(logs[0].path, encoding='utf-8') as file_object:
      self.assertEqual(
          [json.loads(line) for line in file_object], [{'id': 1}, {'id': 2}])

  def testProcessWithoutOptions(self):
    """Tests a request without a filter and time range."""
    resource = _AuditResource({})
    self._UseResource(resource)
    # pyrefly: ignore[bad-argument-type]
    self._module.SetUp('drive', '', 'all', None, None)

    self._ProcessModule()

    self.assertEqual(resource.list.calls, [
        ((), {'userKey': 'all', 'applicationName': 'drive'})])

  def testProcessRefreshError(self):
    """Tests that an authentication error raises."""
    self._UseResource(_AuditResource(RefreshError('expired token')))
    # pyrefly: ignore[bad-argument-type]
    self._module.SetUp('drive', '', 'all', None, None)

    with self.assertRaisesRegex(errors.DFTimewolfError, 'expired token'):
      self._module.Process()
    self.assertIn('gcloud auth application-default', self.messages[0].message)
    self.assertEqual(
        self._DownstreamGetContainer(containers.WorkspaceLogs), [])


if __name__ == '__main__':
  unittest.main()
