# -*- coding: utf-8 -*-
"""Tests for the timesketch utils module."""

import unittest

from dftimewolf.lib import timesketch_utils
from dftimewolf.lib import cache
from dftimewolf.lib import errors
from dftimewolf.lib.containers import containers
from tests.lib import test_lib


class _ConfigAssistant(object):
  """A Timesketch configuration assistant stub."""

  def __init__(self, client):
    self.client = client
    self.saved = 0
    self.load_config_file = test_lib.Recorder()
    self.get_client = test_lib.Recorder(client)

  def save_config(self):  # pylint: disable=invalid-name
    """Stands in for ConfigAssistant.save_config."""
    self.saved += 1


class _Client(object):
  """A Timesketch client stub."""

  def __init__(self, credentials=None):
    self.credentials = credentials


class _CredentialStorage(object):
  """A credential storage stub, which records saved credentials."""

  def __init__(self):
    self.save_credentials = test_lib.Recorder()

  def CredentialStorage(self):  # pylint: disable=invalid-name
    """Stands in for crypto.CredentialStorage."""
    return self


class GetSketchIDFromAttributesTest(unittest.TestCase):
  """Tests the GetSketchIDFromAttributes function."""

  def testGetSketchID(self):
    """Tests attributes with and without a sketch URL."""
    attributes = [
        containers.TicketAttribute('text', 'Other', 'sketch/1/'),
        containers.TicketAttribute('text', 'Timesketch URL', 'no sketch'),
        containers.TicketAttribute(
            'text', 'Timesketch URL', 'http://host/sketch/42/')]
    self.assertEqual(
        timesketch_utils.GetSketchIDFromAttributes(attributes), 42)
    self.assertEqual(
        timesketch_utils.GetSketchIDFromAttributes(attributes[:2]), 0)


class GetApiClientTest(unittest.TestCase):
  """Tests the GetApiClient function."""

  def setUp(self):
    super().setUp()
    self._cache = cache.DFTWCache()
    self._configure = test_lib.Recorder()
    test_lib.ReplaceAttribute(
        self, timesketch_utils.config, 'configure_missing_parameters',
        self._configure)
    self._storage = _CredentialStorage()
    test_lib.ReplaceAttribute(self, timesketch_utils, 'crypto', self._storage)

  def _UseAssistant(self, assistant):
    """Makes the configuration module create the given assistant."""
    test_lib.ReplaceAttribute(
        self, timesketch_utils.config, 'ConfigAssistant',
        test_lib.Recorder(assistant))

  def testCachedClient(self):
    """Tests that a cached client is returned."""
    client = _Client()
    self._cache.AddToCache('timesketch_client', client)
    self.assertIs(timesketch_utils.GetApiClient(self._cache), client)
    self.assertEqual(self._configure.calls, [])

  def testNewClient(self):
    """Tests that a new client is configured, saved and cached."""
    client = _Client(credentials='credentials')
    assistant = _ConfigAssistant(client)
    self._UseAssistant(assistant)

    result = timesketch_utils.GetApiClient(self._cache, token_password='secret')

    self.assertIs(result, client)
    self.assertIs(self._cache.GetFromCache('timesketch_client'), client)
    self.assertEqual(
        assistant.get_client.calls, [((), {'token_password': 'secret'})])
    self.assertEqual(assistant.saved, 1)
    self.assertEqual(self._storage.save_credentials.calls, [(
        ('credentials',),
        {'config_assistant': assistant, 'password': 'secret'})])

  def testNewClientWithoutCredentials(self):
    """Tests that nothing is stored for a client without credentials."""
    self._UseAssistant(_ConfigAssistant(_Client()))
    timesketch_utils.GetApiClient(self._cache)
    self.assertEqual(self._storage.save_credentials.calls, [])

  def testConfigurationError(self):
    """Tests that an OSError during configuration raises."""
    assistant = _ConfigAssistant(_Client())
    self._UseAssistant(assistant)
    test_lib.ReplaceAttribute(
        self, timesketch_utils.config, 'configure_missing_parameters',
        test_lib.Recorder(OSError('read only')))

    with self.assertRaisesRegex(errors.DFTimewolfError, 'Unable to get'):
      timesketch_utils.GetApiClient(self._cache)
    self.assertEqual(assistant.get_client.calls, [])

  def testNoClient(self):
    """Tests that no client raises, and saves nothing."""
    assistant = _ConfigAssistant(None)
    self._UseAssistant(assistant)

    with self.assertRaisesRegex(errors.DFTimewolfError, 'Unable to get'):
      timesketch_utils.GetApiClient(self._cache)
    self.assertEqual(assistant.saved, 0)
    self.assertIsNone(self._cache.GetFromCache('timesketch_client'))


if __name__ == '__main__':
  unittest.main()
