# -*- coding: utf-8 -*-
"""Tests for the generated audit log protocol buffer module."""

import importlib
import os
import sys
import unittest
import warnings

import google

from tests.lib import test_lib

_MODULE_NAME = 'dftimewolf.lib.collectors.audit_log_pb2'
_PROTOBUF_PACKAGES = ('google.protobuf', 'google.api', 'google.rpc')
_ENVIRONMENT_VARIABLE = 'PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION'


def _IsProtobufModule(name: str) -> bool:
  """Returns True if the module depends on the protobuf implementation."""
  return name == _MODULE_NAME or name in _PROTOBUF_PACKAGES or (
      name.startswith(tuple(f'{package:s}.' for package in _PROTOBUF_PACKAGES)))


def _ImportWithPythonProtobuf(test_case: unittest.TestCase):
  """Imports the module with the pure Python protobuf implementation.

  The generated code of the module is too old for the C implementation. This
  loads a second copy of protobuf, and restores the first one after the test.

  Args:
    test_case: the test that needs the module.

  Returns:
    The imported module.
  """
  saved_modules = {
      name: value for name, value in sys.modules.items()
      if _IsProtobufModule(name)}
  saved_packages = {
      name: vars(google)[name] for name in ('protobuf', 'api', 'rpc')
      if name in vars(google)}
  saved_variable = os.environ.get(_ENVIRONMENT_VARIABLE)

  def _Restore():
    for name in list(sys.modules):
      if _IsProtobufModule(name):
        del sys.modules[name]
    sys.modules.update(saved_modules)
    for name in ('protobuf', 'api', 'rpc'):
      vars(google).pop(name, None)
    vars(google).update(saved_packages)
    if saved_variable is None:
      os.environ.pop(_ENVIRONMENT_VARIABLE, None)
    else:
      os.environ[_ENVIRONMENT_VARIABLE] = saved_variable

  test_case.addCleanup(_Restore)
  for name in saved_modules:
    del sys.modules[name]
  os.environ[_ENVIRONMENT_VARIABLE] = 'python'
  with warnings.catch_warnings():
    warnings.simplefilter('ignore')
    return importlib.import_module(_MODULE_NAME)


class AuditLogProtoTest(unittest.TestCase):
  """Tests the audit log messages."""

  def setUp(self):
    super().setUp()
    # The import also sets an attribute on the parent package.
    collectors = importlib.import_module('dftimewolf.lib.collectors')
    test_lib.ReplaceAttribute(self, collectors, 'audit_log_pb2', None)
    self._module = _ImportWithPythonProtobuf(self)

  def testParseAuditLog(self):
    """Tests parsing of every field, encoded by its field number."""
    # A google.protobuf.Struct with {"k": "v"}.
    struct = b'\x0a\x08\x0a\x01k\x12\x03\x1a\x01v'
    data = b''.join([
        b'\x12\x02\x08\x07',  # 2: status, with code 7
        b'\x1a\x03\x0a\x01e',  # 3: authentication_info
        b'\x22\x06\x0a\x01i\x12\x01u',  # 4: request_metadata
        b'\x3a\x01s',  # 7: service_name
        b'\x42\x01m',  # 8: method_name
        b'\x4a\x08\x0a\x01r\x12\x01p\x18\x01',  # 9: authorization_info
        b'\x5a\x01n',  # 11: resource_name
        b'\x60\x05',  # 12: num_response_items
        b'\x7a\x03\x0a\x01t',  # 15: service_data
        b'\x82\x01\x0a' + struct,  # 16: request
        b'\x8a\x01\x0a' + struct])  # 17: response

    audit_log = self._module.AuditLog.FromString(data)

    self.assertEqual(
        (audit_log.service_name, audit_log.method_name,
         audit_log.resource_name, audit_log.num_response_items),
        ('s', 'm', 'n', 5))
    self.assertEqual(audit_log.status.code, 7)
    self.assertEqual(audit_log.authentication_info.principal_email, 'e')
    self.assertEqual(
        (audit_log.request_metadata.caller_ip,
         audit_log.request_metadata.caller_supplied_user_agent), ('i', 'u'))
    self.assertEqual(
        [(item.resource, item.permission, item.granted)
         for item in audit_log.authorization_info], [('r', 'p', True)])
    self.assertEqual(audit_log.service_data.type_url, 't')
    self.assertEqual(dict(audit_log.request), {'k': 'v'})
    self.assertEqual(dict(audit_log.response), {'k': 'v'})


if __name__ == '__main__':
  unittest.main()
