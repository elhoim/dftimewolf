#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Tests the utils module."""

from __future__ import unicode_literals

import argparse
import datetime
import os
import shutil
import tarfile
import tempfile
import unittest
from unittest import mock

import pandas as pd

from dftimewolf.lib import utils
from tests.lib import test_lib


class UtilsTest(unittest.TestCase):
  """Tests for the utils module."""

  def setUp(self):
    """Test setup."""
    self.tmp_input_dir = tempfile.mkdtemp(prefix='dftimewolf-input')
    self.tmp_output_dir = tempfile.mkdtemp(prefix='dftimewolf-output')

  def tearDown(self):
    """Tears Down class."""
    if 'dftimewolf-input' in self.tmp_input_dir:
      shutil.rmtree(self.tmp_input_dir)
    if 'dftimewolf-output' in self.tmp_output_dir:
      shutil.rmtree(self.tmp_output_dir)

  @mock.patch('tempfile.mkdtemp')
  def testCompress(self, mock_mkdtemp):
    """Tests the utils.Compress() method."""
    test_data = 'SampleInput'
    test_name = 'test_file.txt'
    mock_mkdtemp.return_value = self.tmp_output_dir
    test_file = os.path.join(self.tmp_input_dir, test_name)
    with open(test_file, 'w') as test_file_fh:
      test_file_fh.write(test_data)

    output_file = utils.Compress(self.tmp_input_dir)
    self.assertTrue(os.path.exists(output_file))
    self.assertTrue(tarfile.is_tarfile(output_file))

    tar = tarfile.TarFile.open(output_file)
    member_name = tar.getmembers()[1].name
    self.assertIn(test_name, member_name)
    tar_member = tar.extractfile(member_name)
    self.assertIsNotNone(tar_member)
    member_data = tar_member.read()
    self.assertEqual(member_data, test_data.encode('utf-8'))

  def testWriteDataFrameToJsonl(self):
    """Tests the utils.WriteDataFrameToJsonl() method."""
    sample_df = pd.DataFrame([1], [0], ['foo'])
    expected_jsonl = '{"foo":1}\n'

    filename = utils.WriteDataFrameToJsonl(sample_df)

    with open(filename) as f:
      contents = ''.join(f.readlines())

    self.assertEqual(contents, expected_jsonl)


class CompressTest(unittest.TestCase):
  """Tests the Compress function."""

  def testCompressExistingFile(self):
    """Tests that Compress does not overwrite an existing archive."""
    source = os.path.join(test_lib.CreateTemporaryDirectory(self), 'source')
    with open(source, 'wb') as file_object:
      file_object.write(b'data')
    output_directory = test_lib.CreateTemporaryDirectory(self)
    existing = os.path.join(output_directory, 'source.tgz')
    with open(existing, 'wb') as file_object:
      file_object.write(b'existing')

    result = utils.Compress(source, output_directory)

    self.assertRegex(os.path.basename(result), r'^source-[a-z]{4}\.tgz$')
    with open(existing, 'rb') as file_object:
      self.assertEqual(file_object.read(), b'existing')
    with tarfile.open(result) as tar:
      members = tar.getmembers()
      self.assertEqual(len(members), 1)
      member_file = tar.extractfile(members[0])
      assert member_file
      self.assertEqual(member_file.read(), b'data')

  def testCompressMissingSource(self):
    """Tests that Compress raises if the source cannot be read."""
    directory = test_lib.CreateTemporaryDirectory(self)
    with self.assertRaisesRegex(RuntimeError, 'while compressing directory'):
      utils.Compress(os.path.join(directory, 'missing'), directory)


class ImportArgsFromDictTest(unittest.TestCase):
  """Tests the ImportArgsFromDict function and the formatter class."""

  def testImportArgs(self):
    """Tests replacement of tokens of all types."""
    date = datetime.datetime(2024, 1, 2, 3, 4, 5)
    args = {'name': 'value', 'date': date, 'number': 5}
    value = {
        'list': ['a-@name', '@date', 'since @date', '@number', '@unknown'],
        'tuple': ('@name', 1)}

    result = utils.ImportArgsFromDict(value, args)

    self.assertEqual(result, {
        'list': [
            'a-value', date, 'since 2024-01-02T03:04:05', 5, '@unknown'],
        'tuple': ('value', 1)})

  def testFormatterClass(self):
    """Tests that help keeps new lines and shows defaults."""
    parser = argparse.ArgumentParser(
        prog='test', description='first\nsecond',
        formatter_class=utils.DFTimewolfFormatterClass)
    parser.add_argument('--option', default='x', help='Option')

    help_text = parser.format_help()

    self.assertIn('first\nsecond', help_text)
    self.assertIn('Option (default: x)', help_text)


class FormatterTest(unittest.TestCase):
  """Tests the report formatter classes."""

  def testHTMLFormatter(self):
    """Tests the HTMLFormatter class."""
    formatter = utils.HTMLFormatter()
    self.assertEqual(formatter.FORMAT, 'html')
    self.assertEqual(formatter.IndentStart(), '<ul>')
    self.assertEqual(formatter.IndentText('a', level=3), '<li>a</li>')
    self.assertEqual(formatter.IndentEnd(), '</ul>')
    self.assertEqual(formatter.BoldText('a'), '<b>a</b>')
    self.assertEqual(
        formatter.Link('url', 'a'), '<a href="url" target="_blank">a</a>')
    self.assertEqual(formatter.ItalicText('a'), '<i>a</i>')
    self.assertEqual(formatter.UnderlineText('a'), '<u>a</u>')
    self.assertEqual(formatter.Line(), '<br/>')
    self.assertEqual(formatter.Heading('a', level=2), '<h2>a</h2>')
    self.assertEqual(formatter.Paragraph('a'), '<p>a</p>')

  def testMarkdownFormatter(self):
    """Tests the MarkdownFormatter class."""
    formatter = utils.MarkdownFormatter()
    self.assertEqual(formatter.FORMAT, 'markdown')
    self.assertEqual(formatter.IndentStart(), '')
    self.assertEqual(formatter.IndentText('a', level=2), '    + a\n')
    self.assertEqual(formatter.IndentEnd(), '')
    self.assertEqual(formatter.BoldText('a'), '**a**')
    self.assertEqual(formatter.Link('url', 'a'), '[a](url)')
    self.assertEqual(formatter.ItalicText('a'), '*a*')
    self.assertEqual(formatter.UnderlineText('a'), '**_a_**')
    self.assertEqual(formatter.Line(), '\n\n')
    self.assertEqual(formatter.Heading('a', level=2), '## a\n')
    self.assertEqual(formatter.Paragraph('a'), 'a\n')
