# -*- coding: utf-8 -*-
"""Tests for the attribute containers."""

import datetime
import unittest

import pandas as pd

from dftimewolf.lib.containers import containers

CONTAINER_CLASSES = [
  containers.AWSS3Object,
  containers.AWSSnapshot,
  containers.AWSVolume,
  containers.DataFrame,
  containers.Directory,
  containers.File,
  containers.ForensicsVM,
  containers.GCEImage,
  containers.GCPLogs,
  containers.GCSObject,
  containers.Host,
  containers.Report,
  containers.ThreatIntelligence,
  containers.TicketAttribute,
  containers.URL,
  containers.WorkspaceLogs,
  containers.YaraRule,
]

class ContainerTest(unittest.TestCase):
  """Tests relative to all containers."""

  def testHasContainerType(self):
    """Tests that all containers have a CONTAINER_TYPE attribute."""
    for container_class in CONTAINER_CLASSES:
      self.assertTrue(hasattr(container_class, 'CONTAINER_TYPE'))
      self.assertIsNotNone(
        container_class.CONTAINER_TYPE,
        msg=f'{container_class.__name__} has no defined CONTAINER_TYPE.')

class ReportDataTest(unittest.TestCase):
  """Tests for the Report data attribute container."""

  def testGetAttributeNames(self):
    """Tests the GetAttributeNames function."""
    attribute_container = containers.Report(module_name='name', text='text')

    expected_attribute_names = [
        'metadata', 'module_name', 'text', 'text_format']

    attribute_names = sorted(attribute_container.GetAttributeNames())

    self.assertEqual(attribute_names, expected_attribute_names)


class ThreatIntelligenceDataTest(unittest.TestCase):
  """Tests for the threat intelligence data attribute container."""

  def testGetAttributeNames(self):
    """Tests the GetAttributeNames function."""
    attribute_container = containers.ThreatIntelligence(
        name='name',
        indicator='.*',
        path='/')

    expected_attribute_names = ['indicator', 'metadata', 'name', 'path']

    attribute_names = sorted(attribute_container.GetAttributeNames())

    self.assertEqual(attribute_names, expected_attribute_names)


class TicketAttributeTest(unittest.TestCase):
  """Tests for the TicketAttribute attribute container."""
  def TestEquality(self):
    """Tests that the equality operator works as intended."""
    ticket_attribute_container_1 = containers.TicketAttribute(
      type_='type1', name='name1', value='value1')
    ticket_attribute_container_2 = containers.TicketAttribute(
      type_='type1', name='name2', value='value1')

    self.assertNotEqual(
      ticket_attribute_container_1, ticket_attribute_container_2)

    ticket_attribute_container_2.name = 'name1'

    self.assertEqual(ticket_attribute_container_1, ticket_attribute_container_2)


class ContainerStringTest(unittest.TestCase):
  """Tests the string representation of the containers."""

  def testStr(self):
    """Tests the __str__ method of every container."""
    data_frame = pd.DataFrame({'a': [1]})
    test_cases = [
        (containers.Report('module', 'text'), 'module Report'),
        (containers.GCPLogs('path', 'filter', 'project'), 'project:path'),
        (containers.ThreatIntelligence('name', '.*', 'path'), 'name:.*:path'),
        (containers.YaraRule('rule', 'rule rule {}'), 'rule'),
        (containers.TicketAttribute('type', 'name', 'value'), 'name'),
        (containers.File('name', '/path/name'), '/path/name'),
        (containers.File('other', '/path'), '/path/other'),
        (containers.Directory('name', '/path'), '/path'),
        (containers.ForensicsVM('vm', None, 'gcp'), 'vm'),
        (containers.URL('http://host'), 'http://host'),
        (containers.GCEDisk('disk', 'project'), 'project:disk'),
        (containers.GCEImage('image', 'project'), 'project:image'),
        (containers.DataFrame(data_frame, 'description', 'name'), 'name'),
        (containers.Host('host'), 'host'),
        (containers.WorkspaceLogs('drive', 'path', ''), 'drive:path'),
        (containers.GCSObject('bucket/object'), 'gs://bucket/object'),
        (containers.GCSObject('gs://bucket/object'), 'gs://bucket/object'),
        (containers.AWSS3Object('bucket/object'), 's3://bucket/object'),
        (containers.AWSS3Object('s3://bucket/object'), 's3://bucket/object'),
        (containers.AWSVolume('vol-1'), 'vol-1'),
        (containers.AWSSnapshot('snap-1'), 'snap-1'),
        (containers.BigQueryQuery('SELECT 1', 'query', True), 'query'),
        (containers.SQLQuery('SELECT 1', 'query'), 'query'),
        (containers.Telemetry('key', 'value'), 'Telemetry<key:value>'),
        (containers.TimesketchSavedSearch('name', 'description', 'q'), 'name'),
        (containers.TimesketchEvents(data_frame, 'q', 5, 'description', 'name'),
         '<TimesketchEvents(query:q, sketch_id:5, rows:1)>'),
        (containers.TimesketchAggregation('name', 'key', 'description', {}),
         '<TimesketchAggregation(name:name, key:key, rows:0)>')]

    for container, expected_string in test_cases:
      with self.subTest(type(container).__name__):
        self.assertEqual(str(container), expected_string)

  def testAttributes(self):
    """Tests attributes of containers that have optional arguments."""
    date = datetime.datetime(2024, 1, 2)
    query = containers.TimesketchQuery(
        'name', 'description', 'query', date, 1, 2, 'url')
    self.assertEqual(
        (query.date, query.minutes_before, query.minutes_after,
         query.sketch_url, query.results),
        (date, 1, 2, 'url', None))

    events = containers.TimesketchEvents(
        pd.DataFrame(), 'query', 5, 'description', 'name')
    self.assertEqual(
        (events.query, events.sketch_id, events.source),
        ('query', 5, 'Timesketch'))

    aggregation = containers.TimesketchAggregation(
        'data_types', 'data_type', 'description', {'a': 1})
    self.assertEqual(aggregation.results, {'a': 1})


if __name__ == '__main__':
  unittest.main()
