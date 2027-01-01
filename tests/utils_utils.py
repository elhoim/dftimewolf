# -*- coding: utf-8 -*-
"""Tests for the helper to load files from utils."""

import os
import unittest

from tests.lib import test_lib
from utils import utils


class ReadExportScriptTest(unittest.TestCase):
  """Tests the ReadExportScript function."""

  def testReadExportScript(self):
    """Tests that a file next to the module is read."""
    directory = test_lib.CreateTemporaryDirectory(self)
    path = os.path.join(directory, 'script.sh')
    with open(path, 'w', encoding='utf-8') as file_object:
      file_object.write('echo export\n')

    self.assertEqual(utils.ReadExportScript(path), 'echo export\n')
    self.assertIn(
        '{archive_bucket',
        utils.ReadExportScript('export_machine_startup_script.sh'))

  def testReadExportScriptMissing(self):
    """Tests that a missing file raises."""
    with self.assertRaisesRegex(
        OSError, 'Could not open/read/close the Export script .*missing.sh'):
      utils.ReadExportScript('missing.sh')


if __name__ == '__main__':
  unittest.main()
