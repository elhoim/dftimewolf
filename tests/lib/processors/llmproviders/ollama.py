"""Tests the Ollama LLMprocessor module."""

import json
import types
import unittest
from unittest import mock

import requests

from dftimewolf import config
from dftimewolf.lib.processors.llmproviders import ollama
from tests.lib import test_lib


def GetMockedResponse(*args, **kwargs):
  """Gets a mocked requests Response."""
  response = mock.MagicMock(spec=requests.Response)
  response.status_code = 200
  if args[0].endswith('generate'):
    prompt = kwargs['json']['prompt']
    response.json.return_value = {
      'response': f'generate response to {prompt}'}
  elif args[0].endswith('chat'):
    prompt = kwargs['json']['messages'][-1]['content']
    response.json.return_value = {
      'message': {
        'role': 'assistant', 'content': f'chat response to {prompt}'
      }
    }
  return response


class OllamaLLMProviderTest(unittest.TestCase):
  """Tests for the OllamaLLMProvider."""

  def setUp(self):
    config.Config.LoadExtraData(json.dumps(
        {
            'llm_providers': {
                'ollama': {
                    'options': {
                        'server_url': 'http://fake.ollama:11434'
                    },
                    'models': {
                        'gemma': {
                            'options': {
                                'temperature': 0.1
                            },
                            'tasks': ['test_task']
                        }
                    }
                }
            }
        }
    ).encode('utf-8'))
    self.provider = ollama.OllamaLLMProvider()

  def tearDown(self):
    config.Config.ClearExtra()

  def testInit(self):
    """Tests the provider is initialized."""
    self.assertIsNotNone(self.provider)
    self.assertEqual(self.provider.chat_history, [])

  @mock.patch.object(
      requests.sessions.Session, 'post', side_effect=GetMockedResponse
  )
  def testGenerate(self, mock_post):
    """Tests the Generate method."""
    response = self.provider.Generate('blah', model='gemma')
    self.assertEqual(response, 'generate response to blah')
    mock_post.assert_called_with(
        'http://fake.ollama:11434/api/generate',
        headers={
            'Content-Type': 'application/json',
            'Accept': 'application/json'
        },
        json={
            'prompt': 'blah',
            'model': 'gemma',
            'stream': False,
            'options': {
                'temperature': 0.2,
                'num_predict': 8192
            }
        },
        allow_redirects=True
    )

  @mock.patch.object(
      requests.sessions.Session, 'post', side_effect=GetMockedResponse
  )
  def testGenerateWithHistory(self, mock_post):
    """Tests the GenerateWithHistory method."""
    response_first = self.provider.GenerateWithHistory(
        'who are you?', model='gemma'
    )
    self.assertEqual(response_first, 'chat response to who are you?')
    response_second = self.provider.GenerateWithHistory('why?', model='gemma')
    self.assertEqual(response_second, 'chat response to why?')
    mock_post.assert_called_with(
        'http://fake.ollama:11434/api/chat',
        headers={
            'Content-Type': 'application/json',
            'Accept': 'application/json'
        },
        json={
          'messages': [
              {
                  'role': 'user',
                  'content': 'who are you?'
              },
              {
                  'role': 'assistant',
                  'content': 'chat response to who are you?'
              },
              {
                  'role': 'user',
                  'content': 'why?'
              },
          ],
          'model': 'gemma',
          'stream': False,
          'options': {
            'temperature': 0.2,
            'num_predict': 8192
          }
        },
        allow_redirects=True
    )
    self.assertEqual(len(self.provider.chat_history), 4)
    self.assertEqual(
        self.provider.chat_history[3],
        {
            'role': 'assistant',
            'content': 'chat response to why?'
        }
    )


class OllamaLLMProviderOptionsTest(unittest.TestCase):
  """Tests request options and errors of the OllamaLLMProvider."""

  def setUp(self):
    super().setUp()
    test_lib.ReplaceAttribute(self, config.Config, '_extra_config', {
        'llm_providers': {'ollama': {
            'options': {'server_url': 'http://fake.ollama:11434'},
            'models': {'gemma': {'seed': 7, 'top_k': 3}}}}})
    self._provider = ollama.OllamaLLMProvider()

  def testRequestOptions(self):
    """Tests that arguments override the configuration and the defaults."""
    options = self._provider._get_request_options(  # pylint: disable=protected-access
        'gemma', {'top_k': 5, 'temperature': 0.9})
    self.assertEqual(options, {
        'temperature': 0.9, 'seed': 7, 'top_k': 5,
        'num_predict': ollama.DEFAULT_MAX_OUTPUT_TOKENS})

  def testGenerateError(self):
    """Tests that an HTTP error raises."""
    response = types.SimpleNamespace(status_code=500, text='failure')
    test_lib.ReplaceAttribute(
        self, self._provider, '_make_post_request',
        test_lib.Recorder(response))
    with self.assertRaisesRegex(
        ValueError, 'Error 500 when generating text: failure'):
      self._provider.Generate('prompt', 'gemma')


if __name__ == '__main__':
  unittest.main()
