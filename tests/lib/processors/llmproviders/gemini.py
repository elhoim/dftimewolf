# -*- coding: utf-8 -*-
"""Tests for Gemini LLMProvider."""

import json
import types
import unittest
from unittest import mock

from dftimewolf import config
from dftimewolf.lib.processors.llmproviders import gemini
from tests.lib import test_lib


GEMINI_CONFIG = {
    'llm_providers': {
        'gemini': {
            'options': {
                'api_key': ''
            },
            'models': {
                'fake-gemini': {
                    'options': {
                        'generative_config': {
                            'temperature': 0.2,
                            'max_output_tokens': 8192,
                        },
                        'safety_settings': [],
                        'system_instruction': 'You are a wolf, a timewolf.'
                    },
                    'tasks': [
                        'generate'
                    ]
                }
            }
        }
    }
}


class GeminiLLMProviderTest(unittest.TestCase):
  """Test for the GeminiLLMProvider."""

  @mock.patch('google.generativeai.configure')
  def test_configure_api_key(self, mock_gen_config):
    """Tests the configuration with an API key."""
    config.Config.LoadExtraData(json.dumps(
        {
            'llm_providers': {
                'gemini': {
                    'options': {
                        'api_key': 'test_api_key',
                    },
                    'models': {
                    }
                }
            }
        }
    ).encode('utf-8'))
    provider = gemini.GeminiLLMProvider()

    self.assertEqual(provider.options['api_key'], 'test_api_key')
    mock_gen_config.assert_called_with(api_key='test_api_key')

  @mock.patch('google.generativeai.configure')
  @mock.patch(
      'google.oauth2.service_account.Credentials.from_service_account_info')
  def test_configure_service_account_key(self, mock_info, mock_gen_config):
    """Tests the configuration with a service account key."""
    mock_service_account = mock.MagicMock()
    mock_info.return_value = mock_service_account
    config.Config.LoadExtraData(json.dumps(
        {
            'llm_providers': {
                'gemini': {
                    'options': {
                        'sa_path': 'test_sa_path',
                    },
                    'models': {
                    }
                }
            }
        }
    ).encode('utf-8'))

    with mock.patch(
        'builtins.open',
        new=mock.mock_open(read_data='{"service key": [1]}')) as _:
      provider = gemini.GeminiLLMProvider()

    self.assertEqual(provider.options['sa_path'], 'test_sa_path')
    mock_info.assert_called_with({"service key": [1]})
    self.assertEqual(provider.options['sa_path'], 'test_sa_path')
    mock_gen_config.assert_called_with(
        credentials=mock_service_account
    )

  @mock.patch.dict(
      gemini.os.environ,
      values={'GOOGLE_API_KEY': 'fake_env_key'},
      clear=True
  )
  @mock.patch('google.generativeai.configure')
  @mock.patch('google.generativeai.GenerativeModel', autospec=True)
  def test_generate(self, mock_gen_model, mock_gen_config):
    """Tests the generate method."""
    mock_gen_model.return_value.generate_content.return_value.text = (
        'test generate'
    )

    config.Config.LoadExtraData(json.dumps(GEMINI_CONFIG).encode('utf-8'))
    provider = gemini.GeminiLLMProvider()
    resp = provider.Generate(prompt='123', model='fake-gemini')

    self.assertEqual(resp, 'test generate')
    mock_gen_config.assert_called_once_with(api_key='fake_env_key')
    mock_gen_model.assert_called_once_with(
        model_name='fake-gemini',
        generation_config={
            'temperature': 0.2,
            'max_output_tokens': 8192,
        },
        safety_settings=[],
        system_instruction='You are a wolf, a timewolf.'
    )

  @mock.patch.dict(
      gemini.os.environ,
      values={'GOOGLE_API_KEY': 'fake_env_key'},
      clear=True
  )
  @mock.patch('google.generativeai.configure')
  @mock.patch('google.generativeai.GenerativeModel', autospec=True)
  def test_generate_with_history(self, mock_gen_model, mock_gen_config):
    """Tests the GenerateWithHistory method."""
    chat_instance = mock.MagicMock()
    mock_gen_model.return_value.start_chat.return_value = chat_instance
    chat_instance.send_message.return_value.text = 'test generate'
    config.Config.LoadExtraData(json.dumps(GEMINI_CONFIG).encode('utf-8'))

    provider = gemini.GeminiLLMProvider()
    resp = provider.GenerateWithHistory(prompt='123', model='fake-gemini')
    self.assertEqual(resp, 'test generate')
    mock_gen_config.assert_called_once_with(
        api_key='fake_env_key'
    )
    mock_gen_model.assert_called_once_with(
        model_name='fake-gemini',
        generation_config={
            'temperature': 0.2,
            'max_output_tokens': 8192,
        },
        safety_settings=[],
        system_instruction='You are a wolf, a timewolf.'
    )

  @mock.patch.dict(
      gemini.os.environ,
      values={'GOOGLE_API_KEY': 'fake_env_key'},
      clear=True
  )
  def test_generate_from_template(self):
    """Tests the GenerateFromTemplate method."""
    provider = gemini.GeminiLLMProvider()

    with mock.patch.object(provider, 'Generate') as mock_generate:
      with self.subTest('valid template'):
        template = 'This is a test message from {name} {surname}.'
        kwargs = {'name': 'Bob', 'surname': 'Smith'}
        _ = provider.GenerateFromTemplate(
            template=template,
            model='fake-gemini',
            **kwargs
        )
        mock_generate.assert_called_with(
            prompt='This is a test message from Bob Smith.',
            model='fake-gemini',
            name='Bob',
            surname='Smith'
        )

      with self.subTest('missing keyword'):
        template = 'This is a test message from {name} {surname}.'
        kwargs = {'name': 'Bob'}
        with self.assertRaises(KeyError):
          _ = provider.GenerateFromTemplate(
              template=template,
              model='fake-gemini',
              **kwargs
          )


class _Model(object):
  """A generative model stub, which is also its own chat session."""

  def __init__(self, result, history=()):
    self.generate_content = test_lib.Recorder(result)
    self.send_message = test_lib.Recorder(result)
    self.history = list(history)

  def start_chat(self):  # pylint: disable=invalid-name
    """Stands in for GenerativeModel.start_chat."""
    return self


class GeminiLLMProviderErrorTest(unittest.TestCase):
  """Tests errors and chat history of the GeminiLLMProvider."""

  def setUp(self):
    super().setUp()
    test_lib.ReplaceAttribute(
        self, config.Config, '_extra_config', GEMINI_CONFIG)
    test_lib.ReplaceAttribute(
        self, gemini, 'os', types.SimpleNamespace(
            environ={'API_KEY': 'key'}))
    test_lib.ReplaceAttribute(
        self, gemini.genai, 'configure', test_lib.Recorder())

  def _UseModel(self, provider, model):
    """Makes the provider use the model stub."""
    test_lib.ReplaceAttribute(
        self, provider, '_get_model', test_lib.Recorder(model))

  def testNoCredentials(self):
    """Tests that an API key or service account is required."""
    gemini.os.environ.clear()
    with self.assertRaisesRegex(RuntimeError, 'Could not authenticate'):
      gemini.GeminiLLMProvider()

  def testGenerateErrors(self):
    """Tests that errors of the model are logged and raised."""
    provider = gemini.GeminiLLMProvider()
    self._UseModel(provider, _Model(ValueError('broken')))
    for method in (provider.Generate, provider.GenerateWithHistory):
      with self.assertLogs(gemini.log, level='WARNING') as logs:
        with self.assertRaisesRegex(ValueError, 'broken'):
          method('prompt', 'fake-gemini')
      self.assertIn('Exception while calling Genai: broken', logs.output[0])

  def testEmptyHistoryIsPatched(self):
    """Tests that empty messages of the history get a text."""
    provider = gemini.GeminiLLMProvider()
    empty = types.SimpleNamespace(parts=[])
    full = types.SimpleNamespace(parts=['part'])
    model = _Model(types.SimpleNamespace(text='reply'), [empty, full])
    self._UseModel(provider, model)

    self.assertEqual(
        provider.GenerateWithHistory('prompt', 'fake-gemini'), 'reply')

    self.assertEqual([part.text for part in empty.parts], ['ack'])
    self.assertEqual(full.parts, ['part'])
    self.assertEqual(model.history, [empty, full])

  def testPatchWithoutChatSession(self):
    """Tests that nothing happens without a chat session."""
    provider = gemini.GeminiLLMProvider()
    provider._PatchEmptyChatHistory()  # pylint: disable=protected-access
    self.assertIsNone(provider.chat_session)

  def testAskGemini(self):
    """Tests the AskGemini alias."""
    provider = gemini.GeminiLLMProvider()
    generate = test_lib.Recorder('answer')
    test_lib.ReplaceAttribute(self, provider, 'Generate', generate)

    self.assertEqual(provider.AskGemini('question'), 'answer')
    self.assertEqual(generate.calls, [(('question', 'gemini-1.5-pro'), {})])


if __name__ == '__main__':
  unittest.main()
