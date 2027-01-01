#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Tests the BigQuery collector."""

import types
import unittest
from unittest import mock

from absl.testing import parameterized
from google.auth import exceptions as google_auth_exceptions
import google.cloud.exceptions
import pandas as pd

from dftimewolf.lib import errors
from dftimewolf.lib.containers import containers
from dftimewolf.lib.collectors import bigquery
from tests.lib import modules_test_base
from tests.lib import test_lib


class BigQueryCollectorTest(modules_test_base.ModuleTestBase):
  """Tests for the BigQuery collector."""

  def setUp(self):
    self._InitModule(bigquery.BigQueryCollector)
    super().setUp()

  @mock.patch('google.cloud.bigquery.Client')
  def testQuery(self, mock_bq):
    """Tests that the collector calls the BQ client."""
    mock_bq().query().to_dataframe().to_json.return_value = "{'foo':1}"
    self._module.SetUp('test_project', 'test_query', 'test_description', False)
    self._ProcessModule()

    mock_bq().query.assert_called_with('test_query')
    mock_bq().query().to_dataframe().to_json.assert_called_once()

    conts = self._module.GetContainers(containers.File)
    self.assertEqual(len(conts), 1)

    conts = self._module.GetContainers(containers.DataFrame)
    self.assertEqual(len(conts), 0)

  @mock.patch('google.cloud.bigquery.Client')
  def testQueryFromState(self, mock_bq):
    """Tests that the query runs when it's passed in via the state."""
    mock_bq().query().to_dataframe().to_json.return_value = "{'foo':1}"
    cont_in = containers.BigQueryQuery('test_query', 'test_description', True)
    cont_in.SetMetadata('input_metadata_key', 'input_metadata_value')
    self._module.StoreContainer(cont_in)
    self._module.SetUp('test_project', '', '', False)
    self._ProcessModule()

    mock_bq().query.assert_called_with('test_query')

    conts = self._module.GetContainers(containers.DataFrame)
    self.assertEqual(len(conts), 1)
    self.assertEqual(conts[0].metadata.get('input_metadata_key'),
                     'input_metadata_value')

  @mock.patch('google.cloud.bigquery.Client')
  def testQueryPandaOutput(self, mock_bq):
    """Tests placing query results in a dataframe."""
    mock_bq().query().to_dataframe.return_value = pd.DataFrame([1], ['foo'])
    self._module.SetUp('test_project', 'test_query', 'test_description', True)
    self._ProcessModule()

    mock_bq().query.assert_called_with('test_query')

    conts = self._module.GetContainers(containers.DataFrame)
    self.assertEqual(len(conts), 1)

    pd.testing.assert_frame_equal(conts[0].data_frame,
                                  pd.DataFrame([1], ['foo']))

    conts = self._module.GetContainers(containers.File)
    self.assertEqual(len(conts), 0)


class BigQueryCollectorErrorTest(modules_test_base.ModuleTestBase):
  """Tests file output and errors of the BigQuery collector."""

  _module: bigquery.BigQueryCollector  # pyrefly: ignore[bad-override-mutable-attribute]

  def setUp(self):
    super().setUp()
    self._InitModule(bigquery.BigQueryCollector)
    test_lib.UseTemporaryDirectory(self)

  def _UseClient(self, result):
    """Makes the query return the data frame, or raise the error."""
    job = types.SimpleNamespace(to_dataframe=test_lib.Recorder(result))
    client = types.SimpleNamespace(query=test_lib.Recorder(job))
    factory = test_lib.Recorder(client)
    test_lib.ReplaceAttribute(
        self, bigquery, 'bigquery', types.SimpleNamespace(Client=factory))
    return factory

  def testProcessToFile(self):
    """Tests that results are written to a JSON lines file."""
    factory = self._UseClient(pd.DataFrame([{'a': 1}]))
    self._module.SetUp('', 'SELECT 1', 'description', False)
    self._module.GetContainers(containers.BigQueryQuery)[0].SetMetadata('k', 1)

    self._ProcessModule()

    self.assertEqual(factory.calls, [((), {})])
    files = self._DownstreamGetContainer(containers.File)
    self.assertEqual(len(files), 1)
    # pyrefly: ignore[missing-attribute]
    self.assertEqual(files[0].name, 'description')
    self.assertEqual(files[0].metadata, {'k': 1})
    # pyrefly: ignore[missing-attribute]
    with open(files[0].path, encoding='utf-8') as file_object:
      self.assertEqual(file_object.read(), '{"a":1}\n')

  def testSetUpWithoutQuery(self):
    """Tests that no query is stored without a query."""
    self._module.SetUp('project', '', 'description', False)
    self.assertEqual(
        self._module.GetContainers(containers.BigQueryQuery), [])

  @parameterized.named_parameters(
      ('not_found', google.cloud.exceptions.NotFound('gone'),
       'Error accessing project'),
      ('unknown', ValueError('bad'), 'Unknown exception encountered: bad'))
  def testProcessError(self, error, expected_message):
    """Tests errors of the query."""
    self._UseClient(error)
    self._module.SetUp('project', 'SELECT 1', 'description', True)
    container = self._module.GetContainers(containers.BigQueryQuery)[0]

    with self.assertRaisesRegex(errors.DFTimewolfError, expected_message):
      self._module.Process(container)
    self.assertEqual(self._DownstreamGetContainer(containers.DataFrame), [])

  def testProcessCredentialError(self):
    """Tests that invalid credentials are explained and raised."""
    self._UseClient(google_auth_exceptions.DefaultCredentialsError('expired'))
    self._module.SetUp('project', 'SELECT 1', 'description', True)
    container = self._module.GetContainers(containers.BigQueryQuery)[0]

    with self.assertRaisesRegex(errors.DFTimewolfError, '^expired$'):
      self._module.Process(container)
    self.assertIn(
        'Something is wrong with your gcloud access token',
        self.messages[0].message)
    self.assertEqual(self._DownstreamGetContainer(containers.DataFrame), [])

  def testThreading(self):
    """Tests the threading settings."""
    self.assertEqual(self._module.GetThreadPoolSize(), 10)
    self.assertFalse(self._module.KeepThreadedContainersInState())


if __name__ == '__main__':
  unittest.main()
