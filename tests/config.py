# -*- coding: utf-8 -*-
"""Tests for the config module."""

import json
import os
import unittest

from dftimewolf import config
from dftimewolf.lib import errors
from tests.lib import test_lib


class ConfigTest(unittest.TestCase):
  """Tests the Config class."""

  def setUp(self):
    super().setUp()
    test_lib.ReplaceAttribute(self, config.Config, '_extra_config', {})

  def testLoadExtra(self):
    """Tests the LoadExtra, GetExtra and ClearExtra functions."""
    path = os.path.join(test_lib.CreateTemporaryDirectory(self), 'config.json')
    with open(path, 'w', encoding='utf-8') as file_object:
      json.dump({'section': {'key': 'value'}}, file_object)

    self.assertTrue(config.Config.LoadExtra(path))
    self.assertEqual(config.Config.GetExtra(), {'section': {'key': 'value'}})
    self.assertEqual(config.Config.GetExtra('section'), {'key': 'value'})
    self.assertEqual(config.Config.GetExtra('missing'), {})

    config.Config.ClearExtra()
    self.assertEqual(config.Config.GetExtra(), {})

  def testLoadExtraDataMerges(self):
    """Tests that later data adds to and overrides earlier data."""
    config.Config.LoadExtraData(b'{"a": 1, "b": 2}')
    config.Config.LoadExtraData(b'{"b": 3}')
    self.assertEqual(config.Config.GetExtra(), {'a': 1, 'b': 3})

  def testLoadExtraMissingFile(self):
    """Tests that LoadExtra returns False if the file cannot be read."""
    path = os.path.join(test_lib.CreateTemporaryDirectory(self), 'missing')
    self.assertFalse(config.Config.LoadExtra(path))
    self.assertEqual(config.Config.GetExtra(), {})

  def testLoadExtraDataInvalid(self):
    """Tests the LoadExtraData function with data that is not JSON."""
    with self.assertRaisesRegex(
        errors.BadConfigurationError, 'Unable to read configuration'):
      config.Config.LoadExtraData(b'{')
    self.assertEqual(config.Config.GetExtra(), {})


if __name__ == '__main__':
  unittest.main()
