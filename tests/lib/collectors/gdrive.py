#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Tests the Google Drive collector."""

import os
import types
import unittest
from unittest import mock

from absl.testing import parameterized
from googleapiclient import errors as googleapi_errors

from dftimewolf.lib import errors
from dftimewolf.lib.collectors import gdrive
from dftimewolf.lib.containers import containers
from tests.lib import modules_test_base
from tests.lib import test_lib


class GoogleDriveCollectorTest(modules_test_base.ModuleTestBase):
  """Tests for the Google Drive collector."""

  _module: gdrive.GoogleDriveCollector  # pyrefly: ignore[bad-override-mutable-attribute]

  def setUp(self):
    # pylint: disable=protected-access
    self._InitModule(gdrive.GoogleDriveCollector)
    super(GoogleDriveCollectorTest, self).setUp()

    self.mock_get_credentials_patcher = mock.patch(
        "dftimewolf.lib.auth.GetGoogleOauth2Credential"
    )
    self.mock_get_credentials = self.mock_get_credentials_patcher.start()
    self.mock_get_credentials.return_value = mock.Mock()

    self.mock_build_patcher = mock.patch("googleapiclient.discovery.build")
    self.mock_build = self.mock_build_patcher.start()
    self.mock_drive_service = mock.Mock()
    self.mock_build.return_value = self.mock_drive_service

    self.mock_media_io_patcher = mock.patch(
        "dftimewolf.lib.collectors.gdrive.MediaIoBaseDownload"
    )
    self.mock_media_io = self.mock_media_io_patcher.start()
    self.mock_downloader = self.mock_media_io.return_value
    mock_status = mock.Mock()
    mock_status.progress.return_value = 1.0
    self.mock_downloader.next_chunk.return_value = (mock_status, True)

    self.mock_drive_service.files.return_value.get_media.return_value = (
        mock.Mock()
    )

    self.mock_mkdtemp_patcher = mock.patch("tempfile.mkdtemp")
    self.mock_mkdtemp = self.mock_mkdtemp_patcher.start()
    self.mock_mkdtemp.return_value = "/tmp/dftimewolf_gdrive_collect"

    self.mock_exists_patcher = mock.patch("os.path.exists")
    self.mock_exists = self.mock_exists_patcher.start()
    self.mock_exists.return_value = False

    self.mock_makedirs_patcher = mock.patch("os.makedirs")
    self.mock_makedirs = self.mock_makedirs_patcher.start()

    self.mock_open_patcher = mock.patch("builtins.open", mock.mock_open())
    self.mock_open = self.mock_open_patcher.start()

  def tearDown(self):
    self.mock_get_credentials_patcher.stop()
    self.mock_build_patcher.stop()
    self.mock_media_io_patcher.stop()
    self.mock_mkdtemp_patcher.stop()
    self.mock_exists_patcher.stop()
    self.mock_makedirs_patcher.stop()
    self.mock_open_patcher.stop()
    super(GoogleDriveCollectorTest, self).tearDown()

  @parameterized.named_parameters(
      ("FolderId", "folder_id", False, "", 5, None, "folder_id", False, [], 5),
      ("DriveIds", "", False, "id1,id2", 5, None, "", False, ["id1", "id2"], 5),
      (
          "OutputDirectory",
          "folder_id",
          False,
          "",
          5,
          "/tmp/output",
          "folder_id",
          False,
          [],
          5,
      ),
  )
  def testSetUp(
      self,
      folder_id,
      recursive,
      drive_ids,
      max_download_workers,
      output_directory,
      expected_folder_id,
      expected_recursive,
      expected_drive_ids,
      expected_max_download_workers,
  ):
    """Tests the SetUp method."""
    # pylint: disable=protected-access
    self._module.SetUp(
        folder_id=folder_id,
        recursive=recursive,
        drive_ids=drive_ids,
        max_download_workers=max_download_workers,
        output_directory=output_directory,
    )
    self.assertEqual(self._module._folder_id, expected_folder_id)
    self.assertEqual(self._module._recursive, expected_recursive)
    self.assertSameElements(self._module._drive_ids, expected_drive_ids)
    self.assertEqual(
        self._module._max_download_workers, expected_max_download_workers
    )
    if output_directory:
      self.assertEqual(self._module._output_directory, output_directory)

  def testProcessWithFolderId(self):
    """Tests the Process method with folder id."""
    # pylint: disable=protected-access
    self._module.SetUp(
        folder_id="folder_id",
        recursive=False,
        drive_ids="",
        max_download_workers=5,
        output_directory=None,
    )

    self.mock_drive_service.files.return_value.list.return_value.execute.return_value = {  # pylint: disable=line-too-long
        "files": [
            {"id": "id1", "name": "file1.txt", "mimeType": "text/plain"},
            {"id": "id2", "name": "file2.txt", "mimeType": "text/plain"},
        ],
        "nextPageToken": None,
    }

    self._module.Process()

    self.mock_drive_service.files.return_value.list.assert_called_with(
        q="'folder_id' in parents and trashed = false",
        spaces="drive",
        fields="nextPageToken, files",
        pageToken=None,
    )
    self.assertEqual(self.mock_media_io.call_count, 2)
    file_containers = self._container_manager.GetContainers(
        self._module.name, containers.File
    )
    self.assertLen(file_containers, 2)
    self.assertSameElements(
        [container.name for container in file_containers], ["id1", "id2"]
    )
    self.assertSameElements(
        [container.path for container in file_containers],
        [
            "/tmp/dftimewolf_gdrive_collect/id1_file1.txt",
            "/tmp/dftimewolf_gdrive_collect/id2_file2.txt",
        ],
    )

  def testProcessWithDriveIds(self):
    """Tests the Process method with drive ids."""
    # pylint: disable=protected-access
    self._module.SetUp(
        folder_id="",
        recursive=False,
        drive_ids="id3,id4",
        max_download_workers=5,
        output_directory=None,
    )

    # Mock drive_resource.files().get().execute() calls
    self.mock_drive_service.files.return_value.get.return_value.execute.side_effect = [  # pylint: disable=line-too-long
        {"id": "id3", "name": "file3.txt", "mimeType": "text/plain"},
        {"id": "id4", "name": "file4.txt", "mimeType": "text/plain"},
    ]

    self._module.Process()

    self.assertEqual(self.mock_media_io.call_count, 2)
    file_containers = self._container_manager.GetContainers(
        self._module.name, containers.File
    )
    self.assertSameElements(
        [container.name for container in file_containers], ["id3", "id4"]
    )
    self.assertSameElements(
        [container.path for container in file_containers],
        [
            "/tmp/dftimewolf_gdrive_collect/id3_file3.txt",
            "/tmp/dftimewolf_gdrive_collect/id4_file4.txt",
        ],
    )

  def testListDriveFolder(self):
    """Tests the ListDriveFolder function."""
    mock_drive_resource = mock.Mock()
    mock_list = mock_drive_resource.files.return_value.list.return_value

    mock_list.execute.side_effect = [
        {
            "files": [
                {
                    "id": "folder1",
                    "name": "folder1",
                    "mimeType": "application/vnd.google-apps.folder",
                },
                {"id": "file3", "name": "file3", "mimeType": "text/plain"},
            ]
        },
        {"files": [{"id": "file4", "name": "file4", "mimeType": "text/plain"}]},
    ]

    files = gdrive.ListDriveFolder(
        mock_drive_resource,
        folder_id="folder_id",
        fields="fields",
        recursive=True,
    )

    self.assertLen(files, 3)
    self.assertSameElements(
        [f["id"] for f in files], ["folder1", "file3", "file4"]
    )


class _DriveResource(object):
  """A Drive API resource stub."""

  def __init__(self, metadata=()):
    self._metadata = {item.get('id'): item for item in metadata}
    self.get_media = test_lib.Recorder('request')

  def files(self):  # pylint: disable=invalid-name
    """Stands in for Resource.files."""
    return self

  def get(self, fileId):  # pylint: disable=invalid-name
    """Stands in for files.get."""
    return types.SimpleNamespace(execute=lambda: self._metadata[fileId])


class GoogleDriveCollectorErrorTest(modules_test_base.ModuleTestBase):
  """Tests error handling of the Google Drive collector."""

  _module: gdrive.GoogleDriveCollector  # pyrefly: ignore[bad-override-mutable-attribute]

  def setUp(self):
    super().setUp()
    self._InitModule(gdrive.GoogleDriveCollector)
    self._directory = test_lib.CreateTemporaryDirectory(self)
    test_lib.ReplaceAttribute(
        self, gdrive, 'auth', types.SimpleNamespace(
            GetGoogleOauth2Credential=test_lib.Recorder('credentials')))

  def _UseResource(self, resource):
    """Makes the discovery library build the resource."""
    test_lib.ReplaceAttribute(
        self, gdrive, 'discovery',
        types.SimpleNamespace(build=test_lib.Recorder(resource)))

  def _UseDownloader(self, next_chunk):
    """Replaces the download class with one that calls next_chunk."""
    def _CreateDownloader(out_file, unused_request):
      return types.SimpleNamespace(
          next_chunk=lambda num_retries: next_chunk(out_file))
    test_lib.ReplaceAttribute(
        self, gdrive, 'MediaIoBaseDownload', _CreateDownloader)

  @parameterized.named_parameters(
      ('workers', 'folder', '', 0, 'must be at least 1'),
      ('no_source', '', '', 1, 'Specify either'),
      ('both_sources', 'folder', 'id', 1, 'mutually exclusive'))
  def testSetUpErrors(self, folder_id, drive_ids, workers, error):
    """Tests invalid arguments."""
    with self.assertRaisesRegex(errors.DFTimewolfError, error):
      self._module.SetUp(
          folder_id, False, drive_ids, workers, self._directory)

  def testSetUpOutputDirectoryErrors(self):
    """Tests output paths that cannot be used."""
    path = os.path.join(self._directory, 'file')
    with open(path, 'wb'):
      pass
    with self.assertRaisesRegex(errors.DFTimewolfError, 'not a directory'):
      self._module.SetUp('folder', False, '', 1, path)
    with self.assertRaisesRegex(errors.DFTimewolfError, 'is not empty'):
      self._module.SetUp('folder', False, '', 1, self._directory)

  def testProcessSkipsAndFailures(self):
    """Tests skipped files and a download that raises."""
    metadata = [
        {'id': 'folder', 'name': 'a',
         'mimeType': 'application/vnd.google-apps.folder'},
        {'id': 'doc', 'name': 'b',
         'mimeType': 'application/vnd.google-apps.document'},
        {'id': 'file', 'name': 'c'}]
    self._UseResource(_DriveResource(metadata))

    def _Fail(unused_file):
      raise ValueError('broken download')

    self._UseDownloader(_Fail)
    self._module.SetUp('', False, 'folder,doc,file', 1, self._directory)

    with self.assertLogs(self._module.logger, level='INFO') as logs:
      self._module.Process()

    output = '\n'.join(logs.output)
    self.assertIn('Skipping folder: a (folder)', output)
    self.assertIn('Skipping Google Workspace native file: b (doc)', output)
    self.assertIn(
        'Download for file generated an exception: broken download', output)
    self.assertEqual(self._DownstreamGetContainer(containers.File), [])

  def testFilterFileWithoutID(self):
    """Tests that a file without an ID is skipped."""
    with self.assertLogs(self._module.logger, level='INFO') as logs:
      # pylint: disable-next=protected-access
      result = self._module._FilterDriveFiles([{'name': 'a'}])
    self.assertEqual(result, [])
    self.assertIn('Skipping file with no ID', logs.output[0])

  def testExistingFile(self):
    """Tests that an existing file is not downloaded again."""
    path = os.path.join(self._directory, 'existing')
    with open(path, 'wb') as file_object:
      file_object.write(b'data')

    with self.assertLogs(self._module.logger, level='WARNING') as logs:
      # pylint: disable-next=protected-access
      self.assertTrue(self._module._DownloadFile('id', path))

    self.assertIn('already exists', logs.output[0])
    with open(path, 'rb') as file_object:
      self.assertEqual(file_object.read(), b'data')

  def testDownloadHttpError(self):
    """Tests that an HTTP error raises."""
    self._UseResource(_DriveResource())

    def _Fail(unused_file):
      raise googleapi_errors.HttpError(
          types.SimpleNamespace(status=404, reason='gone'), b'')

    self._UseDownloader(_Fail)
    # pyrefly: ignore[bad-assignment]
    self._module._credentials = 'credentials'  # pylint: disable=protected-access

    with self.assertRaisesRegex(
        errors.DFTimewolfError, 'Failed to download drive ID id'):
      self._module._DownloadFile(  # pylint: disable=protected-access
          'id', os.path.join(self._directory, 'output'))


if __name__ == "__main__":
  unittest.main()
