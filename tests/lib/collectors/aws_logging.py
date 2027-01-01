#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Tests the AWS logging collector."""


import datetime
import json
import types
import unittest
from unittest import mock
from datetime import datetime as dt

from botocore import exceptions as boto_exceptions

from dftimewolf.lib.collectors import aws_logging
from dftimewolf.lib.containers import containers
from dftimewolf.lib import errors
from tests.lib import modules_test_base
from tests.lib import test_lib


class AWSLoggingTest(modules_test_base.ModuleTestBase):
  """Tests for the AWS logging collector."""

  _module: aws_logging.AWSLogsCollector  # pyrefly: ignore[bad-override-mutable-attribute]

  def setUp(self):
    self._InitModule(aws_logging.AWSLogsCollector)
    super().setUp()

  def testSetup(self):
    """Tests that attributes are properly set during setup."""
    self._module.SetUp(
        region='fake-region',
        profile_name='default',
        query_filter='Username,fakename',
        start_time=datetime.datetime(2021, 1, 1, 0, 0, 0),
        end_time=datetime.datetime(2021, 1, 2, 0, 0, 0))

    # pylint: disable=protected-access
    self.assertEqual(self._module._region, 'fake-region')
    self.assertEqual(self._module._profile_name, 'default')
    self.assertEqual(self._module._query_filter, 'Username,fakename')
    self.assertEqual(
        self._module._start_time,
        dt.fromisoformat('2021-01-01 00:00:00'))
    self.assertEqual(
        self._module._end_time,
        dt.fromisoformat('2021-01-02 00:00:00'))

  @mock.patch('boto3.session.Session')
  def testProcess(self, mock_boto3):
    """Tests the process method."""
    mock_session = mock.MagicMock(spec=['client'])
    mock_client = mock.MagicMock(spec=['lookup_events', 'get_caller_identity'])
    mock_client.lookup_events.return_value = {'Events': [{'log_line':1}]}
    mock_session.client.return_value = mock_client
    mock_boto3.return_value = mock_session

    self._module.SetUp(
        region='fake-region',
        query_filter='Username,fakename',
        start_time=datetime.datetime(2021, 1, 1, 0, 0, 0),
        end_time=datetime.datetime(2021, 1, 2, 0, 0, 0))
    self._ProcessModule()

    mock_session.client.assert_called_with(
        'cloudtrail', region_name='fake-region')
    mock_client.lookup_events.assert_called_with(
        LookupAttributes=[
          {
            'AttributeKey': 'Username',
            'AttributeValue': 'fakename'
          }
        ],
        StartTime=dt.fromisoformat('2021-01-01 00:00:00'),
        EndTime=dt.fromisoformat('2021-01-02 00:00:00'))

    aws_containers = self._module.GetContainers(containers.File)
    self.assertTrue(aws_containers)
    self.assertEqual(aws_containers[0].name, 'AWSLogsCollector result')

    mock_client.get_caller_identity.side_effect = (
        boto_exceptions.NoCredentialsError)
    with self.assertRaises(errors.DFTimewolfError):
      self._ProcessModule()
    mock_client.get_caller_identity.side_effect = None

    mock_client.lookup_events.side_effect = (
        boto_exceptions.ClientError({}, 'abc'))
    with self.assertRaises(errors.DFTimewolfError):
      self._ProcessModule()
    mock_client.lookup_events.side_effect = None


class AWSLogsCollectorPagesTest(modules_test_base.ModuleTestBase):
  """Tests paging and profiles of the AWS logs collector."""

  def setUp(self):
    super().setUp()
    self._InitModule(aws_logging.AWSLogsCollector)
    test_lib.UseTemporaryDirectory(self)

  def _UseSession(self, factory):
    """Makes boto3 create sessions with the factory."""
    test_lib.ReplaceAttribute(
        self, aws_logging, 'boto3_session',
        types.SimpleNamespace(Session=factory))

  def testProcessPages(self):
    """Tests that all pages are written."""
    lookup = test_lib.Recorder(
        {'Events': [{'id': 1}], 'NextToken': 'token'},
        {'Events': [{'id': 2}]})
    clients = {
        'sts': types.SimpleNamespace(get_caller_identity=test_lib.Recorder()),
        'cloudtrail': types.SimpleNamespace(lookup_events=lookup)}
    session = types.SimpleNamespace(
        client=lambda name, **unused_kwargs: clients[name])
    self._UseSession(test_lib.Recorder(session))
    self._module.SetUp('region')

    self._ProcessModule()

    self.assertEqual(len(lookup.calls), 2)
    self.assertEqual(lookup.calls[1][1], {'NextToken': 'token'})
    files = self._DownstreamGetContainer(containers.File)
    self.assertEqual(len(files), 1)
    # pyrefly: ignore[missing-attribute]
    with open(files[0].path, encoding='utf-8') as file_object:
      self.assertEqual(
          [json.loads(line) for line in file_object], [{'id': 1}, {'id': 2}])

  def testProfileNotFound(self):
    """Tests a profile that does not exist."""
    self._UseSession(test_lib.Recorder(
        boto_exceptions.ProfileNotFound(profile='name')))
    self._module.SetUp('region', profile_name='name')

    with self.assertRaisesRegex(
        errors.DFTimewolfError, r'config profile \(name\) could not be found'):
      self._module.Process()
    self.assertEqual(self.messages[0].message, 'AWS profile name not found.')


if __name__ == '__main__':
  unittest.main()
