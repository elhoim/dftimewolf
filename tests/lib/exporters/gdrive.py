#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Tests the Google Drive exporter."""

import os
import types
import unittest
from unittest import mock

from absl.testing import parameterized
from googleapiclient import errors as googleapi_errors

from dftimewolf.lib import errors
from dftimewolf.lib.exporters import gdrive
from dftimewolf.lib.containers import containers
from tests.lib import modules_test_base
from tests.lib import test_lib


class GoogleDriveExporterTest(modules_test_base.ModuleTestBase):
  """Tests for the Google Drive exporter."""

  _module: gdrive.GoogleDriveExporter  # pyrefly: ignore[bad-override-mutable-attribute]

  def setUp(self):
    # pylint: disable=protected-access
    self._InitModule(gdrive.GoogleDriveExporter)
    super().setUp()

    self.mock_get_credentials_patcher = mock.patch(
        "dftimewolf.lib.auth.GetGoogleOauth2Credential"
    )
    self.mock_get_credentials = self.mock_get_credentials_patcher.start()
    self.mock_get_credentials.return_value = mock.Mock()

    self.mock_build_patcher = mock.patch("googleapiclient.discovery.build")
    self.mock_build = self.mock_build_patcher.start()
    self.mock_drive_service = mock.Mock()
    self.mock_build.return_value = self.mock_drive_service

    self.mock_file_io_patcher = mock.patch("io.FileIO")
    self.mock_file_io = self.mock_file_io_patcher.start()

  def tearDown(self):
    self.mock_get_credentials_patcher.stop()
    self.mock_build_patcher.stop()
    self.mock_file_io_patcher.stop()
    super().tearDown()

  def testSetUp(self):
    """Tests the SetUp method."""
    self._module.SetUp(
        parent_folder_id="parent_folder_id",
        new_folder_name="new_folder_name",
        max_upload_workers=5,
    )
    # pylint: disable=protected-access
    self.assertEqual(self._module.parent_folder_id, "parent_folder_id")
    self.assertEqual(self._module.new_folder_name, "new_folder_name")
    self.assertEqual(self._module._max_upload_workers, 5)

  def testProcess(self):
    """Tests the Process method."""
    # pylint: disable=protected-access
    self._module.SetUp(
        parent_folder_id="parent_folder_id",
        new_folder_name="new_folder_name",
        max_upload_workers=5,
    )

    self.mock_drive_service.files.return_value.create.return_value.execute.side_effect = [  # pylint: disable=line-too-long
        {"id": "new_folder_id", "name": "new_folder_name"},
        {"id": "file_id", "name": "test_file"},
    ]

    file_container = containers.File(
        name="test_file", path="/path/to/test_file"
    )
    self._module.StoreContainer(file_container)

    self._ProcessModule()

    self.mock_drive_service.files.return_value.create.assert_any_call(
        body={
            "name": "new_folder_name",
            "mimeType": "application/vnd.google-apps.folder",
            "parents": ["parent_folder_id"],
        },
        fields="id, name, mimeType, parents",
    )

    self.mock_drive_service.files.return_value.create.assert_any_call(
        body={
            "name": "test_file",
            "parents": ["new_folder_id"],
        },
        media_body=mock.ANY,
        fields="id, name, mimeType, parents",
    )


class GoogleDriveExporterErrorTest(modules_test_base.ModuleTestBase):
  """Tests error handling of the Google Drive exporter."""

  _module: gdrive.GoogleDriveExporter  # pyrefly: ignore[bad-override-mutable-attribute]

  def setUp(self):
    super().setUp()
    self._InitModule(gdrive.GoogleDriveExporter)
    test_lib.ReplaceAttribute(
        self, gdrive, 'auth', types.SimpleNamespace(
            GetGoogleOauth2Credential=test_lib.Recorder('credentials')))
    error = googleapi_errors.HttpError(
        types.SimpleNamespace(status=403, reason='denied'), b'')
    self._create = test_lib.Recorder(error)
    files = types.SimpleNamespace(create=self._create)
    test_lib.ReplaceAttribute(
        self, gdrive, 'discovery', types.SimpleNamespace(
            build=test_lib.Recorder(
                types.SimpleNamespace(files=lambda: files))))

  @parameterized.named_parameters(
      ('workers', 'parent', 0, 'valid max upload workers'),
      ('parent', '', 1, 'parent folder id'))
  def testSetUpErrors(self, parent_folder_id, workers, error):
    """Tests invalid arguments."""
    with self.assertRaisesRegex(errors.DFTimewolfError, error):
      self._module.SetUp(parent_folder_id, '', workers)

  def testWithoutNewFolder(self):
    """Tests that the parent folder is used without a new folder name."""
    self.assertEqual(self._module.GetThreadPoolSize(), 5)
    self._module.SetUp('parent', '', 2)

    self._module.PreProcess()
    self._module.PostProcess()

    self.assertEqual(self._module.folder_id, 'parent')
    self.assertEqual(self._module.GetThreadPoolSize(), 2)
    self.assertEqual(self._create.calls, [])

  def testUploadError(self):
    """Tests that a failed upload raises."""
    path = os.path.join(test_lib.CreateTemporaryDirectory(self), 'file')
    with open(path, 'wb'):
      pass
    streams = []

    def _Media(stream, **unused_kwargs):
      streams.append(stream)
      return 'media'

    test_lib.ReplaceAttribute(self, gdrive, 'MediaIoBaseUpload', _Media)
    self._module.SetUp('parent', '', 1)
    self.addCleanup(lambda: [stream.close() for stream in streams])

    with self.assertRaisesRegex(
        errors.DFTimewolfError, 'Error while uploading file'):
      self._module.Process(containers.File('file', path))

  def testCreateFolderError(self):
    """Tests that a failed folder creation is reported."""
    self._module.SetUp('parent', 'new', 1)

    result = self._module.CreateFolderInDrive('parent', 'new')

    self.assertIsNone(result)
    self.assertTrue(self.messages[0].is_error)
    self.assertIn('Could not create folder new', self.messages[0].message)


if __name__ == "__main__":
  unittest.main()
