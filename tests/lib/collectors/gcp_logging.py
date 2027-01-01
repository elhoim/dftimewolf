# -*- coding: utf-8 -*-
"""Tests for the gcp logging module."""

import datetime
import json
import types
import unittest

from absl.testing import parameterized
from google.api_core import exceptions as google_api_exceptions
from google.auth import exceptions as google_auth_exceptions
from google.cloud.logging_v2 import entries
from googleapiclient.errors import HttpError

from dftimewolf.lib import errors
from dftimewolf.lib.collectors import gcp_logging
from dftimewolf.lib.containers import containers
from tests.lib import modules_test_base
from tests.lib import test_lib


class _Entry(object):
  """A log entry stub."""

  def __init__(self, value):
    self._value = value

  def to_api_repr(self):  # pylint: disable=invalid-name
    """Stands in for LogEntry.to_api_repr."""
    return {'value': self._value}


class _LoggingClient(object):
  """A logging client stub, which returns one result per query."""

  def __init__(self, *results):
    self.list_entries = test_lib.Recorder(*results)


def _RateLimitedEntries():
  """Yields one entry, and then exceeds the quota."""
  yield _Entry('partial')
  raise google_api_exceptions.TooManyRequests('quota')


class GCPLogsCollectorTest(modules_test_base.ModuleTestBase):
  """Tests the GCPLogsCollector."""

  # pyrefly: ignore[bad-override-mutable-attribute]
  _module: gcp_logging.GCPLogsCollector

  def setUp(self):
    super().setUp()
    self._InitModule(gcp_logging.GCPLogsCollector)
    test_lib.UseTemporaryDirectory(self)
    self._sleep = test_lib.Recorder()
    test_lib.ReplaceAttribute(
        self, gcp_logging, 'time', types.SimpleNamespace(sleep=self._sleep))

  def _UseClients(self, *clients):
    """Makes the logging library create the given clients."""
    factory = test_lib.Recorder(*clients)
    test_lib.ReplaceAttribute(
        self, gcp_logging, 'logging',
        types.SimpleNamespace(Client=factory, DESCENDING='timestamp desc'))
    return factory

  def _SetUpModule(self, backoff=False, project_name='project', delay='0'):
    """Sets up the module without a time range."""
    # pyrefly: ignore[bad-argument-type]
    self._module.SetUp(project_name, 'filter', backoff, delay, None, None)

  def _ReadOutput(self):
    """Returns the entries of the file in the output container."""
    files = self._DownstreamGetContainer(containers.File)
    self.assertEqual(len(files), 1)
    # pyrefly: ignore[missing-attribute]
    self.assertEqual(files[0].name, 'filter')
    # pyrefly: ignore[missing-attribute]
    with open(files[0].path, encoding='utf-8') as file_object:
      return [json.loads(line) for line in file_object]

  def testProtobufEntryToAPIRepr(self):
    """Tests that a ProtobufEntry keeps its payload."""
    entry = entries.ProtobufEntry(
        log_name='projects/p/logs/l', payload={'key': 'value'})
    self.assertEqual(entry.to_api_repr()['protoPayload'], {'key': 'value'})

  def testSetUpTimeRange(self):
    """Tests that the times replace the placeholders of the filter."""
    start = datetime.datetime(2024, 1, 2, tzinfo=datetime.timezone.utc)
    end = datetime.datetime(2024, 1, 3, tzinfo=datetime.timezone.utc)
    self._module.SetUp(
        'project', '<START_TIME> <END_TIME>', True, '3', start, end)

    self.assertEqual(
        self._module._filter_expression,  # pylint: disable=protected-access
        '2024-01-02T00:00:00+0000 2024-01-03T00:00:00+0000')

    with self.assertRaisesRegex(errors.DFTimewolfError, 'must be before'):
      self._module.SetUp('project', '', False, '0', end, start)

  def testProcess(self):
    """Tests that the entries are written to a file."""
    client = _LoggingClient([_Entry(1), _Entry(2)])
    factory = self._UseClients(client)
    self._SetUpModule()

    self._ProcessModule()

    self.assertEqual(self._ReadOutput(), [{'value': 1}, {'value': 2}])
    self.assertEqual(
        factory.calls, [((), {'_use_grpc': False, 'project': 'project'})])
    self.assertEqual(client.list_entries.calls, [((), {
        'order_by': 'timestamp desc', 'filter_': 'filter',
        'page_size': 1000})])
    self._AssertNoErrors()

  def testProcessWithoutProject(self):
    """Tests that no project is passed to the client if none is set."""
    factory = self._UseClients(_LoggingClient([]))
    self._SetUpModule(project_name='')

    self._ProcessModule()

    self.assertEqual(factory.calls, [((), {'_use_grpc': False})])
    self.assertEqual(self._ReadOutput(), [])

  def testProcessQuotaWithoutBackoff(self):
    """Tests that a quota error ends the query without backoff."""
    factory = self._UseClients(_LoggingClient(_RateLimitedEntries()))
    self._SetUpModule()

    with self.assertLogs(self._module.logger, level='WARNING') as logs:
      self._ProcessModule()

    self.assertIn('most likely incomplete', '\n'.join(logs.output))
    self.assertEqual(self._ReadOutput(), [{'value': 'partial'}])
    self.assertEqual(len(factory.calls), 1)

  def testProcessQuotaWithBackoff(self):
    """Tests that the query restarts with a growing delay."""
    factory = self._UseClients(
        _LoggingClient(_RateLimitedEntries()),
        _LoggingClient(_RateLimitedEntries()),
        _LoggingClient(_RateLimitedEntries()),
        _LoggingClient([_Entry('complete')]))
    self._SetUpModule(backoff=True)

    self._ProcessModule()

    self.assertEqual(self._ReadOutput(), [{'value': 'complete'}])
    self.assertEqual(len(factory.calls), 4)
    self.assertEqual(
        [call[0][0] for call in self._sleep.calls], [0, 60, 1, 60, 2, 60, 4, 4])

  def _ProcessWithError(self, error):
    """Runs Process with a query that raises the error."""
    self._UseClients(_LoggingClient(error))
    self._SetUpModule()
    self._module.Process()

  def testProcessNotFound(self):
    """Tests a project that cannot be accessed."""
    with self.assertRaisesRegex(
        errors.DFTimewolfError, 'Error accessing project'):
      self._ProcessWithError(google_api_exceptions.NotFound('no project'))
    self.assertEqual(self._DownstreamGetContainer(containers.File), [])

  def testProcessCredentialError(self):
    """Tests invalid credentials."""
    with self.assertRaisesRegex(errors.DFTimewolfError, 'expired token'):
      self._ProcessWithError(
          google_auth_exceptions.RefreshError('expired token'))
    self.assertIn('gcloud auth application-default', self.messages[0].message)

  @parameterized.named_parameters(
      ('forbidden', 403, ['appropriate permissions']),
      ('not_found', 404, ['GCP resource not found']),
      ('other', 500, []))
  def testProcessHttpError(self, status, hints):
    """Tests HTTP errors."""
    response = types.SimpleNamespace(status=status, reason='reason')
    with self.assertRaisesRegex(errors.DFTimewolfError, 'HttpError'):
      self._ProcessWithError(HttpError(response, b''))

    self.assertEqual(len(self.messages), len(hints) + 1)
    for message, hint in zip(self.messages, hints):
      self.assertIn(hint, message.message)


if __name__ == '__main__':
  unittest.main()
