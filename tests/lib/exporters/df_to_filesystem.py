"""Tests for filesystem export of Dataframe containers module."""

import os
import tempfile

from absl.testing import absltest

import pandas as pd

from dftimewolf.lib.containers import containers
from dftimewolf.lib import errors
from dftimewolf.lib.exporters import df_to_filesystem
from tests.lib import modules_test_base
from tests.lib import test_lib


# pylint: disable=line-too-long
_INPUT_DF = pd.DataFrame(
    data=[['2024-11-01T00:00:01', 'value_1', 'value_2', 'value_3'],
          ['2024-11-01T00:00:02', 'value_4', None, True],
          ['2024-11-01T00:00:03', 1, 1.1, 1.11111111111],
          ['2024-11-01T00:00:04',
           {'key_4': 'value_5', 'key_5': 'value_6'},
           ['value_7', 'value_8', 'Value_9'],
           '']],
    columns=['datetime', 'key_1', 'key_2', 'key_3'])

_EXPECTED_JSONL = """{"datetime":"2024-11-01T00:00:01","key_1":"value_1","key_2":"value_2","key_3":"value_3"}
{"datetime":"2024-11-01T00:00:02","key_1":"value_4","key_2":null,"key_3":true}
{"datetime":"2024-11-01T00:00:03","key_1":1,"key_2":1.1,"key_3":1.1111111111}
{"datetime":"2024-11-01T00:00:04","key_1":{"key_4":"value_5","key_5":"value_6"},"key_2":["value_7","value_8","Value_9"],"key_3":""}
"""

_EXPECTED_CSV = """datetime,key_1,key_2,key_3
2024-11-01T00:00:01,value_1,value_2,value_3
2024-11-01T00:00:02,value_4,,True
2024-11-01T00:00:03,1,1.1,1.11111111111
2024-11-01T00:00:04,"{'key_4': 'value_5', 'key_5': 'value_6'}","['value_7', 'value_8', 'Value_9']",
"""

_EXPECTED_MD = """| datetime            | key_1                                    | key_2                             | key_3         |
|:--------------------|:-----------------------------------------|:----------------------------------|:--------------|
| 2024-11-01T00:00:01 | value_1                                  | value_2                           | value_3       |
| 2024-11-01T00:00:02 | value_4                                  |                                   | True          |
| 2024-11-01T00:00:03 | 1                                        | 1.1                               | 1.11111111111 |
| 2024-11-01T00:00:04 | {'key_4': 'value_5', 'key_5': 'value_6'} | ['value_7', 'value_8', 'Value_9'] |               |"""
# pylint: enable=line-too-long


class DataFrameToDiskExporterTest(modules_test_base.ModuleTestBase):
  """Tests DataFrameToDiskExporter."""

  def setUp(self):
    """Setup."""
    self._InitModule(df_to_filesystem.DataFrameToDiskExporter)

    self._out_dir = tempfile.mkdtemp()
    self._module.StoreContainer(container=containers.DataFrame(
      data_frame=_INPUT_DF,
      description='A test dataframe',
      name='test_dataframe'))

  def tearDown(self):
    """Clean up after tests."""
    super().tearDown()

    try:
      os.unlink('./test_dataframe.jsonl')
    except Exception:  # pylint: disable=broad-exception-caught
      pass

  def test_Defaults(self):
    """Tests operation with no params specified."""
    self._module.SetUp(output_formats='',
                       output_directory='')
    self._ProcessModule()

    out_containers = self._module.GetContainers(containers.File)
    self.assertLen(out_containers, 1)
    self.assertEqual(out_containers[0].path, './test_dataframe.jsonl')

    with open(out_containers[0].path, 'r') as f:
      self.assertEqual(f.read(), _EXPECTED_JSONL)

  def test_JSONL(self):
    """Tests outputting JSONL."""
    self._module.SetUp(output_formats='jsonl',
                       output_directory=self._out_dir)
    self._ProcessModule()

    out_containers = self._module.GetContainers(containers.File)
    self.assertLen(out_containers, 1)

    self.assertEndsWith(out_containers[0].path, '.jsonl')
    with open(out_containers[0].path, 'r') as f:
      self.assertEqual(f.read(), _EXPECTED_JSONL)

  def test_CSV(self):
    """Tests outputting CSV."""
    self._module.SetUp(output_formats='csv',
                       output_directory=self._out_dir)
    self._ProcessModule()

    out_containers = self._module.GetContainers(containers.File)
    self.assertLen(out_containers, 1)

    self.assertEndsWith(out_containers[0].path, '.csv')
    with open(out_containers[0].path, 'r') as f:
      self.assertEqual(f.read(), _EXPECTED_CSV)

  def test_Markdown(self):
    """Tests outputting markdown."""
    self._module.SetUp(output_formats='markdown',
                       output_directory=self._out_dir)
    self._ProcessModule()

    out_containers = self._module.GetContainers(containers.File)
    self.assertLen(out_containers, 1)

    self.assertEndsWith(out_containers[0].path, '.md')
    with open(out_containers[0].path, 'r') as f:
      self.assertEqual(f.read(), _EXPECTED_MD)

  def test_Multiple(self):
    """Tests that multiple outputs are generated when specified."""
    self._module.SetUp(output_formats='jsonl,csv,markdown',
                       output_directory=self._out_dir)
    self._ProcessModule()

    out_containers = self._module.GetContainers(containers.File)
    self.assertLen(out_containers, 3)

    actual_results = []
    expected_results = (_EXPECTED_JSONL, _EXPECTED_CSV, _EXPECTED_MD)

    for c in out_containers:
      with open(c.path, 'r') as f:
        actual_results.append(f.read())

    self.assertCountEqual(actual_results, expected_results)

  def test_InvalidFormat(self):
    """Tests an error is thrown when an invalid format is selected."""
    with self.assertRaisesRegex(
        errors.DFTimewolfError, r'Invalid format\(s\) specified: foobar'):
      self._module.SetUp(output_formats='jsonl,foobar',
                         output_directory=self._out_dir)

  def test_Callback(self):
    """Tests registering a streaming callback."""
    self._module.SetUp(output_formats='jsonl',
                       output_directory=self._out_dir)
    # Not calling self._ProcessModule; storing a container after setup.
    self._UpstreamStoreContainer(container=containers.DataFrame(
      data_frame=_INPUT_DF,
      description='A test dataframe',
      name='test_dataframe'))

    self._container_manager.WaitForCallbackCompletion()

    out_containers = self._module.GetContainers(containers.File)
    self.assertLen(out_containers, 1)

    with open(out_containers[0].path, 'r') as f:
      self.assertEqual(f.read(), _EXPECTED_JSONL)

  def test_filename_clash(self):
    """Tests existing files are not overwritten."""
    existing_file = f'{self._out_dir}/test_dataframe.jsonl'
    with open(existing_file, 'w') as fh:
      fh.write('foobar')

    self._module.SetUp(output_formats='jsonl',
                       output_directory=self._out_dir)
    self._ProcessModule()

    out_containers = self._module.GetContainers(containers.File)
    self.assertLen(out_containers, 1)

    self.assertNotEqual(existing_file, out_containers[0].path)
    self.assertEndsWith(out_containers[0].path, '.jsonl')
    with open(out_containers[0].path, 'r') as f:
      self.assertEqual(f.read(), _EXPECTED_JSONL)


class DataFrameToDiskExporterEdgeTest(modules_test_base.ModuleTestBase):
  """Tests file names and the output directory of the exporter."""

  # pyrefly: ignore[bad-override-mutable-attribute]
  _module: df_to_filesystem.DataFrameToDiskExporter

  # pylint: disable=protected-access

  def setUp(self):
    super().setUp()
    self._InitModule(df_to_filesystem.DataFrameToDiskExporter)
    self._directory = test_lib.CreateTemporaryDirectory(self)

  def testDefaults(self):
    """Tests the default output directory and format."""
    self._module.SetUp('', '')
    self.assertEqual(self._module._output_dir, './')
    self.assertEqual(self._module._formats, ['jsonl'])

  def testOutputDirectory(self):
    """Tests a new directory, and a path that is a file."""
    path = os.path.join(self._directory, 'new')
    self._module.SetUp('', path)
    self.assertTrue(os.path.isdir(path))

    path = os.path.join(self._directory, 'file')
    with open(path, 'wb'):
      pass
    with self.assertRaisesRegex(errors.DFTimewolfError, 'is not a directory'):
      self._module.SetUp('', path)

  def testExistingFile(self):
    """Tests that an existing file is kept, and a leading hyphen removed."""
    existing = os.path.join(self._directory, 'a_b.csv')
    with open(existing, 'wb') as file_object:
      file_object.write(b'existing')
    self._module.SetUp('csv', self._directory)
    self._module.StoreContainer(
        containers.DataFrame(pd.DataFrame([{'x': 1}]), 'd', '-a b'))

    self._module.Process()

    files = self._DownstreamGetContainer(containers.File)
    self.assertEqual(len(files), 1)
    # pyrefly: ignore[missing-attribute]
    self.assertRegex(files[0].name, r'^a_b_[a-z]{4}\.csv$')
    with open(existing, 'rb') as file_object:
      self.assertEqual(file_object.read(), b'existing')
    # pyrefly: ignore[missing-attribute]
    with open(files[0].path, encoding='utf-8') as file_object:
      # pandas can write an extra carriage return on Windows.
      lines = [line for line in file_object.read().splitlines() if line]
      self.assertEqual(lines, ['x', '1'])


if __name__ == '__main__':
  absltest.main()
