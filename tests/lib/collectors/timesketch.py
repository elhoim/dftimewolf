#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Tests the Timesketch collector."""

import datetime
import types
from typing import Any
import unittest
from unittest import mock

from absl.testing import parameterized
import pandas as pd

from dftimewolf.lib import errors
from dftimewolf.lib.collectors import timesketch
from dftimewolf.lib.containers import containers
from tests.lib import modules_test_base
from tests.lib import test_lib


class TimesketchSearchEventCollectorTest(modules_test_base.ModuleTestBase):
  """Tests for the TimesketchSearchEventCollector module."""

  _module: timesketch.TimesketchSearchEventCollector  # pyrefly: ignore[bad-override-mutable-attribute]

  def setUp(self) -> None:
    self._InitModule(timesketch.TimesketchSearchEventCollector)
    super().setUp()

  @mock.patch("dftimewolf.lib.timesketch_utils.GetApiClient")
  def testSetupWithToken(self, mock_get_api_client: Any) -> None:
    """Tests the SetUp function with token."""
    self._module.SetUp(
      sketch_id="1",
      start_datetime=datetime.datetime(2024, 11, 11),
      end_datetime=datetime.datetime(2024, 11, 12),
      token_password="test_token",
    )
    self.assertEqual(self._module.sketch_id, 1)
    self.assertEqual(self._module.query_string, "*")
    self.assertEqual(
      self._module.start_datetime, datetime.datetime(2024, 11, 11)
    )
    self.assertEqual(self._module.end_datetime, datetime.datetime(2024, 11, 12))
    self.assertEqual(self._module.labels, [])
    self.assertEqual(self._module.output_format, "pandas")
    self.assertFalse(self._module.include_internal_columns)
    self.assertEqual(self._module.search_name, "")
    self.assertEqual(self._module.search_description, "")
    mock_get_api_client.assert_called_with(
      self._cache, token_password="test_token")

  @mock.patch("dftimewolf.lib.timesketch_utils.GetApiClient")
  def testSetupWithTicketAttributeContainer(
    self, _mock_get_api_client: Any) -> None:
    """Tests the SetUp with the sketch ID in a attribute container."""
    self._module.StoreContainer(
      containers.TicketAttribute(
        name="Timesketch URL", value="sketch/123/", type_="text"
      )
    )
    self._module.SetUp(
      start_datetime=datetime.datetime(2024, 11, 11),
      end_datetime=datetime.datetime(2024, 11, 12),
      token_password="test_token",
    )
    self.assertEqual(self._module.sketch_id, 123)

  @mock.patch("dftimewolf.lib.timesketch_utils.GetApiClient")
  @mock.patch("timesketch_api_client.client.TimesketchApi")
  def testSetupWithUsername(
    self, mock_timesketch_api: Any, _mock_get_api_client: Any
  ) -> None:
    """Tests the SetUp function with username."""
    self._module.SetUp(
      sketch_id="1",
      query_string="test",
      start_datetime=datetime.datetime(2024, 11, 11),
      end_datetime=datetime.datetime(2024, 11, 12),
      indices="1,2,3",
      labels="test,123",
      output_format="json",
      search_name="name",
      search_description="description",
      include_internal_columns=True,
      endpoint="127.0.0.1",
      username="user",
      password="pass",
    )

    self.assertEqual(self._module.sketch_id, 1)
    self.assertEqual(self._module.query_string, "test")
    self.assertEqual(
      self._module.start_datetime, datetime.datetime(2024, 11, 11)
    )
    self.assertEqual(self._module.end_datetime, datetime.datetime(2024, 11, 12))
    self.assertEqual(self._module.indices, [1, 2, 3])
    self.assertEqual(self._module.labels, ["test", "123"])
    self.assertEqual(self._module.output_format, "json")
    self.assertTrue(self._module.include_internal_columns)
    self.assertEqual(self._module.search_name, "name")
    self.assertEqual(self._module.search_description, "description")
    mock_timesketch_api.assert_called_with("127.0.0.1", "user", "pass")

  @mock.patch("dftimewolf.lib.timesketch_utils.GetApiClient")
  @mock.patch("timesketch_api_client.search")
  def testSetup(
    self,
    _mock_search: Any,
    _mock_get_api_client: Any) -> None:
    """Tests the SetUp function with token."""
    self._module.SetUp(
      sketch_id="1",
      start_datetime=datetime.datetime(2024, 11, 11),
      end_datetime=datetime.datetime(2024, 11, 12),
      token_password="test_token",
    )
    self.assertEqual(self._module.sketch_id, 1)
    self.assertEqual(self._module.query_string, "*")
    self.assertEqual(
      self._module.start_datetime, datetime.datetime(2024, 11, 11)
    )
    self.assertEqual(self._module.end_datetime, datetime.datetime(2024, 11, 12))
    self.assertEqual(self._module.labels, [])
    self.assertEqual(self._module.output_format, "pandas")
    self.assertFalse(self._module.include_internal_columns)
    self.assertEqual(self._module.search_name, "")
    self.assertEqual(self._module.search_description, "")

  @mock.patch("dftimewolf.lib.timesketch_utils.GetApiClient")
  @mock.patch.object(
    timesketch.TimesketchSearchEventCollector, "_GetSearchResults"
  )
  def testProcessPandas(
    self,
    mock_get_search_results: Any,
    _mock_get_api_client: Any) -> None:
    """Test the Process function with Pandas output."""
    mock_get_search_results.return_value = pd.DataFrame([1, 2])
    self._module.SetUp(
      sketch_id="1",
      start_datetime=datetime.datetime(2024, 11, 11),
      end_datetime=datetime.datetime(2024, 11, 12),
      token_password="test_token",
    )
    self._ProcessModule()

    state_containers = self._module.GetContainers(containers.TimesketchEvents)
    self.assertEqual(len(state_containers), 1)
    pd.testing.assert_frame_equal(
      state_containers[0].data_frame, pd.DataFrame([1, 2])
    )

  @mock.patch("dftimewolf.lib.timesketch_utils.GetApiClient")
  @mock.patch.object(
    timesketch.TimesketchSearchEventCollector, "_GetSearchResults"
  )
  def testProcessNoSketchId(
    self,
    _mock_get_search_results: Any,
    mock_get_api_client: Any
  ) -> None:
    """Test the Process function with no sketch ID."""
    with (mock.patch.object(self._cache, 'GetFromCache', return_value=None)
          as mock_getfromcache):
      self._module.SetUp(
        sketch_id=None,
        start_datetime=datetime.datetime(2024, 11, 11),
        end_datetime=datetime.datetime(2024, 11, 12),
        token_password="test_token",
      )

    # Simulating another module adding a TicketAttribute container
    # netween SetUp() and Process()

      self._module.StoreContainer(
        containers.TicketAttribute(
          name="Timesketch URL", value="sketch/123/", type_="text"
        )
      )

      self._ProcessModule()
      mock_getfromcache.assert_has_calls(
        [mock.call("timesketch_sketch"), mock.call("timesketch_sketch")]
      )
      mock_get_api_client.return_value.get_sketch.assert_called_with(123)

  @mock.patch("dftimewolf.lib.timesketch_utils.GetApiClient")
  @mock.patch.object(
    timesketch.TimesketchSearchEventCollector, "_GetSearchResults"
  )
  def testParameterPrecedenceSetup(
    self, _mock_get_search_results: Any, mock_get_api_client: Any
  ) -> None:
    """Tests that the ID passed in SetUp takes precedence over cached
    sketches and attribute containers."""

    self._module.GetFromCache = mock.MagicMock(return_value=None)

    self._module.StoreContainer(
      containers.TicketAttribute(
        name="Timesketch URL", value="sketch/123/", type_="text"
      )
    )

    mock_cached_sketch = mock.MagicMock()
    mock_cached_sketch.id = 666
    self._module.AddToCache("timesketch_sketch", mock_cached_sketch)

    self._module.SetUp(
      sketch_id="999",
      start_datetime=datetime.datetime(2024, 11, 11),
      end_datetime=datetime.datetime(2024, 11, 12),
      token_password="test_token",
    )

    # Simulating another module adding a TicketAttribute container
    # netween SetUp() and Process()

    self._ProcessModule()
    self._module.GetFromCache.assert_not_called()
    self.assertEqual(self._module.sketch_id, 999)
    mock_get_api_client.return_value.get_sketch.assert_called_once_with(999)

  @mock.patch("dftimewolf.lib.timesketch_utils.GetApiClient")
  @mock.patch.object(
    timesketch.TimesketchSearchEventCollector, "_GetSearchResults"
  )
  def testParameterPrecedenceCache(
    self, _mock_get_search_results: Any, mock_get_api_client: Any
  ) -> None:
    """Test that a sketch found in the cache takes precedence over one specified
    in attribute containers."""

    self._module.StoreContainer(
      containers.TicketAttribute(
        name="Timesketch URL", value="sketch/123/", type_="text"
      )
    )

    mock_sketch = mock.MagicMock()
    mock_sketch.id = 666
    self._module.AddToCache("timesketch_sketch", mock_sketch)

    self._module.SetUp(
      sketch_id=None,
      start_datetime=datetime.datetime(2024, 11, 11),
      end_datetime=datetime.datetime(2024, 11, 12),
      token_password="test_token",
    )

    # Simulating another module adding a TicketAttribute container
    # netween SetUp() and Process()

    self._ProcessModule()
    self.assertEqual(self._module.sketch_id, 666)
    mock_get_api_client.return_value.get_sketch.assert_not_called()

  @mock.patch("dftimewolf.lib.timesketch_utils.GetApiClient")
  @mock.patch.object(
    timesketch.TimesketchSearchEventCollector, "_GetSearchResults"
  )
  def testStoreAggregationContainer(
    self, mock_get_search_results: Any, _mock_get_api_client: Any
  ) -> None:
    """Tests the _StoreDataTypesAggregationContainer function."""
    # Mocking the search results
    mock_get_search_results.return_value = pd.DataFrame(
      {"data_type": ["type1", "type2", "type1", "type3", "type2"]}
    )

    self._module.SetUp(
      sketch_id="1",
      start_datetime=datetime.datetime(2024, 11, 11),
      end_datetime=datetime.datetime(2024, 11, 12),
      token_password="test_token",
    )

    # Running the module process
    self._ProcessModule()

    # Checking if the aggregation container was stored correctly
    containers_list = self._module.GetContainers(
      containers.TimesketchAggregation
    )
    self.assertEqual(len(containers_list), 1)
    aggregation_container = containers_list[0]

    self.assertEqual(aggregation_container.name, "data_types")
    self.assertEqual(aggregation_container.key, "data_type")
    self.assertEqual(
      aggregation_container.description, "Data types in the search results"
    )


class _Search(object):
  """A Timesketch search stub, which records its settings."""

  def __init__(self, sketch):
    self.sketch = sketch
    self.chips = []
    self.expected_size = sketch.size
    self.max_entries = 10000
    self.return_fields = ''
    self.indices = None
    self.query_string = ''

  def add_chip(self, chip):  # pylint: disable=invalid-name
    """Stands in for Search.add_chip."""
    self.chips.append(chip)

  def to_pandas(self):  # pylint: disable=invalid-name
    """Stands in for Search.to_pandas, which returns the settings."""
    return pd.DataFrame([{
        'query': self.query_string, 'fields': self.return_fields,
        'indices': self.indices, 'max_entries': self.max_entries,
        'chips': self.chips}])


class _LabelChip(object):
  """A Timesketch label chip stub."""

  def __init__(self):
    self.label = ''

  def use_star_label(self):  # pylint: disable=invalid-name
    """Stands in for LabelChip.use_star_label."""
    self.label = '__ts_star'

  def use_comment_label(self):  # pylint: disable=invalid-name
    """Stands in for LabelChip.use_comment_label."""
    self.label = '__ts_comment'


class GenerateTimerangeQueryTest(unittest.TestCase):
  """Tests the GenerateTimerangeQuery function."""

  def testGenerateTimerangeQuery(self):
    """Tests ranges with and without limits."""
    start = datetime.datetime(2024, 1, 2, 3, 4, 5)
    end = datetime.datetime(2024, 2, 3, 4, 5, 6)
    self.assertEqual(
        timesketch.GenerateTimerangeQuery(start, end),
        'datetime:[2024-01-02T03:04:05 TO 2024-02-03T04:05:06]')
    self.assertEqual(
        timesketch.GenerateTimerangeQuery(None, None), 'datetime:[* TO *]')


class TimesketchCollectorOutputTest(modules_test_base.ModuleTestBase):
  """Tests searching and output of the Timesketch collector."""

  _module: timesketch.TimesketchSearchEventCollector  # pyrefly: ignore[bad-override-mutable-attribute]

  def setUp(self):
    super().setUp()
    self._InitModule(timesketch.TimesketchSearchEventCollector)
    test_lib.UseTemporaryDirectory(self)
    self._sketch = types.SimpleNamespace(id=1, size=1)
    self._get_sketch = test_lib.Recorder(self._sketch)
    self._client = types.SimpleNamespace(
        session=True, get_sketch=self._get_sketch)
    self._get_api_client = test_lib.Recorder(self._client)
    test_lib.ReplaceAttribute(
        self, timesketch.timesketch_utils, 'GetApiClient',
        self._get_api_client)

  def _UseSearch(self):
    """Replaces the search library."""
    test_lib.ReplaceAttribute(
        self, timesketch, 'search',
        types.SimpleNamespace(Search=_Search, LabelChip=_LabelChip))

  def _UseResults(self, data_frame):
    """Makes the search return the data frame."""
    test_lib.ReplaceAttribute(
        self, self._module, '_GetSearchResults',
        test_lib.Recorder(data_frame))

  def testGetSearchResults(self):
    """Tests the search settings."""
    self._UseSearch()
    self._module.SetUp(
        sketch_id='1', query_string='q', labels='star, comment,other',
        indices='2,3', return_fields='a,b')
    self._ProcessModule()

    events = self._DownstreamGetContainer(containers.TimesketchEvents)
    self.assertEqual(len(events), 1)
    # pyrefly: ignore[missing-attribute]
    row = events[0].data_frame.iloc[0]
    self.assertEqual(row['query'], '(q) AND (datetime:[* TO *])')
    self.assertEqual(row['fields'], 'a,b')
    self.assertEqual(row['indices'], [2, 3])
    self.assertEqual(row['max_entries'], 10000)
    self.assertEqual(
        [chip.label for chip in row['chips']],
        ['__ts_star', '__ts_comment', 'other'])
    self.assertEqual(self._get_api_client.calls, [((self._cache,), {})])

  def testGetSearchResultsLarge(self):
    """Tests that more than 10000 events raise the maximum."""
    self._UseSearch()
    self._sketch.size = 10001
    self._module.SetUp(sketch_id='1')
    self._ProcessModule()

    events = self._DownstreamGetContainer(containers.TimesketchEvents)
    # pyrefly: ignore[missing-attribute]
    self.assertEqual(events[0].data_frame.iloc[0]['max_entries'], 10002)
    # pyrefly: ignore[missing-attribute]
    self.assertIsNone(events[0].data_frame.iloc[0]['indices'])

  @parameterized.named_parameters(
      ('csv', 'csv', 'data_type\nfs\n'),
      ('json', 'json', '[{"data_type":"fs"}]'),
      ('jsonl', 'jsonl', '{"data_type":"fs"}\n'))
  def testFileOutput(self, output_format, expected_content):
    """Tests file output, without the internal columns."""
    self._UseResults(pd.DataFrame([{'data_type': 'fs', '_id': 'x'}]))
    self._module.SetUp(
        sketch_id='1', output_format=output_format, search_name='name',
        search_description='description')
    self._ProcessModule()

    files = self._DownstreamGetContainer(containers.File)
    self.assertEqual(len(files), 1)
    self.assertEqual(
        # pyrefly: ignore[missing-attribute]
        (files[0].name, files[0].description), ('name', 'description'))
    # pyrefly: ignore[missing-attribute]
    self.assertRegex(files[0].path, rf'name_[^/\\]*\.{output_format:s}$')
    # pyrefly: ignore[missing-attribute]
    with open(files[0].path, encoding='utf-8') as file_object:
      # pandas can write an extra carriage return on Windows.
      lines = [line for line in file_object.read().splitlines() if line]
      self.assertEqual(lines, expected_content.splitlines())

  def testUnexpectedOutputFormat(self):
    """Tests a format that changed after SetUp."""
    self._UseResults(pd.DataFrame([1]))
    self._module.SetUp(sketch_id='1')
    self._module.output_format = 'xml'

    with self.assertRaisesRegex(
        errors.DFTimewolfError, 'Unexpected output format'):
      self._module.Process()
    self.assertEqual(self._DownstreamGetContainer(containers.File), [])

  def testEmptyResults(self):
    """Tests that an empty result stores nothing."""
    self._UseResults(pd.DataFrame())
    self._module.SetUp(sketch_id='1')
    self._ProcessModule()

    self.assertEqual(
        self._DownstreamGetContainer(containers.TimesketchEvents), [])

  def testNoDataTypeColumn(self):
    """Tests that results without data types are not aggregated."""
    self._UseResults(pd.DataFrame([{'message': 'm'}]))
    self._module.SetUp(sketch_id='1')
    with self.assertLogs(self._module.logger, level='WARNING') as logs:
      self._module.Process()

    self.assertIn("No 'data_type' column", '\n'.join(logs.output))
    self.assertEqual(
        self._DownstreamGetContainer(containers.TimesketchAggregation), [])

  def testInvalidOutputFormat(self):
    """Tests that SetUp rejects an unknown format."""
    with self.assertRaisesRegex(
        errors.DFTimewolfError, 'Output format not one of'):
      self._module.SetUp(sketch_id='1', output_format='xml')

  def testNoClient(self):
    """Tests that a missing client raises."""
    test_lib.ReplaceAttribute(
        self, timesketch.timesketch_utils, 'GetApiClient',
        test_lib.Recorder(None))
    with self.assertRaisesRegex(
        errors.DFTimewolfError, 'Unable to get a Timesketch API client'):
      self._module.SetUp(sketch_id='1')

  def testNoSession(self):
    """Tests that a client without a session raises."""
    self._client.session = None
    with self.assertRaisesRegex(
        errors.DFTimewolfError, 'Could not connect'):
      self._module.SetUp(sketch_id='1')
    self.assertEqual(self._get_sketch.calls, [])

  def testNoSketch(self):
    """Tests a sketch that cannot be read."""
    self._client.get_sketch = test_lib.Recorder(None)
    with self.assertRaisesRegex(
        errors.DFTimewolfError, 'Could not get sketch 7'):
      self._module.SetUp(sketch_id='7')
    self.assertIsNone(self._cache.GetFromCache('timesketch_sketch'))

  def testNoSketchID(self):
    """Tests that Process raises without any sketch."""
    self._module.SetUp()
    with self.assertRaisesRegex(
        errors.DFTimewolfError, 'Unable to obtain valid sketch ID'):
      self._module.Process()
    self.assertEqual(self._get_sketch.calls, [])

  def testFindSketchKeepsSketch(self):
    """Tests that a sketch that was found is not requested again."""
    self._module.SetUp(sketch_id='1')
    self._module.FindSketch()
    self.assertEqual(len(self._get_sketch.calls), 1)
