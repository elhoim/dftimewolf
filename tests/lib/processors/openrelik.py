"""Tests for the OpenRelik processor."""

import types
import unittest
from unittest import mock

from absl.testing import parameterized
from openrelik_api_client import api_client, folders, workflows

from dftimewolf.lib.containers import containers
from dftimewolf.lib.processors import openrelik as openrelik_processor
from tests.lib import modules_test_base
from tests.lib import test_lib


class OpenRelikProcessorTest(modules_test_base.ModuleTestBase):
  """Tests for the OpenRelik processor."""

  _module: openrelik_processor.OpenRelikProcessor  # pyrefly: ignore[bad-override-mutable-attribute]

  def setUp(self):
    self._InitModule(openrelik_processor.OpenRelikProcessor)
    super().setUp()

  @mock.patch("openrelik_api_client.workflows.WorkflowsAPI.get_workflow")
  # pylint: disable=line-too-long
  @mock.patch(
    "dftimewolf.lib.processors.openrelik.OpenRelikProcessor.DownloadWorkflowOutput"
  )
  def testPollWorkflowStatus(self, mock_download_workflow, mock_get_workflow):
    """Tests that the workflow status is polled until completion."""

    # Create some fake data for a failed workflow
    fake_workflow = {
      "tasks": [
        {"status_short": "FAILURE"},
      ]
    }

    mock_get_workflow.return_value = fake_workflow
    mock_download_workflow.return_value = "fake_path"
    self._module.folder_id = 123
    self._module.openrelik_workflow_client = workflows.WorkflowsAPI(
      api_client.APIClient("fake_api", "fake_key")
    )
    status_generator = self._module.PollWorkflowStatus(456)
    self._AssertNoErrors()

    # Create some fake data for a successful workflow
    fake_workflow = {
      "tasks": [
        {"status_short": "SUCCESS"},
        {"output_files": [{"id": 1, "display_name": "fake_path"}]},
      ]
    }
    mock_get_workflow.return_value = fake_workflow
    status_generator = self._module.PollWorkflowStatus(456)
    self.assertEqual(next(status_generator), "fake_path")

  @mock.patch("openrelik_api_client.folders.FoldersAPI.update_folder")
  @mock.patch("openrelik_api_client.api_client.APIClient.download_file")
  @mock.patch("openrelik_api_client.workflows.WorkflowsAPI.create_workflow")
  @mock.patch("openrelik_api_client.api_client.APIClient.upload_file")
  @mock.patch("openrelik_api_client.folders.FoldersAPI.folder_exists")
  @mock.patch(
    "dftimewolf.lib.processors.openrelik.OpenRelikProcessor.PollWorkflowStatus"
  )
  @mock.patch("openrelik_api_client.workflows.WorkflowsAPI.run_workflow")
  def testProcess(
    self,
    mock_run_workflow,
    mock_poll,
    mock_folder_exists,
    mock_upload_file,
    mock_create_workflow,
    mock_download_file,
    mock_update_folder,
  ):
    """Tests the Process method."""
    # Set up the mocks
    mock_update_folder.return_value = None
    mock_upload_file.return_value = 1000
    mock_download_file.return_value = "fake_path"
    mock_folder_exists.return_value = True
    mock_create_workflow.return_value = 456
    mock_poll.return_value = "/local/path/test.plaso"
    mock_run_workflow.return_value = mock.Mock(status_code=200)
    self._module.openrelik_api = "http://fake_api:8710"
    self._module.openrelik_ui = "http://fake_api:8711"
    self._module.openrelik_api_key = "fake_key"
    self._module.folder_id = 123
    self._module.template_workflow_id = 1
    self._module.openrelik_workflow_client = workflows.WorkflowsAPI(
      api_client.APIClient(
        self._module.openrelik_api,
        self._module.openrelik_api_key,
      )
    )
    self._module.openrelik_folder_client = folders.FoldersAPI(
      api_client.APIClient(
        self._module.openrelik_api,
        self._module.openrelik_api_key,
      )
    )
    self._module.openrelik_api_client = api_client.APIClient(
      self._module.openrelik_api,
      self._module.openrelik_api_key,
    )
    test_path = "/test/path/*.plaso"

    self._module.StoreContainer(
      containers.File(name="fake_path", path=test_path)
    )
    self._ProcessModule()

    # (folder_id, [file_id], template_id)
    mock_create_workflow.assert_called_with(123, [1000], 1)

    mock_run_workflow.assert_called_once()

  @mock.patch("openrelik_api_client.api_client.APIClient.download_file")
  def testDownloadWorkflowOutput(self, _):
    """Tests the DownloadWorkflowOutput method."""
    # Set up mocks
    self._module.openrelik_api_client = mock.MagicMock()
    self._module.openrelik_api_client.base_url = "http://fake_api:8711"
    self._module.openrelik_api_client.download_file.return_value = (
      "fake_filepath"
    )

    with mock.patch.object(self._module.logger, 'info') as mock_log_info:
      # Call the method
      local_path = self._module.DownloadWorkflowOutput(123,
                                                       "test_filename.plaso")
    self._module.openrelik_api_client.download_file.assert_called_with(
      123, "test_filename.plaso"
    )
    mock_log_info.assert_called_with(
      "Saved output for file ID 123 to fake_filepath"
    )
    self.assertEqual(local_path, "fake_filepath")


class OpenRelikProcessorBranchTest(modules_test_base.ModuleTestBase):
  """Tests setup, polling and errors of the OpenRelik processor."""

  _module: openrelik_processor.OpenRelikProcessor  # pyrefly: ignore[bad-override-mutable-attribute]

  def setUp(self):
    super().setUp()
    self._InitModule(openrelik_processor.OpenRelikProcessor)
    self._folders = types.SimpleNamespace(
        folder_exists=test_lib.Recorder(False),
        create_root_folder=test_lib.Recorder(99),
        update_folder=test_lib.Recorder())
    self._api = types.SimpleNamespace(
        upload_file=test_lib.Recorder(None),
        download_file=test_lib.Recorder(None))
    self._sleep = test_lib.Recorder()
    test_lib.ReplaceAttribute(
        self, openrelik_processor, 'time',
        types.SimpleNamespace(sleep=self._sleep))

  def _SetUpModule(self, folder_id):
    """Sets up the module with client stubs."""
    test_lib.ReplaceAttribute(
        self, openrelik_processor, 'api_client',
        types.SimpleNamespace(APIClient=test_lib.Recorder(self._api)))
    test_lib.ReplaceAttribute(
        self, openrelik_processor, 'folders',
        types.SimpleNamespace(FoldersAPI=test_lib.Recorder(self._folders)))
    test_lib.ReplaceAttribute(
        self, openrelik_processor, 'workflows',
        types.SimpleNamespace(WorkflowsAPI=test_lib.Recorder('workflows')))
    self._module.SetUp('incident', folder_id, 1, 'api', 'ui', 'key')

  @parameterized.named_parameters(
      ('no_folder', 0, 0), ('missing_folder', 5, 1))
  def testSetUpCreatesFolder(self, folder_id, exists_calls):
    """Tests that a folder is created and named after the incident."""
    self._SetUpModule(folder_id)

    self.assertEqual(self._module.folder_id, 99)
    self.assertEqual(len(self._folders.folder_exists.calls), exists_calls)
    self.assertEqual(
        self._folders.create_root_folder.calls, [(('incident',), {})])
    self.assertEqual(self._folders.update_folder.calls, [
        ((99, {'display_name': 'incident'}), {})])

  def _UseWorkflow(self, *responses):
    """Sets the workflow client stub."""
    # pyrefly: ignore[bad-assignment]
    self._module.openrelik_workflow_client = types.SimpleNamespace(
        get_workflow=test_lib.Recorder(*responses),
        create_workflow=test_lib.Recorder(None))

  def testPollUntilFinished(self):
    """Tests polling, and outputs of all tasks."""
    self._UseWorkflow(
        {'tasks': []},
        {'tasks': []},
        {'tasks': [{'status_short': 'SUCCESS', 'output_files': [
            {'id': 1, 'display_name': 'a'}, {'id': 2}]}]})
    download = test_lib.Recorder('/a', '/b')
    test_lib.ReplaceAttribute(
        self, self._module, 'DownloadWorkflowOutput', download)

    result = list(self._module.PollWorkflowStatus(7))

    self.assertEqual(result, ['/a', '/b'])
    self.assertEqual(download.calls, [((1, 'a'), {}), ((2, 7), {})])
    self.assertEqual(self._sleep.calls, [((15,), {})] * 2)
    self.assertEqual(
        [item.message for item in self.messages],
        ['Error polling workflow status'])

  def testPollFailedWorkflow(self):
    """Tests that a failed workflow is reported."""
    self._UseWorkflow({'tasks': [{'status_short': 'FAILURE'}]})

    self.assertEqual(list(self._module.PollWorkflowStatus(7)), [])

    self.assertEqual(
        [(item.message, item.is_error) for item in self.messages],
        [('Workflow 7 failed', True)])

  def testDownloadFailure(self):
    """Tests that a failed download returns None."""
    self._module.openrelik_api_client = self._api  # pyrefly: ignore[bad-assignment]
    with self.assertLogs(self._module.logger, level='ERROR') as logs:
      self.assertIsNone(self._module.DownloadWorkflowOutput(3, 'name'))
    self.assertIn('Failed to download name, ID:3', logs.output[0])

  def testWorkflowCreationFailure(self):
    """Tests that a workflow that is not created raises."""
    self._module.openrelik_api_client = self._api  # pyrefly: ignore[bad-assignment]
    self._module.template_workflow_id = 1
    self._UseWorkflow({})

    with self.assertRaisesRegex(RuntimeError, 'Workflow creation failed'):
      self._module.Process(containers.File('name', '/path'))

    self.assertEqual(
        # pyrefly: ignore[missing-attribute]
        self._module.openrelik_workflow_client.create_workflow.calls,
        [((0, [], 1), {})])

  def testThreading(self):
    """Tests the threading settings."""
    self.assertEqual(self._module.GetThreadPoolSize(), 3)
    self.assertFalse(self._module.KeepThreadedContainersInState())
    self.assertIs(
        self._module.GetThreadOnContainerType(), containers.File)


if __name__ == "__main__":
  unittest.main()
