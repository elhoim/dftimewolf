# -*- coding: utf-8 -*-
"""Tests for the script that generates the recipe documentation."""

import contextlib
import importlib.util
import io
import json
import os
import runpy
import sys
import unittest

import graphviz

from tests.lib import test_lib

_SCRIPT_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.realpath(__file__))),
    'docs', 'generate_recipe_doc.py')


def _LoadScript():
  """Loads the script, which is not part of a package."""
  spec = importlib.util.spec_from_file_location('recipe_doc', _SCRIPT_PATH)
  assert spec and spec.loader
  module = importlib.util.module_from_spec(spec)
  spec.loader.exec_module(module)
  return module


generate_recipe_doc = _LoadScript()


def _Recipe(name='recipe', preflights=None):
  """Returns a recipe."""
  recipe = {
      'name': name,
      'short_description': 'Short.',
      'description': 'Long.',
      'args': [['--option', 'Help', 'x']],
      'modules': [
          {'name': 'Collector', 'wants': []},
          {'name': 'Exporter', 'runtime_name': 'Export',
           'wants': ['Collector']}]}
  if preflights:
    recipe['preflights'] = preflights
  return recipe


def _Read(path):
  """Reads a text file."""
  with open(path, encoding='utf-8') as file_object:
    return file_object.read()


def _Write(path, content):
  """Writes a value to a JSON file."""
  with open(path, 'w', encoding='utf-8') as file_object:
    json.dump(content, file_object)


class GenerateRecipeDocTest(unittest.TestCase):
  """Tests the functions of the script."""

  def testLoadRecipesFromDirectory(self):
    """Tests that only recipes are loaded, also from subdirectories."""
    directory = test_lib.CreateTemporaryDirectory(self)
    os.mkdir(os.path.join(directory, 'sub'))
    _Write(os.path.join(directory, 'sub', 'a.json'), _Recipe())
    _Write(os.path.join(directory, 'config.json'), {'name': 'no modules'})
    _Write(os.path.join(directory, 'notes.txt'), _Recipe('text'))

    self.assertEqual(
        generate_recipe_doc.load_recipes_from_dir(directory), [_Recipe()])

  def testGenerateArgsDescription(self):
    """Tests the table of arguments."""
    self.assertEqual(
        generate_recipe_doc.generate_args_description(_Recipe()),
        'Parameter|Default value|Description\n'
        '---------|-------------|-----------\n'
        '`--option`|`\'x\'`|Help\n\n\n')

  def testGenerateGraph(self):
    """Tests the nodes and edges of the modules."""
    source = generate_recipe_doc.generate_graph(_Recipe()).source

    self.assertIn('subgraph cluster_modules', source)
    self.assertIn('Collector -> Export\n', source)
    self.assertNotIn('cluster_preflights', source)

  def testGenerateGraphWithPreflights(self):
    """Tests that the preflights lead to the modules."""
    preflights = [
        {'name': 'First', 'wants': []},
        {'name': 'Check', 'runtime_name': 'Second', 'wants': ['First']}]

    source = generate_recipe_doc.generate_graph(
        _Recipe(preflights=preflights)).source

    self.assertIn('subgraph cluster_preflights', source)
    self.assertIn('First -> Second\n', source)
    self.assertIn(
        'First -> Collector [lhead=cluster_modules ltail=cluster_preflights]',
        source)

  def testRecipeToDoc(self):
    """Tests that the document is appended and the graph is rendered."""
    directory = test_lib.CreateTemporaryDirectory(self)
    render = test_lib.Recorder()
    test_lib.ReplaceAttribute(self, graphviz.Digraph, 'render', render)

    generate_recipe_doc.recipe_to_doc(
        _Recipe('first'), directory, generate_images=False)
    self.assertEqual(render.calls, [])
    generate_recipe_doc.recipe_to_doc(_Recipe('second'), directory)

    document = _Read(os.path.join(directory, 'recipe-list.md'))
    self.assertLess(
        document.index('## `first`'), document.index('## `second`'))
    self.assertIn('Modules: `Collector`, `Export`\n', document)
    self.assertEqual(render.calls, [
        ((f'{directory:s}/_static/graphviz/second',), {'cleanup': True})])


class GenerateRecipeDocScriptTest(unittest.TestCase):
  """Tests running the script."""

  def _RunScript(self, recipe_directory, output_directory):
    """Runs the script and returns its output."""
    test_lib.ReplaceAttribute(
        self, sys, 'argv', ['script', recipe_directory, output_directory])
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
      runpy.run_path(_SCRIPT_PATH, run_name='__main__')
    return output.getvalue()

  def testMain(self):
    """Tests that recipes are documented in the order of their names."""
    recipes = test_lib.CreateTemporaryDirectory(self)
    output_directory = test_lib.CreateTemporaryDirectory(self)
    # Files of the top directory are listed before those of subdirectories.
    os.mkdir(os.path.join(recipes, 'sub'))
    _Write(os.path.join(recipes, 'first.json'), _Recipe('b'))
    _Write(os.path.join(recipes, 'sub', 'second.json'), _Recipe('a'))
    test_lib.ReplaceAttribute(
        self, graphviz.Digraph, 'render', test_lib.Recorder())

    output = self._RunScript(recipes, output_directory)

    self.assertIn('Generating docs for a\nGenerating docs for b\n', output)
    document = _Read(os.path.join(output_directory, 'recipe-list.md'))
    self.assertTrue(document.startswith(generate_recipe_doc.HEADER))
    self.assertLess(document.index('## `a`'), document.index('## `b`'))

  def testMainMissingDirectory(self):
    """Tests that a missing recipe directory exits with 1."""
    directory = test_lib.CreateTemporaryDirectory(self)

    with self.assertRaises(SystemExit) as context:
      self._RunScript(os.path.join(directory, 'missing'), directory)

    self.assertEqual(context.exception.code, 1)
    self.assertEqual(os.listdir(directory), [])


if __name__ == '__main__':
  unittest.main()
