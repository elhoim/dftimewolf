#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Tests the GoogleCloudDiskExportStream."""

import types
import unittest
from unittest import mock

from libcloudforensics.providers.gcp.internal import project as gcp_project
from libcloudforensics.providers.gcp.internal import compute

from dftimewolf.lib import errors
from dftimewolf.lib.containers import containers
from dftimewolf.lib.exporters import gce_disk_export_dd
from tests.lib import modules_test_base
from tests.lib import test_lib


FAKE_SOURCE_PROJECT = gcp_project.GoogleCloudProject(
    'fake-source-project', 'fake-zone')
FAKE_DISK = compute.GoogleComputeDisk(
    FAKE_SOURCE_PROJECT.project_id,
    'fake_zone',
    'fake-source-disk')
FAKE_INSTANCE = compute.GoogleComputeInstance(
    FAKE_SOURCE_PROJECT.project_id,
    'fake_zone',
    'fake-instance')


class GoogleCloudDiskExportStreamTest(modules_test_base.ModuleTestBase):
  """Tests for the Google Cloud disk bit-stream export."""

  _module: gce_disk_export_dd.GoogleCloudDiskExportStream  # pyrefly: ignore[bad-override-mutable-attribute]

  def setUp(self):
    self._InitModule(gce_disk_export_dd.GoogleCloudDiskExportStream)
    super().setUp()

  # pylint: disable=line-too-long
  @mock.patch('libcloudforensics.providers.gcp.internal.compute.GoogleComputeDisk.GetOperation')
  @mock.patch('libcloudforensics.providers.gcp.internal.compute.GoogleCloudCompute.GetDisk')
  @mock.patch('libcloudforensics.providers.gcp.internal.project.GoogleCloudProject')
  def testSetUp(
      self,
      mock_gcp_project,
      mock_get_disk,
      mock_disk_get_operation):
    """Tests that the exporter can be initialized."""
    mock_gcp_project.return_value = FAKE_SOURCE_PROJECT
    FAKE_SOURCE_PROJECT.compute.GetDisk = mock_get_disk
    mock_get_disk.return_value = FAKE_DISK
    mock_disk_get_operation.return_value = {}
    self._module.SetUp(
        source_project_name='fake-source-project',
        gcs_output_location='gs://fake-bucket',
        source_disk_names='fake-source-disk',
        remote_instance_name='',
        all_disks=False,
        boot_image_project='',
        boot_image_family=''
    )
    self.assertEqual(self._module._source_project.project_id,  # pylint: disable=protected-access
                     'fake-source-project')
    self.assertEqual(self._module._source_disks[0].name,  # pylint: disable=protected-access
                     'fake-source-disk')
    self.assertEqual(self._module.gcs_output_location,
                     'gs://fake-bucket/')

  # pylint: disable=line-too-long
  @mock.patch('libcloudforensics.providers.gcp.internal.compute.GoogleComputeInstance.GetOperation')
  @mock.patch('libcloudforensics.providers.gcp.internal.compute.GoogleComputeDisk.GetLabels')
  @mock.patch('libcloudforensics.providers.gcp.internal.compute.GoogleComputeInstance.Delete')
  @mock.patch('libcloudforensics.providers.gcp.internal.compute.GoogleComputeDisk.GetOperation')
  @mock.patch('libcloudforensics.providers.gcp.internal.compute.GoogleCloudCompute.CreateInstanceFromArguments')
  @mock.patch('libcloudforensics.providers.gcp.internal.compute.GoogleCloudCompute.GetDisk')
  @mock.patch('libcloudforensics.providers.gcp.internal.project.GoogleCloudProject')
  def testProcess(self,
                  mock_gcp_project,
                  mock_get_disk,
                  mock_create_instance_from_arguments,
                  mock_disk_get_operation,
                  mock_delete_instance,
                  mock_get_disk_labels,
                  mock_instance_get_operation):
    """Tests the exporter's Process() function."""
    mock_gcp_project.return_value = FAKE_SOURCE_PROJECT
    FAKE_SOURCE_PROJECT.compute.GetDisk = mock_get_disk
    mock_get_disk.return_value = FAKE_DISK
    mock_disk_get_operation.return_value = {}
    self._module.SetUp(
        source_project_name='fake-source-project',
        gcs_output_location='gs://fake-bucket',
        source_disk_names='fake-source-disk',
        remote_instance_name='',
        all_disks=False,
        boot_image_project='',
        boot_image_family=''
    )
    FAKE_SOURCE_PROJECT.compute.CreateInstanceFromArgument = mock_create_instance_from_arguments  # pyrefly: ignore[missing-attribute]
    mock_create_instance_from_arguments.return_value = FAKE_INSTANCE
    mock_get_disk_labels.return_value = {'archive_hash_verified': 'true'}
    mock_instance_get_operation.return_value = {}
    self._ProcessModule()
    mock_delete_instance.assert_called_once()
    mock_create_instance_from_arguments.assert_called_once()


class GoogleCloudDiskExportStreamProcessTest(modules_test_base.ModuleTestBase):
  """Tests processing of the disk bit-stream export."""

  _module: gce_disk_export_dd.GoogleCloudDiskExportStream  # pyrefly: ignore[bad-override-mutable-attribute]

  # pylint: disable=protected-access

  def setUp(self):
    super().setUp()
    self._InitModule(gce_disk_export_dd.GoogleCloudDiskExportStream)

  def testDisksInDifferentZones(self):
    """Tests that disks in different zones raise, and are not detached."""
    disks = [
        types.SimpleNamespace(zone='a'), types.SimpleNamespace(zone='b')]
    test_lib.ReplaceAttribute(
        self, gce_disk_export_dd, 'gcp_project', types.SimpleNamespace(
            GoogleCloudProject=test_lib.Recorder('project')))
    test_lib.ReplaceAttribute(
        self, self._module, '_FindDisksToCopy', test_lib.Recorder(disks))
    detach = test_lib.Recorder()
    test_lib.ReplaceAttribute(self, self._module, '_DetachDisks', detach)

    with self.assertRaisesRegex(errors.DFTimewolfError, 'same Zone'):
      self._module.SetUp('project', 'gs://b', 'a,b', '', False, 'p', 'f')
    self.assertEqual(detach.calls, [])

  def testProcess(self):
    """Tests waiting for the export, and the output containers."""
    labels = [{}, {'archive_hash_verified': 'false'},
              {'archive_hash_verified': 'true'}]
    disk = types.SimpleNamespace(
        name='disk', zone='zone', GetLabels=test_lib.Recorder(*labels))
    instance = types.SimpleNamespace(
        name='export', Delete=test_lib.Recorder(),
        GetOperation=test_lib.Recorder({'metadata': {'items': [
            {'key': 'startup-script', 'value': 'script'},
            {'key': 'archive_path_other', 'value': r'x\ngs://b/other'},
            {'key': 'archive_path_disk', 'value': r'x\ngs://b/disk'}]}}))
    create = test_lib.Recorder(instance)
    sleep = test_lib.Recorder()
    test_lib.ReplaceAttribute(
        self, gce_disk_export_dd, 'time', types.SimpleNamespace(sleep=sleep))
    # pyrefly: ignore[bad-assignment]
    self._module._source_project = types.SimpleNamespace(
        project_id='project', compute=types.SimpleNamespace(
            CreateInstanceFromArguments=create))
    self._module._source_disks = [disk]  # pyrefly: ignore[bad-assignment]
    self._module.gcs_output_location = 'gs://b/'
    self._module.startup_script = '{project_id} {archive_bucket} {zone}'

    self._module.Process()

    self.assertEqual(sleep.calls, [((30,), {})] * 2)
    self.assertEqual(
        create.calls[0][1]['metadata'],
        {'startup-script': 'project gs://b/ zone'})
    self.assertEqual(create.calls[0][1]['data_disks'], [disk])
    self.assertEqual(
        # pyrefly: ignore[missing-attribute]
        [item.path for item in self._DownstreamGetContainer(containers.URL)],
        ['gs://b/disk'])
    self.assertEqual(len(instance.Delete.calls), 1)


if __name__ == '__main__':
  unittest.main()
