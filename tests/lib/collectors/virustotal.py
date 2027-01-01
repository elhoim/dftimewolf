#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Tests the VirusTotal (VT) collector."""

import os
import types
import unittest
from unittest import mock
import zipfile

from absl.testing import parameterized
import vt

from dftimewolf.lib import errors
from dftimewolf.lib.collectors import virustotal
from dftimewolf.lib.containers import containers
from tests.lib import modules_test_base
from tests.lib import test_lib


FAKE_VT_API_KEY = '123456789'

FAKE_Hashes = 'e2a24ab94f865caeacdf2c3ad015f31f23008ac6db8312c2cbfb32e4a5466ea2'

FAKE_VT_TYPE_EVTX = 'evtx'

FAKE_VT_TYPE_PCAP = 'pcap'

FAKE_DIRECTORY = '/tmp/123'


class VTCollectingTest(unittest.TestCase):
  """Tests for the GCP logging collector."""

  def setUp(self):
    super().setUp()

    self._vt_collector = virustotal.VTCollector(
        name='',
        cache_=mock.MagicMock(),
        container_manager_=mock.MagicMock(),
        telemetry_=mock.MagicMock(),
        publish_message_callback=mock.MagicMock())

  def testInitialization(self):
    """Tests that the collector can be initialized."""
    self.assertIsNotNone(self._vt_collector)

  def testSetUp2(self):
    """Tests that VTCollector methods are called with the correct
    args.
    """
    self._vt_collector.SetUp(
        hashes=FAKE_Hashes,
        vt_api_key=FAKE_VT_API_KEY,
        vt_type=FAKE_VT_TYPE_PCAP,
        directory=FAKE_DIRECTORY)

    self.assertIsNotNone(self._vt_collector.hashes_list)

    self.assertIn(
        'e2a24ab94f865caeacdf2c3ad015f31f23008ac6db8312c2cbfb32e4a5466ea2',
        self._vt_collector.hashes_list)


class _VTClient(object):
  """A VirusTotal client stub."""

  def __init__(self, analyses, status=200, content=b'data'):
    self.get_data = test_lib.Recorder(analyses)
    self.get = test_lib.Recorder(types.SimpleNamespace(
        status=status,
        content=types.SimpleNamespace(read=lambda: content)))


def _Analysis(link, **attributes):
  """Returns a behaviour analysis as returned by VirusTotal."""
  return {'attributes': attributes, 'links': {'self': link}}


class VTCollectorProcessTest(modules_test_base.ModuleTestBase):
  """Tests processing of the VirusTotal collector."""

  _module: virustotal.VTCollector  # pyrefly: ignore[bad-override-mutable-attribute]

  def setUp(self):
    super().setUp()
    self._InitModule(virustotal.VTCollector)
    self._directory = test_lib.UseTemporaryDirectory(self)

  def _SetUpModule(self, client, vt_type='pcap', directory=''):
    """Sets up the module with a client stub."""
    factory = test_lib.Recorder(client)
    test_lib.ReplaceAttribute(
        self, virustotal, 'vt',
        types.SimpleNamespace(Client=factory, error=vt.error))
    self._module.SetUp('hash1', 'key', vt_type, directory)
    return factory

  def testProcessPcap(self):
    """Tests that PCAP files are downloaded and stored."""
    client = _VTClient([
        _Analysis('link1', has_pcap=True),
        _Analysis('link2', has_pcap=False)])
    factory = self._SetUpModule(client)

    self._ProcessModule()

    self.assertEqual(factory.calls, [(('key',), {})])
    self.assertEqual(
        client.get_data.calls, [(('/files/hash1/behaviours',), {})])
    self.assertEqual(client.get.calls, [(('link1/pcap',), {})])
    files = self._DownstreamGetContainer(containers.File)
    # pyrefly: ignore[missing-attribute]
    self.assertEqual([item.name for item in files], ['hash1'])
    self.assertEqual(
        # pyrefly: ignore[missing-attribute]
        files[0].path, os.path.join(self._module.directory, 'hash1.pcap'))
    # pyrefly: ignore[no-matching-overload]
    with open(files[0].path, 'rb') as file_object:
      self.assertEqual(file_object.read(), b'data')

  def testProcessEvtx(self):
    """Tests that an EVTX archive is extracted."""
    path = os.path.join(self._directory, 'source.zip')
    with zipfile.ZipFile(path, 'w') as archive:
      archive.writestr('log.evtx', b'events')
    with open(path, 'rb') as file_object:
      content = file_object.read()
    output = os.path.join(self._directory, 'output', 'new')
    self._SetUpModule(
        _VTClient([_Analysis('link', has_evtx=True)], content=content),
        vt_type='evtx', directory=output)

    self._ProcessModule()

    directories = self._DownstreamGetContainer(containers.Directory)
    self.assertEqual(
        # pyrefly: ignore[missing-attribute]
        [item.path for item in directories],
        [os.path.abspath(os.path.join(output, 'hash1.evtx_extract'))])
    # pyrefly: ignore[missing-attribute]
    with open(os.path.join(directories[0].path, 'log.evtx'), 'rb') as log:
      self.assertEqual(log.read(), b'events')

  @parameterized.named_parameters(
      ('status', 404, b'data'), ('empty', 200, b''))
  def testProcessDownloadFailure(self, status, content):
    """Tests downloads that return nothing."""
    self._SetUpModule(_VTClient(
        [_Analysis('link', has_pcap=True)], status=status, content=content))

    with self.assertLogs(self._module.logger, level='WARNING') as logs:
      self._ProcessModule()

    self.assertIn('File not found link/pcap', logs.output[0])
    self.assertEqual(self._DownstreamGetContainer(containers.File), [])
    self.assertEqual(os.listdir(self._module.directory), [])

  def testProcessAPIError(self):
    """Tests a hash that VirusTotal does not have."""
    client = _VTClient([])
    client.get_data = test_lib.Recorder(vt.error.APIError('NotFoundError', ''))
    self._SetUpModule(client)

    with self.assertLogs(self._module.logger, level='WARNING') as logs:
      self._ProcessModule()

    self.assertIn('Hash not found on VT: hash1', logs.output[0])

  @parameterized.named_parameters(
      ('no_hashes', '', 'key', 'pcap', 'at least one hash'),
      ('no_type', 'hash', 'key', '', 'specify a vt_type'),
      ('no_key', 'hash', '', 'pcap', 'API key'))
  def testSetUpErrors(self, hashes, key, vt_type, error):
    """Tests missing arguments."""
    with self.assertRaisesRegex(errors.DFTimewolfError, error):
      self._module.SetUp(hashes, key, vt_type, self._directory)

  def testSetUpNoClient(self):
    """Tests a client that cannot be created."""
    with self.assertRaisesRegex(
        errors.DFTimewolfError, 'Error creating VirusTotal Client'):
      self._SetUpModule(None)

  def testSetUpBadDirectory(self):
    """Tests an output directory that cannot be created."""
    path = os.path.join(self._directory, 'file')
    with open(path, 'wb'):
      pass
    with self.assertRaisesRegex(
        errors.DFTimewolfError, 'error while creating the output directory'):
      self._module.SetUp('hash', 'key', 'pcap', os.path.join(path, 'child'))


if __name__ == '__main__':
  unittest.main()
