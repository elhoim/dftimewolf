#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Tests for the Telemetry modules."""

import datetime
import importlib.util
import os
import sys
import time
import types
import unittest
from unittest import mock

try:
  from google.cloud import spanner
  HAS_SPANNER = True
except ImportError:
  HAS_SPANNER = False

from dftimewolf import config
from dftimewolf.lib import spanner_telemetry
from tests.lib import test_lib


class BaseTelemetryTest(unittest.TestCase):
  """Tests for the DFTimewolfState class."""

  def tearDown(self):
    """Delete singleton attributes."""
    if hasattr(spanner_telemetry.BaseTelemetry, 'instance'):
      delattr(spanner_telemetry.BaseTelemetry, 'instance')
    if hasattr(spanner_telemetry.GoogleCloudSpannerTelemetry, 'instance'):
      delattr(spanner_telemetry.GoogleCloudSpannerTelemetry, 'instance')

  @mock.patch('uuid.uuid4', return_value='test_uuid')
  def testInit(self, unused_mock_uuid):
    """Tests that the BaseTelemetry object is properly initialized."""
    spanner_telemetry1 = spanner_telemetry.BaseTelemetry()
    self.assertEqual(spanner_telemetry1.uuid, 'test_uuid')
    self.assertEqual(spanner_telemetry1.entries, [])

  def testLogTelemetry(self):
    """Tests that LogTelemetry logs the correct data."""
    spanner_telemetry1 = spanner_telemetry.BaseTelemetry()
    spanner_telemetry1.SetRecipeName('random_recipe')
    spanner_telemetry1.LogTelemetry('test_key', 'test_value', 'random_module')
    self.assertEqual(len(spanner_telemetry1.entries), 1)
    self.assertEqual(
        spanner_telemetry1.entries[0],
        '\ttest_key: \ttest_value (random_module in random_recipe)')

  @mock.patch('uuid.uuid4', return_value='test_uuid')
  def testFormatTelemetry(self, unused_mock_uuid):
    """Tests that the resulting Telemetry is properly formatted."""
    spanner_telemetry1 = spanner_telemetry.BaseTelemetry()
    spanner_telemetry1.SetRecipeName('random_recipe')
    spanner_telemetry1.LogTelemetry('test_key', 'test_value', 'random_module')
    result = spanner_telemetry1.FormatTelemetry()
    self.assertEqual(
        result,
        ('Telemetry information for: test_uuid\n\ttest_key:'
         ' \ttest_value (random_module in random_recipe)')
    )

  @mock.patch('dftimewolf.config.Config.GetExtra')
  def testGetTelemetryInvalidConfig(self, mock_get_extra):
    """Tests that GetTelemetry returns BaseTelemetry when config is invalid/disabled."""
    # Case 1: Extra telemetry config is empty
    mock_get_extra.return_value = {}
    telemetry = spanner_telemetry.GetTelemetry()
    self.assertIsInstance(telemetry, spanner_telemetry.BaseTelemetry)
    telemetry.LogTelemetry('key', 'val', 'module')

    # Case 2: Config is missing spanner sub-dict or enabled is False
    mock_get_extra.return_value = {
        'type': 'google_cloud_spanner',
        'config': {'spanner': {'enabled': False}}
    }
    telemetry = spanner_telemetry.GetTelemetry()
    self.assertIsInstance(telemetry, spanner_telemetry.BaseTelemetry)
    telemetry.LogTelemetry('key', 'val', 'module')

@unittest.skipIf(not HAS_SPANNER, 'Missing google.cloud.spanner dependency.')
class GoogleCloudSpannerTelemetryTest(unittest.TestCase):
  """Tests for the DFTimewolfState class."""

  def setUp(self):
    """Patch the Google Cloud Spanner Client class."""
    self.patcher = mock.patch('google.cloud.spanner.Client')
    self.mock_spanner_client = self.patcher.start()

  def tearDown(self):
    """Delete singleton attributes, stop patching."""
    if hasattr(spanner_telemetry.BaseTelemetry, 'instance'):
      delattr(spanner_telemetry.BaseTelemetry, 'instance')
    if hasattr(spanner_telemetry.GoogleCloudSpannerTelemetry, 'instance'):
      delattr(spanner_telemetry.GoogleCloudSpannerTelemetry, 'instance')
    self.patcher.stop()

  def testInit(self):
    """Tests that the GoogleCloudSpannerTelemetry object is properly
    initialized."""
    spanner_telemetry1 = spanner_telemetry.GoogleCloudSpannerTelemetry(
        project_name='test_project',
        instance_name='test_instance',
        database_name='test_database')
    self.assertIsNotNone(spanner_telemetry1.uuid)
    self.assertIsNotNone(spanner_telemetry1.database)
    self.mock_spanner_client.assert_called_with(project='test_project')
    instance = self.mock_spanner_client.return_value.instance
    instance.assert_called_with('test_instance')
    database = instance.return_value.database
    database.assert_called_with('test_database')

  # patch UUID to return a constant value
  @mock.patch('uuid.uuid4', return_value='test_uuid')
  def testFormatTelemetrySelectStatement(self, unused_mock_uuid):
    """Tests that the Spanner SELECT statement is crafted correctly."""
    spanner_telemetry1 = spanner_telemetry.GoogleCloudSpannerTelemetry(
        project_name='test_project',
        instance_name='test_instance',
        database_name='test_database')

    entries = []
    transaction = mock.Mock()
    transaction.execute_sql.return_value = [[
        'row0_data', 'row1_data', 'row2_data', 'row3_data', 'row4_data'
    ]]
    # pylint: disable=protected-access
    spanner_telemetry1._GetAllWorkflowTelemetryTransaction(transaction, entries)
    transaction.execute_sql.assert_called_with(
        'SELECT * from Telemetry WHERE workflow_uuid = @uuid ORDER BY time ASC',
        params={'uuid': 'test_uuid'},
        param_types={'uuid': spanner.param_types.STRING})
    self.assertEqual(entries[0], 'Telemetry information for: test_uuid')
    self.assertEqual(
        entries[1], '\trow1_data:\t\trow2_data - row3_data: row4_data')

  @mock.patch('uuid.uuid4', return_value='test_uuid')
  def testLogTelemetryInsert(self, unused_mock_uuid):
    """Tests that the correct insert call is made when adding spanner_telemetry."""
    spanner_telemetry1 = spanner_telemetry.GoogleCloudSpannerTelemetry(
        project_name='test_project',
        instance_name='test_instance',
        database_name='test_database')
    mock_transaction = mock.Mock()
    fake_spanner_telemetry = {
        'test_key1': 'test_value1',
        'test_key4': 'test_value4',
        'test_key2': 'test_value2',
        'test_key3': 'test_value3',
    }
    # pylint: disable=protected-access
    spanner_telemetry1._LogTelemetryTransaction(mock_transaction, fake_spanner_telemetry)
    mock_transaction.insert.assert_called_once()
    args = mock_transaction.insert.call_args
    self.assertEqual(args.kwargs['table'], 'Telemetry')
    # Here we're testing that columns are mapped to their correct value by
    # comparing the last character of the column name and the last character
    # of the value.
    for i in range(0, 4):
      column = args.kwargs['columns'][i]
      value = args.kwargs['values'][0][i]
      self.assertEqual(column[-1], value[-1])

  @mock.patch('uuid.uuid4', return_value='test_uuid')
  def testLogTelemetryRunInTransaction(self, unused_mock_uuid):
    """Tests that the data to be inserted is properly formed."""
    spanner_telemetry1 = spanner_telemetry.GoogleCloudSpannerTelemetry(
        project_name='test_project',
        instance_name='test_instance',
        database_name='test_database')
    spanner_telemetry1.SetRecipeName('random_recipe')
    spanner_telemetry1.LogTelemetry('test_key', 'test_value', 'random_module')
    instance = self.mock_spanner_client.return_value.instance.return_value
    database = instance.database.return_value
    database.run_in_transaction.assert_called_with(
        spanner_telemetry1._LogTelemetryTransaction,  # pylint: disable=protected-access
        {
            'workflow_uuid': 'test_uuid',
            'time': mock.ANY,
            'recipe': 'random_recipe',
            'source_module': 'random_module',
            'key': 'test_key',
            'value': 'test_value'
        })

  def testDatabaseIsCreatedOnce(self):
    """Tests that all entries of a telemetry object share one Spanner client."""
    spanner_telemetry1 = spanner_telemetry.GoogleCloudSpannerTelemetry(
        project_name='test_project',
        instance_name='test_instance',
        database_name='test_database')
    spanner_telemetry1.LogTelemetry('test_key1', 'test_value1', 'random_module')
    spanner_telemetry1.LogTelemetry('test_key2', 'test_value2', 'random_module')
    spanner_telemetry1.FormatTelemetry()
    self.mock_spanner_client.assert_called_once()

  @unittest.skipUnless(hasattr(time, 'tzset'), 'Needs time.tzset().')
  def testLogTelemetryTimeIsUtc(self):
    """Tests that the time of an entry is UTC on a host in another time zone."""
    old_tz = os.environ.get('TZ')

    def RestoreTimeZone():
      if old_tz is None:
        os.environ.pop('TZ', None)
      else:
        os.environ['TZ'] = old_tz
      time.tzset()

    # A POSIX time zone 7 hours west of UTC, with no daylight saving time.
    os.environ['TZ'] = 'TST07'
    time.tzset()
    self.addCleanup(RestoreTimeZone)

    spanner_telemetry1 = spanner_telemetry.GoogleCloudSpannerTelemetry(
        project_name='test_project',
        instance_name='test_instance',
        database_name='test_database')
    spanner_telemetry1.LogTelemetry('test_key', 'test_value', 'random_module')

    instance = self.mock_spanner_client.return_value.instance.return_value
    database = instance.database.return_value
    telemetry = database.run_in_transaction.call_args.args[1]
    logged = datetime.datetime.strptime(
        telemetry['time'], '%Y-%m-%dT%H:%M:%S.%fZ').replace(
            tzinfo=datetime.timezone.utc)
    self.assertLess(
        abs(datetime.datetime.now(datetime.timezone.utc) - logged),
        datetime.timedelta(minutes=1))


class _PermissionDenied(Exception):
  """Stands in for google.api_core.exceptions.PermissionDenied."""


class SpannerImportTest(unittest.TestCase):
  """Tests whether Spanner is detected."""

  def _LoadModule(self, spanner_module):
    """Loads a second copy of the module with a Spanner module or None."""
    name = 'google.cloud.spanner'
    if name in sys.modules:
      self.addCleanup(sys.modules.__setitem__, name, sys.modules[name])
    else:
      self.addCleanup(sys.modules.pop, name, None)
    sys.modules[name] = spanner_module
    google_cloud = importlib.import_module('google.cloud')
    if 'spanner' in vars(google_cloud):
      self.addCleanup(setattr, google_cloud, 'spanner', google_cloud.spanner)
      # pyrefly: ignore[missing-attribute]
      del google_cloud.spanner

    spec = importlib.util.spec_from_file_location(
        'spanner_telemetry_copy', spanner_telemetry.__file__)
    # pyrefly: ignore[bad-argument-type]
    module = importlib.util.module_from_spec(spec)
    # pyrefly: ignore[missing-attribute]
    sys.modules[spec.name] = module
    # pyrefly: ignore[missing-attribute]
    self.addCleanup(sys.modules.pop, spec.name, None)
    spec.loader.exec_module(module)  # pyrefly: ignore[missing-attribute]
    return module

  def testImport(self):
    """Tests with and without the Spanner library."""
    self.assertTrue(
        self._LoadModule(types.ModuleType('google.cloud.spanner')).HAS_SPANNER)
    self.assertFalse(self._LoadModule(None).HAS_SPANNER)


class SpannerTelemetryStubTest(unittest.TestCase):
  """Tests GoogleCloudSpannerTelemetry with a stub of the Spanner library."""

  def setUp(self):
    super().setUp()
    self._error = None
    self._rows: list[list[str]] = []
    self._insert = test_lib.Recorder()
    database = types.SimpleNamespace(run_in_transaction=self._RunInTransaction)
    instance = types.SimpleNamespace(
        database=test_lib.Recorder(database))
    client = types.SimpleNamespace(instance=test_lib.Recorder(instance))
    self._client_factory = test_lib.Recorder(client)
    self._Replace('spanner', types.SimpleNamespace(
        Client=self._client_factory,
        param_types=types.SimpleNamespace(STRING='STRING')))
    self._Replace('exceptions', types.SimpleNamespace(
        PermissionDenied=_PermissionDenied))
    self._Replace('HAS_SPANNER', True)
    test_lib.ReplaceAttribute(self, config.Config, '_extra_config', {
        'telemetry': {
            'type': 'google_cloud_spanner',
            'config': {'spanner': {
                'enabled': True, 'project_name': 'project',
                'instance_name': 'instance', 'database_name': 'database'}}}})

  def _Replace(self, name, value):
    """Replaces an attribute of the module."""
    test_lib.ReplaceAttribute(self, spanner_telemetry, name, value)

  def _RunInTransaction(self, function, *args, **kwargs):
    """Runs a transaction function, or raises the error."""
    if self._error:
      raise self._error
    transaction = types.SimpleNamespace(
        insert=self._insert, execute_sql=test_lib.Recorder(self._rows))
    function(transaction, *args, **kwargs)

  def testLogAndFormat(self):
    """Tests the module functions with the configured object."""
    telemetry = spanner_telemetry.GetTelemetry(uuid='uuid')
    self.assertIsInstance(
        telemetry, spanner_telemetry.GoogleCloudSpannerTelemetry)
    self._rows.append(['uuid', 'time', 'module', 'recipe', 'key'])

    spanner_telemetry.LogTelemetry('key', 'value', 'module')
    result = telemetry.FormatTelemetry()

    insert = self._insert.calls[0][1]
    self.assertEqual(insert['table'], 'Telemetry')
    row = dict(zip(insert['columns'], insert['values'][0]))
    self.assertEqual(
        (row['key'], row['value'], row['source_module']),
        ('key', 'value', 'module'))
    self.assertEqual(
        result,
        'Telemetry information for: uuid\n\ttime:\t\tmodule - recipe: key')
    self.assertEqual(
        self._client_factory.calls[0], ((), {'project': 'project'}))

  def testFormatTelemetryFunction(self):
    """Tests the FormatTelemetry function of the module."""
    self.assertRegex(
        spanner_telemetry.FormatTelemetry(),
        '^Telemetry information for: [0-9a-f-]{36}$')

  def testErrors(self):
    """Tests that database errors only warn."""
    telemetry = spanner_telemetry.GetTelemetry(uuid='uuid')
    for error, message in (
        (_PermissionDenied('denied'), 'Permission denied'),
        (ValueError('broken'), 'Could not send telemetry: broken')):
      self._error = error
      with self.assertLogs(spanner_telemetry.logger, level='WARNING') as logs:
        telemetry.LogTelemetry('key', 'value', 'module')
        self.assertEqual(telemetry.FormatTelemetry(), '')
      self.assertEqual(len(logs.output), 2)
      for line in logs.output:
        self.assertIn(message, line)


if __name__ == '__main__':
  unittest.main()
