#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Tests for the attribute container interface."""

import unittest

import pandas as pd

from dftimewolf.lib.containers import interface


class AttributeContainerTest(unittest.TestCase):
  """Tests for the attribute container interface."""

  def testGetAttributeNames(self):
    """Tests the GetAttributeNames function."""
    attribute_container = interface.AttributeContainer()
    attribute_container.attribute_name = 'attribute_name'  # pyrefly: ignore[missing-attribute]
    attribute_container.attribute_value = 'attribute_value'  # pyrefly: ignore[missing-attribute]

    expected_attribute_names = [
        'attribute_name', 'attribute_value', 'metadata']

    attribute_names = sorted(attribute_container.GetAttributeNames())

    self.assertEqual(attribute_names, expected_attribute_names)

  def testSetMetadata(self):
    """Tests setting and retrieving metadata set on a container."""
    cont = interface.AttributeContainer()
    cont.SetMetadata('source_module', 'example_module_name')

    self.assertEqual(len(cont.metadata.keys()), 1)
    self.assertEqual(cont.metadata['source_module'], 'example_module_name')


class _FrameContainer(interface.AttributeContainer):
  """A container with a data frame member."""

  CONTAINER_TYPE = 'frame'

  def __init__(self, data_frame):
    super().__init__()
    self.data_frame = data_frame


class AttributeContainerEqualityTest(unittest.TestCase):
  """Tests the equality operator of AttributeContainer."""

  def testEquality(self):
    """Tests equal and unequal containers."""
    first = _FrameContainer(pd.DataFrame([1]))
    second = _FrameContainer(pd.DataFrame([1]))
    second.SetMetadata('key', 'value')
    self.assertTrue(first == second)
    self.assertFalse(first == _FrameContainer(pd.DataFrame([2])))
    self.assertFalse(first == _FrameContainer(None))
    self.assertFalse(_FrameContainer(None) == first)
    self.assertFalse(first == 'first')

  def testDifferentContainerType(self):
    """Tests that a different CONTAINER_TYPE is not equal."""
    first = _FrameContainer(1)
    second = _FrameContainer(1)
    second.CONTAINER_TYPE = 'other'  # pylint: disable=invalid-name
    self.assertFalse(first == second)

  def testGivenMetadataAndPrivateAttributes(self):
    """Tests metadata of the constructor, and hidden private attributes."""
    container = interface.AttributeContainer(metadata={'key': 'value'})
    setattr(container, '_private', 1)
    self.assertEqual(container.metadata, {'key': 'value'})
    self.assertEqual(container.GetAttributeNames(), ['metadata'])

  def testMissingAttribute(self):
    """Tests that a missing attribute is not equal."""
    first = _FrameContainer(1)
    second = _FrameContainer(1)
    setattr(first, 'extra', 2)
    self.assertFalse(first == second)


if __name__ == '__main__':
  unittest.main()
