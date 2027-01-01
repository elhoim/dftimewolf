# -*- coding: utf-8 -*-
"""Tests for OpenTelemetry integration."""

import os
import sys
import types
from typing import Any, cast
import unittest
from unittest import mock

try:
  # pylint: disable=unused-import
  import opentelemetry.exporter.otlp.proto.http.trace_exporter
  import opentelemetry.sdk.trace
  HAS_OPENTELEMETRY = True
except (ImportError, ModuleNotFoundError):
  HAS_OPENTELEMETRY = False

from dftimewolf import config
from dftimewolf.lib import module
from dftimewolf.lib import opentelemetry as dftw_opentelemetry
from dftimewolf.lib.opentelemetry import (
    SetupOpenTelemetry,
    add_attribute_to_current_span,
    add_event_to_current_span,
    get_current_span,
    safe_telemetry_call,
    start_span,
)
from tests.lib import test_lib


class OpenTelemetryTest(unittest.TestCase):
  """Tests for OpenTelemetry setup and helper functions."""

  def setUp(self):
    super().setUp()
    # Save environment state
    self._orig_otel_mode = os.environ.get('DFTIMEWOLF_OTEL_MODE')

  def tearDown(self):
    super().tearDown()
    # Restore environment state
    if self._orig_otel_mode is not None:
      os.environ['DFTIMEWOLF_OTEL_MODE'] = self._orig_otel_mode
    elif 'DFTIMEWOLF_OTEL_MODE' in os.environ:
      del os.environ['DFTIMEWOLF_OTEL_MODE']

  @mock.patch('dftimewolf.config.Config.GetExtra')
  def testSetupOpenTelemetryDisabled(self, mock_get_extra):
    """Tests that SetupOpenTelemetry handles disabled config gracefully."""
    mock_get_extra.return_value = {
        'type': 'google_cloud_spanner',
        'config': {'opentelemetry': {'enabled': False}}
    }
    SetupOpenTelemetry()

  @mock.patch('dftimewolf.config.Config.GetExtra')
  def testSetupOpenTelemetryInvalidMode(self, mock_get_extra):
    """Tests that SetupOpenTelemetry handles unsupported mode gracefully."""
    mock_get_extra.return_value = {
        'type': 'google_cloud_spanner',
        'config': {'opentelemetry': {'enabled': True, 'mode': 'unsupported_mode'}}
    }
    SetupOpenTelemetry()

  def testSetupOpenTelemetryCustomTracerProvider(self):
    """Tests initializing with a custom tracer provider."""
    mock_provider = mock.MagicMock()
    with mock.patch('opentelemetry.trace.set_tracer_provider') as mock_set:
      SetupOpenTelemetry(tracer_provider=mock_provider)
      mock_set.assert_called_once_with(mock_provider)

  @unittest.skipIf(not HAS_OPENTELEMETRY, 'Missing opentelemetry dependency.')
  @mock.patch('dftimewolf.config.Config.GetExtra')
  @mock.patch(
      'opentelemetry.exporter.otlp.proto.http.trace_exporter.OTLPSpanExporter'
  )
  @mock.patch('opentelemetry.sdk.trace.TracerProvider')
  def testSetupOpenTelemetryOtlpHttp(self, mock_provider_cls, mock_exporter_cls, mock_get_extra):
    """Tests SetupOpenTelemetry with otlp-http mode."""
    mock_get_extra.return_value = {
        'type': 'google_cloud_spanner',
        'config': {'opentelemetry': {'enabled': True, 'mode': 'otlp-http'}}
    }
    SetupOpenTelemetry()
    mock_exporter_cls.assert_called_once()
    mock_provider_cls.assert_called_once()

  def testSafeTelemetryCallDecoratorCatchesExceptions(self):
    """Tests that @safe_telemetry_call catches exceptions and returns None."""
    @safe_telemetry_call
    def failing_function():  # pylint: disable=invalid-name
      raise RuntimeError('Simulated telemetry failure')

    result = failing_function()
    self.assertIsNone(result)

  @mock.patch('dftimewolf.config.Config.GetExtra')
  def testGetCurrentSpan(self, mock_get_extra):
    """Tests get_current_span returns None when disabled, and active when enabled."""
    mock_get_extra.return_value = {
        'type': 'google_cloud_spanner',
        'config': {'opentelemetry': {'enabled': False}}
    }
    self.assertIsNone(get_current_span())

    mock_get_extra.return_value = {
        'type': 'google_cloud_spanner',
        'config': {'opentelemetry': {'enabled': True, 'mode': 'otlp-http'}}
    }
    span = get_current_span()
    self.assertIsNotNone(span)

  def testAddAttributeToCurrentSpan(self):
    """Tests adding attributes (serializable and non-serializable)."""
    # Primitive types
    add_attribute_to_current_span('test_key', 'test_val')
    add_attribute_to_current_span('test_int', 123)

    # Complex object (json serializable dict)
    add_attribute_to_current_span('test_dict', {'a': 1})

    # Non-serializable object (falls back to str(object))
    class CustomObj:
      """Custom dummy object for testing."""
      def __str__(self):
        return 'CustomObjStr'
    add_attribute_to_current_span('test_custom', CustomObj())

  def testAddEventToCurrentSpan(self):
    """Tests adding events (annotations) with attributes to current span."""
    add_event_to_current_span('TestEvent', {'key': 'val'})
    add_event_to_current_span('TestEventNoAttrs')

  def testStartSpanContextManager(self):
    """Tests start_span context manager executes block safely."""
    block_executed = False
    with start_span('TestSpan', {'attr': 'val'}) as _unused_span:
      block_executed = True

    self.assertTrue(block_executed)

  def testStartSpanContextManagerExceptionHandling(self):
    """Tests start_span context manager handles exceptions in block."""
    block_executed = False
    try:
      with start_span('FailingSpan') as _unused_span:
        raise ValueError('Test Exception')
    except ValueError:
      block_executed = True

    self.assertTrue(block_executed)

  def testStartSpanContextManagerFailureTolerance(self):
    """Tests start_span executes inner block even if tracer fails."""
    with mock.patch('opentelemetry.trace.get_tracer') as mock_get_tracer:
      mock_tracer = mock.MagicMock()
      mock_tracer.start_as_current_span.side_effect = RuntimeError(
          'Tracer failed'
      )
      mock_get_tracer.return_value = mock_tracer

      block_executed = False
      with start_span('FailingSpan') as span:
        block_executed = True
        self.assertIsNone(span)

      self.assertTrue(block_executed)

  @mock.patch('dftimewolf.config.Config.GetExtra')
  @mock.patch('opentelemetry.trace.get_tracer')
  def testStartSpanPropagatesExceptionsWhenEnabled(self, mock_get_tracer, mock_get_extra):
    """Tests start_span propagates exceptions when telemetry is enabled."""
    mock_get_extra.return_value = {
        'config': {'opentelemetry': {'enabled': True}}
    }
    mock_tracer = mock.MagicMock()
    mock_span = mock.MagicMock()
    mock_tracer.start_as_current_span.return_value.__enter__.return_value = mock_span
    mock_get_tracer.return_value = mock_tracer

    with self.assertRaises(ValueError):
      with start_span('TestSpan') as span:
        self.assertEqual(span, mock_span)
        raise ValueError('Test Exception')

  def testBaseModuleLogTelemetryWithAndWithoutTelemetry(self):
    """Tests BaseModule.LogTelemetry works when telemetry is or isn't set."""
    class DummyModule(module.BaseModule):
      """Dummy module implementation for testing."""
      def Process(self):
        pass
      def SetUp(self, *args, **kwargs):
        pass

    container_mgr = mock.MagicMock()
    cache_obj = mock.MagicMock()
    callback = mock.MagicMock()

    # Case 1: Telemetry component is None
    mod_no_telemetry = DummyModule(
        name='TestModuleNoTelemetry',
        container_manager_=container_mgr,
        cache_=cache_obj,
        telemetry_=cast(Any, None),
        publish_message_callback=callback,
    )
    # Logging telemetry shouldn't crash when telemetry component is None
    mod_no_telemetry.LogTelemetry({'key1': 'val1'})
    mod_no_telemetry.LogTelemetryEvent('Event1', {'attr1': 'val1'})

    # Case 2: Telemetry component is present
    mock_telemetry_obj = mock.MagicMock()
    mod_with_telemetry = DummyModule(
        name='TestModuleWithTelemetry',
        container_manager_=container_mgr,
        cache_=cache_obj,
        telemetry_=mock_telemetry_obj,
        publish_message_callback=callback,
    )
    mod_with_telemetry.LogTelemetry({'key2': 'val2'})
    mock_telemetry_obj.LogTelemetry.assert_called_once_with(
        'key2', 'val2', 'DummyModule'
    )
    mod_with_telemetry.LogTelemetryEvent('Event2', {'attr2': 'val2'})


class _Span(object):
  """A span stub, which records its attributes and events."""

  def __init__(self, recording=True):
    self.recording = recording
    self.set_attribute = test_lib.Recorder()
    self.add_event = test_lib.Recorder()

  def is_recording(self):  # pylint: disable=invalid-name
    """Stands in for Span.is_recording."""
    return self.recording

  def __enter__(self):
    return self

  def __exit__(self, *unused_args):
    return False


class _Trace(object):
  """A stub of the opentelemetry.trace module."""

  def __init__(self, current_span, new_span=None):
    self.current_span = current_span
    self.start_span = test_lib.Recorder(new_span)
    self.set_tracer_provider = test_lib.Recorder()

  def get_current_span(self):  # pylint: disable=invalid-name
    """Stands in for trace.get_current_span."""
    return self.current_span

  def get_tracer(self, unused_name):  # pylint: disable=invalid-name
    """Stands in for trace.get_tracer."""
    return types.SimpleNamespace(
        start_span=self.start_span,
        start_as_current_span=self.start_span)

  def set_span_in_context(self, span):  # pylint: disable=invalid-name
    """Stands in for trace.set_span_in_context."""
    return ('context', span)


class _TelemetryTestCase(unittest.TestCase):
  """Base class that controls the configuration of OpenTelemetry."""

  def setUp(self):
    super().setUp()
    self._Configure(enabled=True)
    test_lib.ReplaceAttribute(self, dftw_opentelemetry, 'ROOT_SPAN', None)

  def _Configure(self, **options):
    """Sets the OpenTelemetry options of the configuration."""
    test_lib.ReplaceAttribute(
        self, config.Config, '_extra_config',
        {'telemetry': {'config': {'opentelemetry': options}}})

  def _UseTrace(self, trace):
    """Replaces the trace module."""
    test_lib.ReplaceAttribute(self, dftw_opentelemetry, 'trace', trace)
    return trace


class OpenTelemetrySpanTest(_TelemetryTestCase):
  """Tests the span functions with a stub of the trace module."""

  def testInvalidConfiguration(self):
    """Tests that a broken configuration disables telemetry."""
    test_lib.ReplaceAttribute(
        self, config.Config, '_extra_config', {'telemetry': 'broken'})
    self.assertFalse(dftw_opentelemetry.is_enabled())

  def testDisabled(self):
    """Tests that nothing is done when disabled."""
    span = _Span()
    self._UseTrace(_Trace(span))
    self._Configure(enabled=False)

    self.assertIsNone(dftw_opentelemetry.get_context())
    dftw_opentelemetry.add_attribute_to_current_span('name', 'value')
    dftw_opentelemetry.add_event_to_current_span('event')
    with dftw_opentelemetry.start_span('name') as result:
      self.assertIsNone(result)

    self.assertEqual(span.set_attribute.calls, [])
    self.assertEqual(span.add_event.calls, [])

  def testCurrentSpan(self):
    """Tests that a recording span is used, with its context."""
    span = _Span()
    self._UseTrace(_Trace(span))

    self.assertIs(dftw_opentelemetry.get_current_span(), span)
    self.assertEqual(dftw_opentelemetry.get_context(), ('context', span))

  def testRootSpan(self):
    """Tests that one root span is created without a recording span."""
    root = _Span()
    trace = self._UseTrace(_Trace(_Span(recording=False), root))

    self.assertIs(dftw_opentelemetry.get_current_span(), root)
    self.assertIs(dftw_opentelemetry.get_current_span(), root)
    self.assertEqual(trace.start_span.calls, [(('dftimewolf',), {})])

  def testNotRecording(self):
    """Tests that a span that does not record gets nothing."""
    root = _Span(recording=False)
    self._UseTrace(_Trace(_Span(recording=False), root))

    self.assertIsNone(dftw_opentelemetry.get_context())
    dftw_opentelemetry.add_attribute_to_current_span('name', 'value')
    dftw_opentelemetry.add_event_to_current_span('event')

    self.assertEqual(root.set_attribute.calls, [])
    self.assertEqual(root.add_event.calls, [])

  def testAttributesAndEvents(self):
    """Tests how values are converted for attributes and events."""
    span = _Span()
    self._UseTrace(_Trace(span))
    circular: list = []
    unserializable = {1: circular}
    circular.append(unserializable)

    dftw_opentelemetry.add_attribute_to_current_span('text', 'value')
    dftw_opentelemetry.add_attribute_to_current_span('dict', {'a': 1})
    dftw_opentelemetry.add_attribute_to_current_span('circular', unserializable)
    dftw_opentelemetry.add_event_to_current_span('event', {'key': None})
    dftw_opentelemetry.add_event_to_current_span('empty')

    self.assertEqual(span.set_attribute.calls, [
        (('text', 'value'), {}),
        (('dict', '{"a": 1}'), {}),
        (('circular', str(unserializable)), {})])
    self.assertEqual(span.add_event.calls, [
        (('event',), {'attributes': {'key': 'null'}}),
        (('empty',), {'attributes': None})])

  def testStartSpanAttributes(self):
    """Tests that attributes are set on a new span."""
    span = _Span()
    self._UseTrace(_Trace(None, span))

    with dftw_opentelemetry.start_span('name', {'key': {'a': 1}}) as result:
      self.assertIs(result, span)

    self.assertEqual(span.set_attribute.calls, [(('key', '{"a": 1}'), {})])

  def testStartSpanFailure(self):
    """Tests that the block runs if the span cannot be created."""
    self._UseTrace(_Trace(None, RuntimeError('no tracer')))

    with self.assertLogs(dftw_opentelemetry.logger, level='WARNING') as logs:
      with dftw_opentelemetry.start_span('name') as result:
        self.assertIsNone(result)

    self.assertIn('could not be created: no tracer', logs.output[0])


class OpenTelemetrySetupTest(_TelemetryTestCase):
  """Tests SetupOpenTelemetry with stubs of the SDK modules."""

  _SDK = 'opentelemetry.sdk'
  _EXPORTER = 'opentelemetry.exporter.otlp.proto'

  def setUp(self):
    super().setUp()
    self._trace = self._UseTrace(_Trace(None))
    self._exporter = test_lib.Recorder('exporter')
    self._processor = test_lib.Recorder('processor')
    self._provider = types.SimpleNamespace(
        add_span_processor=test_lib.Recorder())
    self._UseModule(f'{self._SDK:s}.resources', Resource=types.SimpleNamespace(
        create=test_lib.Recorder('resource')))
    self._UseModule(
        f'{self._SDK:s}.trace',
        TracerProvider=test_lib.Recorder(self._provider))
    self._UseModule(
        f'{self._SDK:s}.trace.export', BatchSpanProcessor=self._processor)
    for protocol in ('grpc', 'http'):
      self._UseModule(
          f'{self._EXPORTER:s}.{protocol:s}',
          trace_exporter=types.SimpleNamespace(
              OTLPSpanExporter=self._exporter))
    self._environ: dict[str, str] = {}
    test_lib.ReplaceAttribute(
        self, dftw_opentelemetry, 'os',
        types.SimpleNamespace(environ=self._environ))

  def _UseModule(self, name, **attributes):
    """Replaces a module; without attributes the import fails."""
    if name in sys.modules:
      self.addCleanup(sys.modules.__setitem__, name, sys.modules[name])
    else:
      self.addCleanup(sys.modules.pop, name, None)
    module_stub = None
    if attributes:
      module_stub = types.ModuleType(name)
      module_stub.__dict__.update(attributes)
    sys.modules[name] = module_stub  # pyrefly: ignore[unsupported-operation]

  def _Setup(self, mode):
    """Runs SetupOpenTelemetry with a mode."""
    self._Configure(enabled=True, mode=mode)
    dftw_opentelemetry.SetupOpenTelemetry()

  def _AssertProviderSet(self):
    """Checks that the exporter is used by the new provider."""
    self.assertEqual(self._processor.calls, [(('exporter',), {})])
    self.assertEqual(
        self._provider.add_span_processor.calls, [(('processor',), {})])
    self.assertEqual(
        self._trace.set_tracer_provider.calls, [((self._provider,), {})])

  def testGrpc(self):
    """Tests the gRPC exporter with its default endpoint."""
    self._Setup('OTLP-GRPC')
    self.assertEqual(self._exporter.calls, [
        ((), {'endpoint': 'localhost:4317', 'insecure': True})])
    self._AssertProviderSet()

  def testGrpcEnvironment(self):
    """Tests the gRPC exporter settings of the environment."""
    self._environ.update({
        'DFTIMEWOLF_OTLP_GRPC_ENDPOINT': 'host:1',
        'DFTIMEWOLF_OTLP_INSECURE': 'False'})
    self._Setup('otlp-grpc')
    self.assertEqual(self._exporter.calls, [
        ((), {'endpoint': 'host:1', 'insecure': False})])

  def testGrpcInsecureCase(self):
    """Tests that the case of the insecure setting does not matter."""
    self._environ['DFTIMEWOLF_OTLP_INSECURE'] = 'TRUE'
    self._Setup('otlp-grpc')
    self.assertTrue(self._exporter.calls[0][1]['insecure'])

  def testHttp(self):
    """Tests the HTTP exporter."""
    self._environ['DFTIMEWOLF_OTLP_HTTP_ENDPOINT'] = 'http://host'
    self._Setup('otlp-http')
    self.assertEqual(
        self._exporter.calls, [((), {'endpoint': 'http://host'})])
    self._AssertProviderSet()

  def testMissingExporter(self):
    """Tests exporters that are not installed."""
    for mode, protocol, message in (
        ('otlp-grpc', 'grpc', 'gRPC OTLP exporter not installed'),
        ('otlp-http', 'http', 'HTTP OTLP exporter not installed')):
      self._UseModule(f'{self._EXPORTER:s}.{protocol:s}')
      with self.assertLogs(dftw_opentelemetry.logger, level='WARNING') as logs:
        self._Setup(mode)
      self.assertIn(message, logs.output[0])
    self.assertEqual(self._trace.set_tracer_provider.calls, [])

  def testMissingSDK(self):
    """Tests that a missing SDK is reported."""
    self._UseModule(f'{self._SDK:s}.resources')
    with self.assertLogs(dftw_opentelemetry.logger, level='WARNING') as logs:
      self._Setup('otlp-http')
    self.assertIn('SDK not installed', logs.output[0])
    self.assertEqual(self._exporter.calls, [])

  def testUnsupportedMode(self):
    """Tests that an unknown mode sets no provider."""
    with self.assertLogs(dftw_opentelemetry.logger, level='WARNING') as logs:
      self._Setup('other')
    self.assertIn('Unsupported DFTIMEWOLF_OTEL_MODE: other', logs.output[0])
    self.assertEqual(self._trace.set_tracer_provider.calls, [])

  def testUnreadableMode(self):
    """Tests that the default mode is used if the mode is not text."""
    self._Setup(5)
    self.assertEqual(
        self._exporter.calls,
        [((), {'endpoint': 'http://localhost:4318/v1/traces'})])


if __name__ == '__main__':
  unittest.main()
