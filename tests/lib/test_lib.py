# -*- coding: utf-8 -*-
"""Shared functions and classes for testing."""

import shutil
import tempfile
from typing import Any
import unittest


class Recorder(object):
  """A callable stub that records its calls.

  Attributes:
    calls (list[tuple[tuple, dict]]): positional and keyword arguments of each
        call.
  """

  def __init__(self, *results: Any):
    """Initializes the recorder.

    Args:
      results: the values to return, one per call. The last one repeats. A value
          that is an exception is raised.
    """
    super().__init__()
    self._results = list(results) or [None]
    self.calls: list[tuple[tuple[Any, ...], dict[str, Any]]] = []

  def __call__(self, *args: Any, **kwargs: Any) -> Any:
    """Records the call and returns or raises the next result."""
    self.calls.append((args, kwargs))
    result = self._results[min(len(self.calls), len(self._results)) - 1]
    if isinstance(result, BaseException):
      raise result
    return result


def ReplaceAttribute(
    test_case: unittest.TestCase, target: Any, name: str, value: Any) -> Any:
  """Replaces an attribute for the duration of a test.

  Args:
    test_case: the test that needs the replacement.
    target: the object, class or module that has the attribute.
    name: name of the attribute.
    value: the replacement.

  Returns:
    The replacement.
  """
  if name in vars(target):
    test_case.addCleanup(setattr, target, name, vars(target)[name])
  else:
    test_case.addCleanup(delattr, target, name)
  setattr(target, name, value)
  return value


def CreateTemporaryDirectory(test_case: unittest.TestCase) -> str:
  """Creates a temporary directory that is removed after the test.

  Args:
    test_case: the test that needs the directory.

  Returns:
    The path of the directory.
  """
  path = tempfile.mkdtemp()
  test_case.addCleanup(shutil.rmtree, path, ignore_errors=True)
  return path


def UseTemporaryDirectory(test_case: unittest.TestCase) -> str:
  """Makes the tempfile module create its files in a new temporary directory.

  Args:
    test_case: the test that needs the directory.

  Returns:
    The path of the directory, which is removed after the test.
  """
  path = CreateTemporaryDirectory(test_case)
  ReplaceAttribute(test_case, tempfile, 'tempdir', path)
  return path
