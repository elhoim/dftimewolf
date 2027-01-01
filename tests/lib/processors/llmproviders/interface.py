# -*- coding: utf-8 -*-
"""Tests for the interface module."""

import unittest

from dftimewolf import config
from dftimewolf.lib.processors.llmproviders import interface
from tests.lib import test_lib


class _Provider(interface.LLMProvider):
  """A provider that returns the prompt. It is not registered."""

  NAME = 'echo'

  def Generate(self, prompt, model, **kwargs):
    return f'{model:s}: {prompt:s}'

  def GenerateWithHistory(self, prompt, model, **kwargs):
    return f'{model:s} with history: {prompt:s}'


class LLMProviderTest(unittest.TestCase):
  """Tests the LLMProvider class."""

  def _UseConfiguration(self, configuration):
    """Replaces the configuration."""
    test_lib.ReplaceAttribute(
        self, config.Config, '_extra_config', configuration)

  def testLoadConfig(self):
    """Tests that options and models are loaded."""
    self._UseConfiguration(
        {'llm_providers': {'echo': {'options': {'a': 1}, 'models': {'m': 2}}}})
    provider = _Provider()
    self.assertEqual((provider.options, provider.models), ({'a': 1}, {'m': 2}))

  def testLoadConfigErrors(self):
    """Tests missing parts of the configuration."""
    test_cases = [
        ({}, 'No LLM configarations found'),
        ({'llm_providers': {'other': {}}}, 'echo not found or empty'),
        ({'llm_providers': {'echo': {'models': {}}}}, 'Connection options'),
        ({'llm_providers': {'echo': {'options': {}}}}, 'No model settings')]
    for configuration, error in test_cases:
      with self.subTest(error):
        self._UseConfiguration(configuration)
        with self.assertRaisesRegex(RuntimeError, error):
          _Provider()

  def testBaseGenerate(self):
    """Tests that the base Generate is not implemented."""
    self._UseConfiguration(
        {'llm_providers': {'echo': {'options': {}, 'models': {}}}})
    with self.assertRaises(NotImplementedError):
      interface.LLMProvider.Generate(_Provider(), 'prompt', 'model')

  def testGenerateFromTemplate(self):
    """Tests templates with and without history."""
    self._UseConfiguration(
        {'llm_providers': {'echo': {'options': {}, 'models': {}}}})
    provider = _Provider()
    self.assertEqual(
        provider.GenerateFromTemplate('Hi {name}', 'm', name='Wolf'),
        'm: Hi Wolf')
    self.assertEqual(
        provider.GenerateFromTemplateWithHistory('Hi {name}', 'm', name='Wolf'),
        'm with history: Hi Wolf')


if __name__ == '__main__':
  unittest.main()
