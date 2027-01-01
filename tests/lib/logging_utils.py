# -*- coding: utf-8 -*-
"""Tests for the logging utils module."""

import logging
import os
import unittest

from dftimewolf.lib import logging_utils
from tests.lib import test_lib


class LoggingUtilsTest(unittest.TestCase):
  """Tests the logging utility functions and classes."""

  def _CreateRecord(self, level: int) -> logging.LogRecord:
    """Creates a log record with the message 'message'."""
    return logging.LogRecord('name', level, 'path', 1, 'message', None, None)

  def testGenerateTempLogFile(self):
    """Tests the GenerateTempLogFile function."""
    directory = test_lib.UseTemporaryDirectory(self)

    path = logging_utils.GenerateTempLogFile()

    self.assertEqual(os.path.dirname(path), directory)
    self.assertRegex(
        os.path.basename(path), r'^dftimewolf-run-\d{8}_\d{6}_.*\.log$')
    self.assertEqual(os.path.getsize(path), 0)

  def testFormatColorized(self):
    """Tests that format colors the message and restores the record."""
    formatter = logging_utils.WolfFormatter(handler_level=logging.INFO)
    record = self._CreateRecord(logging.ERROR)

    result = formatter.format(record)

    self.assertTrue(result.endswith('ERROR    \u001b[0;91mmessage\u001b[0m'))
    self.assertEqual(record.msg, 'message')

  def testFormatWithoutColor(self):
    """Tests format without colors, and for a level without a color."""
    formatter = logging_utils.WolfFormatter(
        handler_level=logging.INFO, colorize=False)
    result = formatter.format(self._CreateRecord(logging.ERROR))
    self.assertTrue(result.endswith('ERROR    message'))
    self.assertNotIn('\u001b', result)

    formatter = logging_utils.WolfFormatter(handler_level=logging.INFO)
    result = formatter.format(self._CreateRecord(5))
    self.assertTrue(result.endswith('Level 5  message'))

  def testFormatDebugHandler(self):
    """Tests that a debug handler also formats the thread name."""
    formatter = logging_utils.WolfFormatter(
        handler_level=logging.DEBUG, colorize=False)
    record = self._CreateRecord(logging.INFO)
    record.threadName = 'TestThread'

    result = formatter.format(record)

    self.assertIn('[TestThread            ] message', result)


if __name__ == '__main__':
  unittest.main()
