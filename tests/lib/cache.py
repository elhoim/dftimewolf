# -*- coding: utf-8 -*-
"""Tests for the cache module."""

import unittest

from dftimewolf.lib import cache


class DFTWCacheTest(unittest.TestCase):
  """Tests the DFTWCache class."""

  def testAddAndGet(self):
    """Tests the AddToCache and GetFromCache functions."""
    cache_ = cache.DFTWCache()
    self.assertIsNone(cache_.GetFromCache('name'))
    self.assertEqual(cache_.GetFromCache('name', 'default'), 'default')

    cache_.AddToCache('name', 'first')
    cache_.AddToCache('name', 'second')
    self.assertEqual(cache_.GetFromCache('name', 'default'), 'second')

  def testDedicatedValues(self):
    """Tests the recipe name, CLI arguments and workflow UUID functions."""
    cache_ = cache.DFTWCache()
    cache_.SetRecipeName('recipe')
    cache_.SetCLIArgs('dftimewolf recipe')
    cache_.SetWorkflowUUID('uuid')

    self.assertEqual(cache_.GetRecipeName(), 'recipe')
    self.assertEqual(cache_.GetCLIArgs(), 'dftimewolf recipe')
    self.assertEqual(cache_.GetWorkflowUUID(), 'uuid')
    self.assertFalse(cache_.KeepsResumeKeys())


if __name__ == '__main__':
  unittest.main()
