"""Unit tests for the module runner class."""

# pylint: disable=line-too-long

import logging
import threading
import time
from unittest import mock

from absl.testing import absltest
from absl.testing import parameterized

from dftimewolf.lib import errors
from dftimewolf.lib import module as dftw_module
from dftimewolf.lib import spanner_telemetry
from dftimewolf.lib.modules import manager as modules_manager
from dftimewolf.lib.modules import module_runner
from tests.lib import test_lib
from tests.test_modules import modules
from tests.test_modules import test_recipe
from tests.test_modules import thread_aware_modules


TEST_MODULES = {
  'DummyModule1': 'tests.test_modules.modules',
  'DummyModule2': 'tests.test_modules.modules',
  'DummyPreflightModule': 'tests.test_modules.modules',
  'ContainerGeneratorModule': 'tests.test_modules.thread_aware_modules',
  'ThreadAwareConsumerModule': 'tests.test_modules.thread_aware_modules',
  'Issue503Module': 'tests.test_modules.thread_aware_modules'
}


class ModuleRunnerTest(parameterized.TestCase):
  """Unit tests for the module runner class."""

  def setUp(self):
    """Common test setup."""
    super().setUp()

    modules_manager.ModulesManager.RegisterModules([
        modules.DummyModule1,
        modules.DummyModule2,
        modules.DummyPreflightModule,
        thread_aware_modules.ContainerGeneratorModule,
        thread_aware_modules.ThreadAwareConsumerModule,
        thread_aware_modules.Issue503Module])

    self._mock_telemetry = mock.MagicMock()
    self._mock_publish_message_callback = mock.MagicMock()
    self._mock_logger = mock.MagicMock()
    self._mock_telemetry.uuid = 'mock_uuid'

    self._runner = module_runner.ModuleRunner(
        logger=self._mock_logger,
        telemetry_=self._mock_telemetry,
        publish_message_callback=self._mock_publish_message_callback)

    # Back up some method pointers we will mess with to generate errors
    self._orig_dummy1_process = modules.DummyModule1.Process
    self._orig_dummy2_process = modules.DummyModule2.Process
    self._orig_tacm_process = thread_aware_modules.ThreadAwareConsumerModule.Process

  def tearDown(self):
    """Deregister the modules used in tests."""
    modules_manager.ModulesManager.DeregisterModule(modules.DummyModule1)
    modules_manager.ModulesManager.DeregisterModule(modules.DummyModule2)
    modules_manager.ModulesManager.DeregisterModule(modules.DummyPreflightModule)
    modules_manager.ModulesManager.DeregisterModule(thread_aware_modules.ContainerGeneratorModule)
    modules_manager.ModulesManager.DeregisterModule(thread_aware_modules.ThreadAwareConsumerModule)
    modules_manager.ModulesManager.DeregisterModule(thread_aware_modules.Issue503Module)

    # Restore method pointers
    modules.DummyModule1.Process = self._orig_dummy1_process
    modules.DummyModule2.Process = self._orig_dummy2_process
    thread_aware_modules.ThreadAwareConsumerModule.Process = self._orig_tacm_process

  def test_BasicRecipe(self):
    """Tests method ordering with basic, single threaded modules."""
    with (mock.patch('tests.test_modules.modules.DummyPreflightModule.SetUp') as mock_dp_1_setup,
          mock.patch('tests.test_modules.modules.DummyPreflightModule.Process') as mock_dp_1_process,
          mock.patch('tests.test_modules.modules.DummyPreflightModule.CleanUp') as mock_dp_1_cleanup,
          mock.patch('tests.test_modules.modules.DummyModule1.SetUp') as mock_dm_1_setup,
          mock.patch('tests.test_modules.modules.DummyModule1.Process') as mock_dm_1_process,
          mock.patch('tests.test_modules.modules.DummyModule2.SetUp') as mock_dm_2_setup,
          mock.patch('tests.test_modules.modules.DummyModule2.Process') as mock_dm_2_process):
      mock_parent = mock.Mock()  # Used to determine call order is correct
      mock_parent.attach_mock(mock_dp_1_setup, 'mock_dp_1_setup')
      mock_parent.attach_mock(mock_dp_1_process, 'mock_dp_1_process')
      mock_parent.attach_mock(mock_dp_1_cleanup, 'mock_dp_1_cleanup')
      mock_parent.attach_mock(mock_dm_1_setup, 'mock_dm_1_setup')
      mock_parent.attach_mock(mock_dm_2_setup, 'mock_dm_2_setup')
      mock_parent.attach_mock(mock_dm_1_process, 'mock_dm_1_process')
      mock_parent.attach_mock(mock_dm_2_process, 'mock_dm_2_process')

      def mock_delay():  # pylint: disable=invalid-name
        # This is used to ensure that even if the first module takes time, the
        # second module waits for it to finish, when combined with checking the
        # call order later.
        time.sleep(1)
      mock_dm_1_process.side_effect = mock_delay

      running_args = test_recipe.basic_recipe
      running_args['preflights'][0]['args'] = {'args': 'none'}  # pyrefly: ignore=[bad-typed-dict-key]
      running_args['modules'][0]['args'] = {'runtime_value': 'value 1'}
      running_args['modules'][1]['args'] = {'runtime_value': 'value 2'}

      self._runner.Initialise(test_recipe.basic_recipe, TEST_MODULES)
      return_value = self._runner.Run(running_args=running_args)
      self.assertEqual(return_value, 0)

      self.assertEqual(mock_dp_1_setup.call_count, 1)
      self.assertEqual(mock_dp_1_process.call_count, 1)
      self.assertEqual(mock_dm_1_setup.call_count, 1)
      self.assertEqual(mock_dm_2_setup.call_count, 1)
      self.assertEqual(mock_dm_1_process.call_count, 1)
      self.assertEqual(mock_dm_2_process.call_count, 1)
      self.assertEqual(mock_dp_1_cleanup.call_count, 1)

      # Check call ordering - The SetUps may appear in any order
      self.assertEqual(mock_parent.mock_calls[0], mock.call.mock_dp_1_setup(args='none'))
      self.assertEqual(mock_parent.mock_calls[1], mock.call.mock_dp_1_process())
      mock_parent.assert_has_calls([mock.call.mock_dp_1_process(),
                                    mock.call.mock_dm_1_setup(runtime_value='value 1'),
                                    mock.call.mock_dm_2_setup(runtime_value='value 2'),
                                    mock.call.mock_dm_1_process()],
                                   any_order=True)
      self.assertEqual(mock_parent.mock_calls[-3], mock.call.mock_dm_1_process())
      self.assertEqual(mock_parent.mock_calls[-2], mock.call.mock_dm_2_process())
      self.assertEqual(mock_parent.mock_calls[-1], mock.call.mock_dp_1_cleanup())

  def test_BasicRecipeWithRuntimeNames(self):
    """Tests method ordering with basic modules, with runtime names."""
    with (mock.patch('tests.test_modules.modules.DummyPreflightModule.SetUp') as mock_dp_1_setup,
          mock.patch('tests.test_modules.modules.DummyPreflightModule.Process') as mock_dp_1_process,
          mock.patch('tests.test_modules.modules.DummyPreflightModule.CleanUp') as mock_dp_1_cleanup,
          mock.patch('tests.test_modules.modules.DummyModule1.SetUp') as mock_dm_1_setup,
          mock.patch('tests.test_modules.modules.DummyModule1.Process') as mock_dm_1_process,
          mock.patch('tests.test_modules.modules.DummyModule2.SetUp') as mock_dm_2_setup,
          mock.patch('tests.test_modules.modules.DummyModule2.Process') as mock_dm_2_process):
      mock_parent = mock.Mock()  # Used to determine call order is correct
      mock_parent.attach_mock(mock_dp_1_setup, 'mock_dp_1_setup')
      mock_parent.attach_mock(mock_dp_1_process, 'mock_dp_1_process')
      mock_parent.attach_mock(mock_dp_1_cleanup, 'mock_dp_1_cleanup')
      mock_parent.attach_mock(mock_dm_1_setup, 'mock_dm_1_setup')
      mock_parent.attach_mock(mock_dm_2_setup, 'mock_dm_2_setup')
      mock_parent.attach_mock(mock_dm_1_process, 'mock_dm_1_process')
      mock_parent.attach_mock(mock_dm_2_process, 'mock_dm_2_process')

      running_args = test_recipe.with_runtime_names
      running_args['preflights'][0]['args'] = {'args': 'none'}  # pyrefly: ignore=[bad-typed-dict-key]

      self._runner.Initialise(test_recipe.with_runtime_names, TEST_MODULES)
      return_value = self._runner.Run(running_args=running_args)
      self.assertEqual(return_value, 0)

      self.assertEqual(mock_dp_1_setup.call_count, 1)
      self.assertEqual(mock_dp_1_process.call_count, 1)
      self.assertEqual(mock_dm_1_setup.call_count, 2)
      self.assertEqual(mock_dm_2_setup.call_count, 2)
      self.assertEqual(mock_dm_1_process.call_count, 2)
      self.assertEqual(mock_dm_2_process.call_count, 2)
      self.assertEqual(mock_dp_1_cleanup.call_count, 1)

      # Check call ordering - The SetUps may appear in any order
      self.assertEqual(mock_parent.mock_calls[0], mock.call.mock_dp_1_setup(args='none'))
      self.assertEqual(mock_parent.mock_calls[1], mock.call.mock_dp_1_process())
      mock_parent.assert_has_calls([mock.call.mock_dp_1_process(),
                                    mock.call.mock_dm_1_setup(runtime_value='1-1'),
                                    mock.call.mock_dm_2_setup(runtime_value='2-1'),
                                    mock.call.mock_dm_1_setup(runtime_value='1-2'),
                                    mock.call.mock_dm_2_setup(runtime_value='2-2'),
                                    mock.call.mock_dm_1_process()],
                                   any_order=True)
      self.assertEqual(mock_parent.mock_calls[-5], mock.call.mock_dm_1_process())
      self.assertEqual(mock_parent.mock_calls[-4], mock.call.mock_dm_2_process())
      self.assertEqual(mock_parent.mock_calls[-3], mock.call.mock_dm_1_process())
      self.assertEqual(mock_parent.mock_calls[-2], mock.call.mock_dm_2_process())
      self.assertEqual(mock_parent.mock_calls[-1], mock.call.mock_dp_1_cleanup())

  def test_RecipeWithThreadedModules(self):
    """Tests method ordering with threaded modules."""
    with (mock.patch('tests.test_modules.thread_aware_modules.ThreadAwareConsumerModule.SetUp') as mock_tacm_setup,
          mock.patch('tests.test_modules.thread_aware_modules.ThreadAwareConsumerModule.PreProcess') as mock_tacm_preprocess,
          mock.patch('tests.test_modules.thread_aware_modules.ThreadAwareConsumerModule.Process') as mock_tacm_process,
          mock.patch('tests.test_modules.thread_aware_modules.ThreadAwareConsumerModule.PostProcess') as mock_tacm_postprocess):
      mock_parent = mock.Mock()  # Used to determine call order is correct
      mock_parent.attach_mock(mock_tacm_setup, 'mock_tacm_setup')
      mock_parent.attach_mock(mock_tacm_preprocess, 'mock_tacm_preprocess')
      mock_parent.attach_mock(mock_tacm_process, 'mock_tacm_process')
      mock_parent.attach_mock(mock_tacm_postprocess, 'mock_tacm_postprocess')

      # The generator module will create 3 containers with values 'one', 'two', 'three'
      running_args = test_recipe.threaded_no_preflights
      running_args['modules'][0]['args'] = {'runtime_value': 'one,two,three'}

      self._runner.Initialise(test_recipe.threaded_no_preflights, TEST_MODULES)
      return_value = self._runner.Run(running_args=running_args)
      self.assertEqual(return_value, 0)

      mock_parent.assert_has_calls([mock.call.mock_tacm_setup(),
                                    mock.call.mock_tacm_preprocess(),
                                    mock.call.mock_tacm_process(mock.ANY),
                                    mock.call.mock_tacm_process(mock.ANY),
                                    mock.call.mock_tacm_process(mock.ANY),
                                    mock.call.mock_tacm_postprocess()],
                                   any_order=False)

  def test_ContainerHandlingWithThreadedModules(self):
    """Tests container handling and delivery with threaded modules."""
    # The generator module will create 3 containers with values 'one', 'two', 'three'
    running_args = test_recipe.threaded_no_preflights
    running_args['modules'][0]['args'] = {'runtime_value': 'one,two,three'}

    self._runner.Initialise(test_recipe.threaded_no_preflights, TEST_MODULES)

    # Mock out the container cleanup for this test
    with mock.patch.object(self._runner._container_manager, 'CompleteModule'):  # pylint: disable=protected-access
      return_value = self._runner.Run(running_args=running_args)
      self.assertEqual(return_value, 0)

    output_containers = self._runner._container_manager.GetContainers(  # pylint: disable=protected-access
        'ThreadAwareConsumerModule', thread_aware_modules.TestContainerThree)
    self.assertListEqual(sorted([c.value for c in output_containers]),
                         sorted(['output one', 'output two', 'output three']))

    output_containers = self._runner._container_manager.GetContainers(  # pylint: disable=protected-access
        'ThreadAwareConsumerModule', thread_aware_modules.TestContainer)
    self.assertListEqual(sorted([c.value for c in output_containers]),
                         sorted(['one appended', 'two appended', 'three appended']))

  def test_ThreadAwareModuleContainerReuse(self):
    """Tests that containers are handled properly when they are configured to
    pop from the state by a ThreadAwareModule that uses the same container type
    for input and output.

    Ref: https://github.com/log2timeline/dftimewolf/issues/503
    """
    running_args = test_recipe.issue_503_recipe

    self._runner.Initialise(test_recipe.issue_503_recipe, TEST_MODULES)

    container_manager = self._runner._container_manager  # pylint: disable=protected-access

    container_manager.StoreContainer(container=thread_aware_modules.TestContainer('one'), source_module='Issue503Module')
    container_manager.StoreContainer(container=thread_aware_modules.TestContainer('two'), source_module='Issue503Module')
    container_manager.StoreContainer(container=thread_aware_modules.TestContainer('three'), source_module='Issue503Module')

    with mock.patch.object(container_manager, 'CompleteModule'):
      return_value = self._runner.Run(running_args=running_args)
      self.assertEqual(return_value, 0)

    values = [container.value for container in container_manager.GetContainers(
        container_class=thread_aware_modules.TestContainer,
        requesting_module='Issue503Module')]
    expected_values = ['one Processed',
                       'two Processed',
                       'three Processed']
    self.assertEqual(sorted(values), sorted(expected_values))

  def test_FinalReportBasicRecipe(self):
    """Tests the final report against a simple recipe."""
    running_args = test_recipe.basic_recipe
    running_args['preflights'][0]['args'] = {'args': 'none'}  # pyrefly: ignore=[bad-typed-dict-key]
    running_args['modules'][0]['args'] = {'runtime_value': 'value 1'}
    running_args['modules'][1]['args'] = {'runtime_value': 'value 2'}

    self._runner.Initialise(test_recipe.basic_recipe, TEST_MODULES)
    return_value = self._runner.Run(running_args=running_args)
    self.assertEqual(return_value, 0)

    self.assertEqual(self._runner.GenerateReport(),
                     'Recipe: dummy_recipe\n'
                     'Workflow ID: mock_uuid\n'
                     '----------\n'
                     'DummyPreflightModule:\n'
                     '  Message from DummyPreflightModule:SetUp\n'
                     '  Message from DummyPreflightModule:Process\n'
                     '  Message from DummyPreflightModule:CleanUp\n'
                     '----------\n'
                     'DummyModule1:\n'
                     '  Message from DummyModule1:SetUp\n'
                     '  Message from DummyModule1:Process\n'
                     '----------\n'
                     'DummyModule2:\n'
                     '  Message from DummyModule2:SetUp\n'
                     '  Message from DummyModule2:Process\n'
                     '----------')

  def test_FinalReportBasicRecipeErrors(self):
    """Tests the final report against a simple recipe."""
    def _new_dummy1_process(self):
      self.ModuleError('Non-critical error message', critical=False)
    def _new_dummy2_process(self):
      self.ModuleError('Critical error message', critical=True)

    modules.DummyModule1.Process = _new_dummy1_process
    modules.DummyModule2.Process = _new_dummy2_process

    running_args = test_recipe.basic_recipe
    running_args['preflights'][0]['args'] = {'args': 'none'}  # pyrefly: ignore=[bad-typed-dict-key]
    running_args['modules'][0]['args'] = {'runtime_value': 'value 1'}
    running_args['modules'][1]['args'] = {'runtime_value': 'value 2'}

    self._runner.Initialise(test_recipe.basic_recipe, TEST_MODULES)
    return_value = self._runner.Run(running_args=running_args)
    self.assertEqual(return_value, 1)

    self.assertEqual(self._runner.GenerateReport(),
                     'Recipe: dummy_recipe\n'
                     'Workflow ID: mock_uuid\n'
                     '----------\n'
                     'DummyPreflightModule:\n'
                     '  Message from DummyPreflightModule:SetUp\n'
                     '  Message from DummyPreflightModule:Process\n'
                     '  Message from DummyPreflightModule:CleanUp\n'
                     '----------\n'
                     'DummyModule1:\n'
                     '  Message from DummyModule1:SetUp\n'
                     '  Non-critical error message\n'
                     '----------\n'
                     'DummyModule2:\n'
                     '  Message from DummyModule2:SetUp\n'
                     '  Critical error message\n'
                     '  Error encountered: Critical error message\n'
                     '----------')

  def test_FinalReportThreadedRecipe(self):
    """Tests the final report against a simple recipe."""
    running_args = test_recipe.threaded_no_preflights
    running_args['modules'][0]['args'] = {'runtime_value': 'one,two,three'}

    self._runner.Initialise(test_recipe.threaded_no_preflights, TEST_MODULES)
    return_value = self._runner.Run(running_args=running_args)
    self.assertEqual(return_value, 0)

    self.assertEqual(self._runner.GenerateReport(),
                     'Recipe: dummy_threaded_recipe\n'
                     'Workflow ID: mock_uuid\n'
                     '----------\n'
                     'ContainerGeneratorModule:\n'
                     '  Message from ContainerGeneratorModule:SetUp\n'
                     '  Message from ContainerGeneratorModule:Process\n'
                     '----------\n'
                     'ThreadAwareConsumerModule:\n'
                     '  Message from ThreadAwareConsumerModule:SetUp\n'
                     '  Message from ThreadAwareConsumerModule:PreProcess\n'
                     '  Message from ThreadAwareConsumerModule:Process - one appended\n'
                     '  Message from ThreadAwareConsumerModule:Process - two appended\n'
                     '  Message from ThreadAwareConsumerModule:Process - three appended\n'
                     '  Message from ThreadAwareConsumerModule:PostProcess\n'
                     '----------')

  def test_FinalReportThreadedRecipeErrors(self):
    """Tests the final report against a simple recipe."""
    def _new_tacm_process(self: thread_aware_modules.ThreadAwareConsumerModule, container) -> None:  # pylint: disable=unused-argument
      self.ModuleError('Critical error message', critical=True)
    thread_aware_modules.ThreadAwareConsumerModule.Process = _new_tacm_process

    running_args = test_recipe.threaded_no_preflights
    running_args['modules'][0]['args'] = {'runtime_value': 'one,two,three'}

    self._runner.Initialise(test_recipe.threaded_no_preflights, TEST_MODULES)
    return_value = self._runner.Run(running_args=running_args)
    self.assertEqual(return_value, 1)

    self.assertEqual(self._runner.GenerateReport(),
                     'Recipe: dummy_threaded_recipe\n'
                     'Workflow ID: mock_uuid\n'
                     '----------\n'
                     'ContainerGeneratorModule:\n'
                     '  Message from ContainerGeneratorModule:SetUp\n'
                     '  Message from ContainerGeneratorModule:Process\n'
                     '----------\n'
                     'ThreadAwareConsumerModule:\n'
                     '  Message from ThreadAwareConsumerModule:SetUp\n'
                     '  Message from ThreadAwareConsumerModule:PreProcess\n'
                     '  Critical error message\n'
                     '  Critical error message\n'
                     '  Critical error message\n'
                     '  Message from ThreadAwareConsumerModule:PostProcess\n'
                     '  Error encountered: Critical error message\n'
                     '----------')

  @parameterized.named_parameters(
      ('handled', errors.DFTimewolfError(message='Critical error', name='name', critical=True), 'Error encountered: Critical error'),
      ('unhandled', RuntimeError('Test error'), 'Unhandled critical exception encountered: Test error')
  )
  def test_PreflightSetUpCriticalError(self, exception, expected_error_message):
    """Tests an error in Preflights SetUp cancels execution of later modules."""
    # If a preflight SetUp fails, then the Process for the same preflight should
    # not be attempted, and no modules SetUp or Process should be attempted.
    with (mock.patch('tests.test_modules.modules.DummyPreflightModule.SetUp') as mock_dp_1_setup,
          mock.patch('tests.test_modules.modules.DummyPreflightModule.Process') as mock_dp_1_process,
          mock.patch('tests.test_modules.modules.DummyPreflightModule.CleanUp') as mock_dp_1_cleanup,
          mock.patch('tests.test_modules.modules.DummyModule1.SetUp') as mock_dm_1_setup,
          mock.patch('tests.test_modules.modules.DummyModule1.Process') as mock_dm_1_process,
          mock.patch('tests.test_modules.modules.DummyModule2.SetUp') as mock_dm_2_setup,
          mock.patch('tests.test_modules.modules.DummyModule2.Process') as mock_dm_2_process):
      mock_dp_1_setup.side_effect = exception

      running_args = test_recipe.basic_recipe

      self._runner.Initialise(test_recipe.basic_recipe, TEST_MODULES)
      return_value = self._runner.Run(running_args=running_args)
      self.assertEqual(return_value, 1)

      mock_dp_1_setup.assert_called_once()
      mock_dp_1_process.assert_not_called()
      mock_dm_1_setup.assert_not_called()
      mock_dm_2_setup.assert_not_called()
      mock_dm_1_process.assert_not_called()
      mock_dm_2_process.assert_not_called()
      mock_dp_1_cleanup.assert_not_called()

      # Make sure a stacktrace makes it to the debug log
      self._mock_logger.assert_has_calls([mock.call.debug('', exc_info=True)])

      self.assertIn(expected_error_message, self._runner.GenerateReport())

  @parameterized.named_parameters(
      ('handled', errors.DFTimewolfError(message='Critical error', name='name', critical=True), 'Error encountered: Critical error'),
      ('unhandled', RuntimeError('Test error'), 'Unhandled critical exception encountered: Test error')
  )
  def test_PreflightProcessCriticalError(self, exception, expected_error_message):
    """Tests an error in Preflights Process cancels execution of later modules."""
    # If a preflight Process fails, then no module should have SetUp or Process
    # called.
    with (mock.patch('tests.test_modules.modules.DummyPreflightModule.SetUp') as mock_dp_1_setup,
          mock.patch('tests.test_modules.modules.DummyPreflightModule.Process') as mock_dp_1_process,
          mock.patch('tests.test_modules.modules.DummyPreflightModule.CleanUp') as mock_dp_1_cleanup,
          mock.patch('tests.test_modules.modules.DummyModule1.SetUp') as mock_dm_1_setup,
          mock.patch('tests.test_modules.modules.DummyModule1.Process') as mock_dm_1_process,
          mock.patch('tests.test_modules.modules.DummyModule2.SetUp') as mock_dm_2_setup,
          mock.patch('tests.test_modules.modules.DummyModule2.Process') as mock_dm_2_process):
      mock_dp_1_process.side_effect = exception

      running_args = test_recipe.basic_recipe

      self._runner.Initialise(test_recipe.basic_recipe, TEST_MODULES)
      return_value = self._runner.Run(running_args=running_args)
      self.assertEqual(return_value, 1)

      mock_dp_1_setup.assert_called_once()
      mock_dp_1_process.assert_called_once()
      mock_dm_1_setup.assert_not_called()
      mock_dm_2_setup.assert_not_called()
      mock_dm_1_process.assert_not_called()
      mock_dm_2_process.assert_not_called()
      mock_dp_1_cleanup.assert_not_called()

      # Make sure a stacktrace makes it to the debug log
      self._mock_logger.assert_has_calls([mock.call.debug('', exc_info=True)])

      self.assertIn(expected_error_message, self._runner.GenerateReport())

  @parameterized.named_parameters(
      ('handled', errors.DFTimewolfError(message='Critical error', name='name', critical=True), 'Error encountered: Critical error'),
      ('unhandled', RuntimeError('Test error'), 'Unhandled critical exception encountered: Test error')
  )
  def test_ModuleSetUpCriticalError(self, exception, expected_error_message):
    """Tests an error in a modules SetUp cancels execution of later modules."""
    # If a module fails in SetUp, then that module should not have Process called.
    with (mock.patch('tests.test_modules.modules.DummyPreflightModule.SetUp') as mock_dp_1_setup,
          mock.patch('tests.test_modules.modules.DummyPreflightModule.Process') as mock_dp_1_process,
          mock.patch('tests.test_modules.modules.DummyPreflightModule.CleanUp') as mock_dp_1_cleanup,
          mock.patch('tests.test_modules.modules.DummyModule1.SetUp') as mock_dm_1_setup,
          mock.patch('tests.test_modules.modules.DummyModule1.Process') as mock_dm_1_process,
          mock.patch('tests.test_modules.modules.DummyModule2.SetUp') as mock_dm_2_setup,
          mock.patch('tests.test_modules.modules.DummyModule2.Process') as mock_dm_2_process):
      mock_dm_1_setup.side_effect = exception

      running_args = test_recipe.basic_recipe

      self._runner.Initialise(test_recipe.basic_recipe, TEST_MODULES)
      return_value = self._runner.Run(running_args=running_args)
      self.assertEqual(return_value, 1)

      mock_dp_1_setup.assert_called_once()
      mock_dp_1_process.assert_called_once()
      mock_dm_1_setup.assert_called_once()
      mock_dm_2_setup.assert_called_once()
      mock_dm_1_process.assert_not_called()
      mock_dm_2_process.assert_called_once()
      mock_dp_1_cleanup.assert_called_once()

      # Make sure a stacktrace makes it to the debug log
      self._mock_logger.assert_has_calls([mock.call.debug('', exc_info=True)])

      self.assertIn(expected_error_message, self._runner.GenerateReport())

  @parameterized.named_parameters(
      ('handled', errors.DFTimewolfError(message='Critical error', name='name', critical=True), 'Error encountered: Critical error'),
      ('unhandled', RuntimeError('Test error'), 'Unhandled critical exception encountered: Test error')
  )
  def test_ModuleProcessCriticalError(self, exception, expected_error_message):
    """Tests an error in a modules Process doesn't cancel execution of later modules."""
    with (mock.patch('tests.test_modules.modules.DummyPreflightModule.SetUp') as mock_dp_1_setup,
          mock.patch('tests.test_modules.modules.DummyPreflightModule.Process') as mock_dp_1_process,
          mock.patch('tests.test_modules.modules.DummyPreflightModule.CleanUp') as mock_dp_1_cleanup,
          mock.patch('tests.test_modules.modules.DummyModule1.SetUp') as mock_dm_1_setup,
          mock.patch('tests.test_modules.modules.DummyModule1.Process') as mock_dm_1_process,
          mock.patch('tests.test_modules.modules.DummyModule2.SetUp') as mock_dm_2_setup,
          mock.patch('tests.test_modules.modules.DummyModule2.Process') as mock_dm_2_process):
      mock_dm_1_process.side_effect = exception

      running_args = test_recipe.basic_recipe

      self._runner.Initialise(test_recipe.basic_recipe, TEST_MODULES)
      return_value = self._runner.Run(running_args=running_args)
      self.assertEqual(return_value, 1)

      mock_dp_1_setup.assert_called_once()
      mock_dp_1_process.assert_called_once()
      mock_dm_1_setup.assert_called_once()
      mock_dm_2_setup.assert_called_once()
      mock_dm_1_process.assert_called_once()
      mock_dm_2_process.assert_called_once()
      mock_dp_1_cleanup.assert_called_once()

      # Make sure a stacktrace makes it to the debug log
      self._mock_logger.assert_has_calls([mock.call.debug('', exc_info=True)])

      self.assertIn(expected_error_message, self._runner.GenerateReport())

  @parameterized.named_parameters(
      ('handled', errors.DFTimewolfError(message='Critical error', name='name', critical=True), 'Error encountered: Critical error'),
      ('unhandled', RuntimeError('Test error'), 'Unhandled critical exception encountered: Test error')
  )
  def test_ThreadedModuleSetUpCriticalError(self, exception, expected_error_message):
    """Tests an error in SetUp of a threaded module."""
    # If a module fails in SetUp, process methods shouldn't be called.
    with (mock.patch('tests.test_modules.thread_aware_modules.ThreadAwareConsumerModule.SetUp') as mock_tacm_setup,
          mock.patch('tests.test_modules.thread_aware_modules.ThreadAwareConsumerModule.PreProcess') as mock_tacm_preprocess,
          mock.patch('tests.test_modules.thread_aware_modules.ThreadAwareConsumerModule.Process') as mock_tacm_process,
          mock.patch('tests.test_modules.thread_aware_modules.ThreadAwareConsumerModule.PostProcess') as mock_tacm_postprocess):
      mock_tacm_setup.side_effect = exception

      # The generator module will create 3 containers with values 'one', 'two', 'three'
      running_args = test_recipe.threaded_no_preflights
      running_args['modules'][0]['args'] = {'runtime_value': 'one,two,three'}

      self._runner.Initialise(test_recipe.threaded_no_preflights, TEST_MODULES)
      return_value = self._runner.Run(running_args=running_args)
      self.assertEqual(return_value, 1)

      mock_tacm_setup.assert_called_once()
      mock_tacm_preprocess.assert_not_called()
      mock_tacm_process.assert_not_called()
      mock_tacm_postprocess.assert_not_called()

      # Make sure a stacktrace makes it to the debug log
      self._mock_logger.assert_has_calls([mock.call.debug('', exc_info=True)])

      self.assertIn(expected_error_message, self._runner.GenerateReport())

  @parameterized.named_parameters(
      ('handled', errors.DFTimewolfError(message='Critical error', name='name', critical=True), 'Error encountered: Critical error'),
      ('unhandled', RuntimeError('Test error'), 'Unhandled critical exception encountered: Test error')
  )
  def test_ThreadedModulePreProcessCriticalError(self, exception, expected_error_message):
    """Tests an error in PreProcess of a threaded module."""
    # If a module fails in PreProcess, other process methods shouldn't be called.
    with (mock.patch('tests.test_modules.thread_aware_modules.ThreadAwareConsumerModule.SetUp') as mock_tacm_setup,
          mock.patch('tests.test_modules.thread_aware_modules.ThreadAwareConsumerModule.PreProcess') as mock_tacm_preprocess,
          mock.patch('tests.test_modules.thread_aware_modules.ThreadAwareConsumerModule.Process') as mock_tacm_process,
          mock.patch('tests.test_modules.thread_aware_modules.ThreadAwareConsumerModule.PostProcess') as mock_tacm_postprocess):
      mock_tacm_preprocess.side_effect = exception

      # The generator module will create 3 containers with values 'one', 'two', 'three'
      running_args = test_recipe.threaded_no_preflights
      running_args['modules'][0]['args'] = {'runtime_value': 'one,two,three'}

      self._runner.Initialise(test_recipe.threaded_no_preflights, TEST_MODULES)
      return_value = self._runner.Run(running_args=running_args)
      self.assertEqual(return_value, 1)

      mock_tacm_setup.assert_called_once()
      mock_tacm_preprocess.assert_called_once()
      mock_tacm_process.assert_not_called()
      mock_tacm_postprocess.assert_not_called()

      # Make sure a stacktrace makes it to the debug log
      self._mock_logger.assert_has_calls([mock.call.debug('', exc_info=True)])

      self.assertIn(expected_error_message, self._runner.GenerateReport())

  @parameterized.named_parameters(
      ('handled', errors.DFTimewolfError(message='Critical error', name='name', critical=True), 'Error encountered: Critical error'),
      ('unhandled', RuntimeError('Test error'), 'Unhandled critical exception encountered: Test error')
  )
  def test_ThreadedModuleProcessCriticalError(self, exception, expected_error_message):
    """Tests an error in Process of a threaded module."""
    # If a module fails in Process, PostProcess is still called.
    with (mock.patch('tests.test_modules.thread_aware_modules.ThreadAwareConsumerModule.SetUp') as mock_tacm_setup,
          mock.patch('tests.test_modules.thread_aware_modules.ThreadAwareConsumerModule.PreProcess') as mock_tacm_preprocess,
          mock.patch('tests.test_modules.thread_aware_modules.ThreadAwareConsumerModule.Process') as mock_tacm_process,
          mock.patch('tests.test_modules.thread_aware_modules.ThreadAwareConsumerModule.PostProcess') as mock_tacm_postprocess):
      mock_tacm_process.side_effect = [None, exception, None]

      # The generator module will create 3 containers with values 'one', 'two', 'three'
      running_args = test_recipe.threaded_no_preflights
      running_args['modules'][0]['args'] = {'runtime_value': 'one,two,three'}

      self._runner.Initialise(test_recipe.threaded_no_preflights, TEST_MODULES)
      return_value = self._runner.Run(running_args=running_args)
      self.assertEqual(return_value, 1)

      mock_tacm_setup.assert_called_once()
      mock_tacm_preprocess.assert_called_once()
      self.assertEqual(mock_tacm_process.call_count, 3)
      mock_tacm_postprocess.assert_called_once()

      # Make sure a stacktrace makes it to the debug log
      self._mock_logger.assert_has_calls([mock.call.debug('', exc_info=True)])

      self.assertIn(expected_error_message, self._runner.GenerateReport())


class _Module(dftw_module.BaseModule):
  """A module whose SetUp and Process raise what they are told to."""

  def __init__(self, *args, **kwargs):
    super().__init__(*args, **kwargs)
    self.process_error = None

  # pylint: disable-next=arguments-differ
  def SetUp(self, setup_error=None, process_error=None):
    self.process_error = process_error
    if setup_error:
      raise setup_error

  def Process(self):
    if self.process_error:
      raise self.process_error


class _Preflight(_Module, dftw_module.PreflightModule):
  """The preflight variant of _Module."""

  def CleanUp(self):
    self.PublishMessage('cleaned up')


class _Span(object):
  """A recording span stub."""

  def __init__(self):
    self.statuses = test_lib.Recorder()
    self.exceptions = test_lib.Recorder()

  def is_recording(self):  # pylint: disable=invalid-name
    """Stands in for Span.is_recording."""
    return True

  def set_status(self, code, message=None):  # pylint: disable=invalid-name
    """Stands in for Span.set_status."""
    self.statuses(code, message)

  def record_exception(self, error):  # pylint: disable=invalid-name
    """Stands in for Span.record_exception."""
    self.exceptions(error)


class ModuleRunnerErrorTest(absltest.TestCase):
  """Tests errors, spans and reports of the ModuleRunner."""

  # pylint: disable=protected-access

  _LOCATIONS = {'_Module': __name__, '_Preflight': __name__}

  def setUp(self):
    super().setUp()
    test_lib.ReplaceAttribute(
        self, modules_manager.ModulesManager, '_module_classes',
        {'_Module': _Module, '_Preflight': _Preflight})
    logger = logging.Logger('runner')
    logger.addHandler(logging.NullHandler())
    self._published = test_lib.Recorder()
    self._telemetry = spanner_telemetry.BaseTelemetry(uuid='uuid')
    self._runner = module_runner.ModuleRunner(
        logger, self._telemetry, self._published)
    self._span = _Span()
    test_lib.ReplaceAttribute(
        self, module_runner.opentelemetry, 'get_current_span',
        test_lib.Recorder(self._span))

  def _Run(self, module_args=None, preflight_args=None, runtime_name=None):
    """Runs a recipe with one module and, optionally, one preflight."""
    definition = {'name': '_Module', 'wants': [], 'args': module_args or {}}
    if runtime_name:
      definition['runtime_name'] = runtime_name
    recipe = {'name': 'recipe', 'modules': [definition], 'preflights': []}
    if preflight_args is not None:
      recipe['preflights'] = [
          {'name': '_Preflight', 'args': preflight_args}]
    self._runner.Initialise(recipe, self._LOCATIONS)
    return self._runner.Run(recipe)

  def _Statuses(self):
    """Returns the status codes that were set on the span."""
    return [call[0][0].name for call in self._span.statuses.calls]

  def testSuccess(self):
    """Tests the spans and report of a successful run."""
    self.assertEqual(self._Run(preflight_args={}), 0)

    self.assertEqual(self._Statuses(), ['OK', 'OK', 'OK'])
    self.assertEqual(self._runner.GetErrors(), {})
    self.assertEqual(self._runner.GenerateReport(), '\n'.join([
        'Recipe: recipe', 'Workflow ID: uuid', '----------', '_Preflight:',
        '  cleaned up', '----------']))

  def testUnexpectedSetUpError(self):
    """Tests that an unexpected error in SetUp stops the module."""
    error = ValueError('broken')
    self.assertEqual(self._Run({'setup_error': error}), 1)

    errors_of_module = self._runner.GetErrors()['_Module']
    self.assertEqual(len(errors_of_module), 1)
    self.assertTrue(errors_of_module[0].unexpected)
    self.assertTrue(errors_of_module[0].critical)
    self.assertEqual(self._span.exceptions.calls, [((error,), {})])
    self.assertEqual(self._Statuses(), ['ERROR'])

  def testHandledProcessError(self):
    """Tests an error of Process that the module raised."""
    error = errors.DFTimewolfError('failed', critical=False)
    self.assertEqual(self._Run({'process_error': error}), 1)

    self.assertEqual(self._runner.GetErrors()['_Module'], [error])
    self.assertEqual(self._span.exceptions.calls, [((error,), {})])
    self.assertEqual(self._published.calls[0][0], (
        '_Module', 'Error encountered: failed', True))

  def testCriticalErrorOfRun(self):
    """Tests that a CriticalError of the runner gives 1, and cleans up."""
    test_lib.ReplaceAttribute(
        self, self._runner, '_RunModules',
        test_lib.Recorder(errors.CriticalError('stop')))

    self.assertEqual(self._Run(preflight_args={}), 1)

    self.assertIn('cleaned up', self._runner.GenerateReport())

  def testUnknownModuleClass(self):
    """Tests a module that is in the mapping but not registered."""
    recipe = {'name': 'recipe', 'modules': [{'name': 'Unknown'}]}
    with self.assertRaisesRegex(
        RuntimeError, 'Could not instantiate module Unknown'):
      self._runner.Initialise(recipe, {'Unknown': __name__})

  def testImportErrors(self):
    """Tests a module without a mapping, and a missing Python module."""
    recipe = {'name': 'recipe', 'modules': [{'name': '_Module'}]}
    with self.assertRaisesRegex(
        errors.RecipeParseError, 'may not have been declared'):
      self._runner.Initialise(recipe, {})
    with self.assertRaisesRegex(
        errors.RecipeParseError, 'Cannot find Python module for _Module'):
      self._runner.Initialise(recipe, {'_Module': 'tests.does_not_exist'})

  def testMalformedRecipe(self):
    """Tests that Run needs preflights and modules."""
    recipe = {'name': 'recipe', 'modules': []}
    self._runner.Initialise(recipe, {})
    with self.assertRaisesRegex(RuntimeError, 'Recipe is malformed'):
      self._runner.Run(recipe)

  def testPreviousCriticalError(self):
    """Tests that a module with a critical error is not set up or run."""
    definition = {'name': '_Module', 'wants': [], 'args': {}}
    self._runner.Initialise(
        {'name': 'recipe', 'modules': [definition]}, self._LOCATIONS)
    self._runner._errors['_Module'].append(
        errors.DFTimewolfError('earlier', critical=True))
    module = self._runner._module_pool['_Module']
    setup = test_lib.Recorder()
    process = test_lib.Recorder()
    test_lib.ReplaceAttribute(self, module, 'SetUp', setup)
    test_lib.ReplaceAttribute(self, module, 'Process', process)

    # pyrefly: ignore[bad-argument-type]
    self._runner._SetupModuleThreadCallback(definition)
    self._runner._threading_event_per_module['_Module'] = threading.Event()
    # pyrefly: ignore[bad-argument-type]
    self._runner._RunModuleThreadCallback(definition)

    self.assertEqual((setup.calls, process.calls), ([], []))
    self.assertTrue(
        self._runner._threading_event_per_module['_Module'].is_set())

  def testExecutionPlan(self):
    """Tests the plan with runtime names and without parameters."""
    recipe = {'name': 'recipe', 'modules': [
        {'name': '_Module', 'runtime_name': 'first', 'args': {'a': 1}},
        {'name': '_Module', 'args': {}}]}
    self._runner.Initialise(recipe, self._LOCATIONS)

    self.assertEqual(self._runner._FormatExecutionPlan(), (
        'first (_Module):\n  a   1\n_Module:\n  *No params*\n'))


if __name__ == '__main__':
  absltest.main()
