#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Tests the GoogleCloudDiskExport."""

import os
import types
import unittest
from unittest import mock

from absl.testing import parameterized
from googleapiclient.errors import HttpError
import httplib2
from libcloudforensics import errors as lcf_errors
from libcloudforensics.providers.gcp.internal import project as gcp_project
from libcloudforensics.providers.gcp.internal import compute

from dftimewolf.lib import errors
from dftimewolf.lib.containers import containers
from dftimewolf.lib.exporters import gce_disk_export
from tests.lib import modules_test_base
from tests.lib import test_lib


FAKE_SOURCE_PROJECT = gcp_project.GoogleCloudProject(
    'fake-source-project', 'fake-zone')
FAKE_DISK = compute.GoogleComputeDisk(
    FAKE_SOURCE_PROJECT.project_id,
    'fake_zone',
    'fake-source-disk')
FAKE_IMAGE = compute.GoogleComputeImage(
    FAKE_SOURCE_PROJECT.project_id,
    'fake-zone',
    'fake-source-disk-image-df-export-temp')


# pylint: disable=line-too-long


class GoogleCloudDiskExportTest(modules_test_base.ModuleTestBase):
  """Tests for the Google Cloud disk exporter."""

  _module: gce_disk_export.GoogleCloudDiskExport  # pyrefly: ignore[bad-override-mutable-attribute]

  def setUp(self):
    self._InitModule(gce_disk_export.GoogleCloudDiskExport)
    super().setUp()

  @mock.patch('libcloudforensics.providers.gcp.internal.compute.GoogleComputeImage.Delete')
  @mock.patch('libcloudforensics.providers.gcp.internal.compute.GoogleComputeImage.ExportImage')
  @mock.patch('libcloudforensics.providers.gcp.internal.compute.GoogleCloudCompute.CreateImageFromDisk')
  @mock.patch('libcloudforensics.providers.gcp.internal.compute.GoogleCloudCompute.GetDisk')
  @mock.patch('libcloudforensics.providers.gcp.internal.project.GoogleCloudProject')
  def testProcessDiskParams(self,
                            mock_gcp_project,
                            mock_get_disk,
                            mock_create_image_from_disk,
                            mock_export_image,
                            mock_delete_image):
    """Tests the exporter's Process() function."""
    mock_export_image.return_value = 'gs://fake-bucket/image-df-export-temp.tar.gz'
    mock_gcp_project.return_value = FAKE_SOURCE_PROJECT
    FAKE_SOURCE_PROJECT.compute.GetDisk = mock_get_disk
    mock_get_disk.return_value = FAKE_DISK
    self._module.SetUp(source_project_name='fake-source-project',
                       gcs_output_location='gs://fake-bucket',
                       analysis_project_name='',
                       source_disk_names='fake-source-disk',
                       remote_instance_name='',
                       all_disks=False,
                       exported_image_name='image-df-export-temp',
                       image_format='qcow2',
                       cloudbuild_zone='zone1')
    FAKE_SOURCE_PROJECT.compute.CreateImageFromDisk = mock_create_image_from_disk
    mock_create_image_from_disk.return_value = FAKE_IMAGE
    FAKE_IMAGE.ExportImage = mock_export_image
    FAKE_IMAGE.Delete = mock_delete_image
    self._ProcessModule()
    mock_create_image_from_disk.assert_called_with(
        FAKE_DISK, name=mock.ANY)
    mock_export_image.assert_called_with(
        'gs://fake-bucket',
        output_name='image-df-export-temp',
        image_format='qcow2',
        zone='zone1')
    mock_delete_image.assert_called_once()
    output_url = os.path.join(
        'gs://fake-bucket', 'image-df-export-temp.tar.gz')
    urls = self._module.GetContainers(containers.GCSObject)
    self.assertLen(urls, 1)
    self.assertEqual(urls[0].path, output_url)
    self.assertIn('SOURCE_DISK', urls[0].metadata)
    self.assertIn('SOURCE_MACHINE', urls[0].metadata)
    self.assertEqual(urls[0].metadata['SOURCE_DISK'], 'fake-source-disk')
    self.assertEqual(urls[0].metadata['SOURCE_MACHINE'], 'UNKNOWN_MACHINE')

  @mock.patch('libcloudforensics.providers.gcp.internal.compute.GoogleComputeImage.Delete')
  @mock.patch('libcloudforensics.providers.gcp.internal.compute.GoogleComputeImage.ExportImage')
  @mock.patch('libcloudforensics.providers.gcp.internal.compute.GoogleCloudCompute.CreateImageFromDisk')
  @mock.patch('libcloudforensics.providers.gcp.internal.compute.GoogleCloudCompute.GetDisk')
  @mock.patch('libcloudforensics.providers.gcp.internal.project.GoogleCloudProject')
  def testProcessDiskFromState(self,
                               mock_gcp_project,
                               mock_get_disk,
                               mock_create_image_from_disk,
                               mock_export_image,
                               mock_delete_image):
    """Tests the exporter's Process() function."""
    mock_export_image.return_value = 'gs://fake-bucket/image-df-export-temp.tar.gz'
    mock_gcp_project.return_value = FAKE_SOURCE_PROJECT
    FAKE_SOURCE_PROJECT.compute.GetDisk = mock_get_disk
    mock_get_disk.return_value = FAKE_DISK
    self._module.SetUp(source_project_name='fake-source-project',
                       gcs_output_location='gs://fake-bucket',
                       analysis_project_name='',
                       source_disk_names='',
                       remote_instance_name='',
                       all_disks=False,
                       exported_image_name='image-df-export-temp',
                       image_format='qcow2',
                       cloudbuild_zone='zone1')

    container = containers.GCEDisk(name='fake-source-disk', project='fake-source-project')
    container.metadata['SOURCE_MACHINE'] = 'fake-source-machine'
    container.metadata['SOURCE_DISK'] = 'fake-source-disk'
    self._module.StoreContainer(container)

    FAKE_SOURCE_PROJECT.compute.CreateImageFromDisk = mock_create_image_from_disk
    mock_create_image_from_disk.return_value = FAKE_IMAGE
    FAKE_IMAGE.ExportImage = mock_export_image
    FAKE_IMAGE.Delete = mock_delete_image
    self._ProcessModule()
    mock_create_image_from_disk.assert_called_with(
        FAKE_DISK, name=mock.ANY)
    mock_export_image.assert_called_with(
        'gs://fake-bucket',
        output_name='image-df-export-temp',
        image_format='qcow2',
        zone='zone1')
    mock_delete_image.assert_called_once()
    output_url = os.path.join(
        'gs://fake-bucket', 'image-df-export-temp.tar.gz')
    urls = self._module.GetContainers(containers.GCSObject)
    self.assertLen(urls, 1)
    self.assertEqual(urls[0].path, output_url)
    self.assertIn('SOURCE_DISK', urls[0].metadata)
    self.assertIn('SOURCE_MACHINE', urls[0].metadata)
    self.assertEqual(urls[0].metadata['SOURCE_DISK'], 'fake-source-disk')
    self.assertEqual(urls[0].metadata['SOURCE_MACHINE'], 'fake-source-machine')

  def _SetUpResumeTest(self,
                       mock_get_disk: mock.MagicMock,
                       mock_create_image_from_disk: mock.MagicMock) -> None:
    """Sets up the module with the arguments of the resume tests."""
    self._module.SetUp(source_project_name='fake-source-project',
                       gcs_output_location='gs://fake-bucket',
                       analysis_project_name='',
                       source_disk_names='fake-source-disk',
                       remote_instance_name='',
                       all_disks=False,
                       exported_image_name='',
                       image_format='',
                       cloudbuild_zone='zone1')
    FAKE_SOURCE_PROJECT.compute.GetDisk = mock_get_disk
    FAKE_SOURCE_PROJECT.compute.CreateImageFromDisk = mock_create_image_from_disk

  @mock.patch('libcloudforensics.providers.gcp.internal.compute.GoogleComputeImage.Delete')
  @mock.patch('libcloudforensics.providers.gcp.internal.compute.GoogleComputeImage.ExportImage')
  @mock.patch('libcloudforensics.providers.gcp.internal.compute.GoogleCloudCompute.CreateImageFromDisk')
  @mock.patch('libcloudforensics.providers.gcp.internal.compute.GoogleCloudCompute.GetDisk')
  @mock.patch('libcloudforensics.providers.gcp.internal.project.GoogleCloudProject')
  def testResumeExportsAgainFromTheSameImage(self,
                                             mock_gcp_project,
                                             mock_get_disk,
                                             mock_create_image_from_disk,
                                             mock_export_image,
                                             mock_delete_image):
    """Tests a resumed run after a crash during the export.

    The resumed run uses the image name of the earlier run, so it finds the
    image of that run, and exports again from it.
    """
    mock_gcp_project.return_value = FAKE_SOURCE_PROJECT
    mock_get_disk.return_value = FAKE_DISK
    mock_create_image_from_disk.side_effect = [
        FAKE_IMAGE,
        lcf_errors.ResourceAlreadyExistsError('Image exists', __name__),
    ]
    mock_export_image.side_effect = [
        RuntimeError('Crash'), 'gs://fake-bucket/fake-image.tar.gz']
    self._KeepResumeKeys()
    self._SetUpResumeTest(mock_get_disk, mock_create_image_from_disk)
    with self.assertRaisesRegex(RuntimeError, 'Crash'):
      self._ProcessModule()

    self._ResumeModule()
    self._SetUpResumeTest(mock_get_disk, mock_create_image_from_disk)
    self._ProcessModule()

    first_call, second_call = mock_create_image_from_disk.call_args_list
    self.assertEqual(second_call, first_call)
    self.assertEqual(mock_export_image.call_count, 2)
    mock_delete_image.assert_called_once()
    urls = self._module.GetContainers(containers.GCSObject)
    self.assertEqual([u.path for u in urls],
                     ['gs://fake-bucket/fake-image.tar.gz'])

  @mock.patch('libcloudforensics.providers.gcp.internal.compute.GoogleComputeImage.Delete')
  @mock.patch('libcloudforensics.providers.gcp.internal.compute.GoogleComputeImage.ExportImage')
  @mock.patch('libcloudforensics.providers.gcp.internal.compute.GoogleCloudCompute.CreateImageFromDisk')
  @mock.patch('libcloudforensics.providers.gcp.internal.compute.GoogleCloudCompute.GetDisk')
  @mock.patch('libcloudforensics.providers.gcp.internal.project.GoogleCloudProject')
  def testResumeReusesTheExport(self,
                                mock_gcp_project,
                                mock_get_disk,
                                mock_create_image_from_disk,
                                mock_export_image,
                                mock_delete_image):
    """Tests a resumed run after a crash between the export and the delete.

    The resumed run reuses the export, and deletes the image. It ignores an
    image that is gone already.
    """
    mock_gcp_project.return_value = FAKE_SOURCE_PROJECT
    mock_get_disk.return_value = FAKE_DISK
    mock_create_image_from_disk.return_value = FAKE_IMAGE
    mock_export_image.return_value = 'gs://fake-bucket/fake-image.tar.gz'
    mock_delete_image.side_effect = [
        RuntimeError('Crash'),
        HttpError(httplib2.Response({'status': 404}), b'Not found'),
    ]
    self._KeepResumeKeys()
    self._SetUpResumeTest(mock_get_disk, mock_create_image_from_disk)
    with self.assertRaisesRegex(RuntimeError, 'Crash'):
      self._ProcessModule()

    self._ResumeModule()
    self._SetUpResumeTest(mock_get_disk, mock_create_image_from_disk)
    self._ProcessModule()

    mock_create_image_from_disk.assert_called_once()
    mock_export_image.assert_called_once()
    self.assertEqual(mock_delete_image.call_count, 2)
    urls = self._module.GetContainers(containers.GCSObject)
    self.assertEqual([u.path for u in urls],
                     ['gs://fake-bucket/fake-image.tar.gz'])


def _HttpError(status):
  """Returns an HTTP error with a status."""
  return HttpError(httplib2.Response({'status': status}), b'')


def _Disk(name, zone='zone', users=None):
  """Returns a disk stub."""
  return types.SimpleNamespace(
      name=name, zone=zone, GetValue=lambda unused_key: users)


class GoogleCloudDiskExportBaseErrorTest(modules_test_base.ModuleTestBase):
  """Tests the disk export base class and errors of the disk export."""

  _module: gce_disk_export.GoogleCloudDiskExport  # pyrefly: ignore[bad-override-mutable-attribute]

  # pylint: disable=protected-access

  def setUp(self):
    super().setUp()
    self._InitModule(gce_disk_export.GoogleCloudDiskExport)
    self._disk = _Disk('disk')
    self._instance = types.SimpleNamespace(
        GetBootDisk=lambda: self._disk,
        ListDisks=lambda: {'disk': self._disk},
        DetachDisk=test_lib.Recorder())
    self._compute = types.SimpleNamespace(
        GetDisk=test_lib.Recorder(self._disk),
        GetInstance=test_lib.Recorder(self._instance))
    # pyrefly: ignore[bad-assignment]
    self._module._source_project = types.SimpleNamespace(
        project_id='project', compute=self._compute)

  def testDiskNotFound(self):
    """Tests a disk name that does not exist."""
    self._compute.GetDisk = test_lib.Recorder(RuntimeError('no'))
    with self.assertRaisesRegex(
        errors.DFTimewolfError, 'Disk "disk" was not found in project project'):
      self._module._GetDisksFromNames(['disk'])

  def testInstanceNotFound(self):
    """Tests an instance that does not exist."""
    self._compute.GetInstance = test_lib.Recorder(RuntimeError('no instance'))
    with self.assertRaisesRegex(errors.DFTimewolfError, 'no instance'):
      self._module._GetDisksFromInstance('vm', False)

  def testInstanceDisks(self):
    """Tests the boot disk and all disks of an instance."""
    other = _Disk('other')
    self._instance.ListDisks = lambda: {'disk': self._disk, 'other': other}
    self.assertEqual(
        self._module._GetDisksFromInstance('vm', False), [self._disk])
    self.assertEqual(
        self._module._GetDisksFromInstance('vm', True), [self._disk, other])

  def testFindDisksWithoutSource(self):
    """Tests that an instance name or disks are required."""
    with self.assertRaisesRegex(
        errors.DFTimewolfError, 'instance name or disks'):
      self._module._FindDisksToCopy()

  def testFindDisksBothSources(self):
    """Tests that disk names are used before the instance name."""
    self._module._remote_instance_name = 'vm'
    self._module.source_disk_names = ['disk']

    self.assertEqual(self._module._FindDisksToCopy(), [self._disk])
    self.assertEqual(self._compute.GetInstance.calls, [])
    self.assertTrue(self.messages[0].is_error)

  def testFindDisksFromInstance(self):
    """Tests that the disks of an instance are found, or that none raise."""
    self._module._remote_instance_name = 'vm'
    self.assertEqual(self._module._FindDisksToCopy(), [self._disk])

    self._instance.ListDisks = lambda: {}
    self._module.all_disks = True
    with self.assertRaisesRegex(
        errors.DFTimewolfError, 'Could not find any disks'):
      self._module._FindDisksToCopy()

  @parameterized.named_parameters(
      ('forbidden', 403, '403 response'),
      ('not_found', 404, 'GCP resource not found'),
      ('other', 500, 'HttpError 500'))
  def testFindDisksHttpError(self, status, expected_message):
    """Tests HTTP errors while finding disks."""
    self._compute.GetDisk = test_lib.Recorder(_HttpError(status))
    self._module.source_disk_names = ['disk']
    with self.assertRaisesRegex(errors.DFTimewolfError, expected_message):
      self._module._FindDisksToCopy()

  def testDetachDisks(self):
    """Tests that only attached disks are detached."""
    attached = _Disk('attached', users=['projects/p/instances/vm'])

    # pyrefly: ignore[bad-argument-type]
    self._module._DetachDisks([_Disk('free'), attached])

    self.assertEqual(self._compute.GetInstance.calls, [(('vm',), {})])
    self.assertEqual(self._instance.DetachDisk.calls, [((attached,), {})])

  @parameterized.named_parameters(
      ('boot_disk', 400, 'TERMINATED state'),
      ('other', 500, 'HttpError 500'))
  def testDetachDisksError(self, status, expected_message):
    """Tests HTTP errors while detaching disks."""
    self._instance.DetachDisk = test_lib.Recorder(_HttpError(status))
    with self.assertRaisesRegex(errors.DFTimewolfError, expected_message):
      # pyrefly: ignore[bad-argument-type]
      self._module._DetachDisks([_Disk('disk', users=['vm'])])

  def testSetUpFromInstance(self):
    """Tests the containers for an instance, in the source project."""
    test_lib.ReplaceAttribute(
        self, gce_disk_export, 'gcp_project', types.SimpleNamespace(
            GoogleCloudProject=lambda name: types.SimpleNamespace(
                project_id=name, compute=self._compute)))

    self._module.SetUp(
        'project', 'gs://bucket', '', ' A ,b', 'vm', False, '', 'vmdk', '')

    disks = self._module.GetContainers(containers.GCEDisk)
    self.assertEqual([disk.name for disk in disks], ['disk', 'a', 'b'])
    self.assertEqual(disks[0].metadata['SOURCE_DISK'], 'disk')
    self.assertIs(
        self._module._analysis_project, self._module._source_project)
    self.assertEqual(self._module._cloudbuild_zone, 'us-central1-a')
    self.assertEqual(self._module.GetThreadPoolSize(), 5)

  def testSetUpAnalysisProject(self):
    """Tests a separate analysis project."""
    test_lib.ReplaceAttribute(
        self, gce_disk_export, 'gcp_project', types.SimpleNamespace(
            GoogleCloudProject=lambda name: types.SimpleNamespace(
                project_id=name)))

    self._module.SetUp(
        'project', 'gs://b', 'analysis', '', '', False, '', 'vmdk', 'zone')

    self.assertEqual(self._module._analysis_project.project_id, 'analysis')
    self.assertEqual(self._module.GetContainers(containers.GCEDisk), [])

  def testProcessOtherProject(self):
    """Tests that a disk of another project is skipped."""
    with self.assertLogs(self._module.logger, level='INFO') as logs:
      self._module.Process(containers.GCEDisk('disk', 'other'))
    self.assertIn('Source project mismatch', logs.output[0])
    self.assertEqual(self._DownstreamGetContainer(containers.GCSObject), [])

  def testDeleteImageError(self):
    """Tests that only a missing image is ignored."""
    image = types.SimpleNamespace(
        name='image', Delete=test_lib.Recorder(_HttpError(403)))
    with self.assertRaises(HttpError):
      self._module._DeleteImage(image)  # pyrefly: ignore[bad-argument-type]


if __name__ == '__main__':
  unittest.main()
