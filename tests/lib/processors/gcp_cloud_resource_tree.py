#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Tests the GCP Cloud Tree module."""

import datetime
from datetime import timedelta
import json
import os
import types
import unittest
from unittest import mock

from dftimewolf.lib import errors
from dftimewolf.lib.containers import containers
from dftimewolf.lib.processors import gcp_cloud_resource_tree as gcp_crt
from dftimewolf.lib.processors import gcp_cloud_resource_tree_helper as gcp_crt_helper # pylint: disable=line-too-long
from tests.lib import modules_test_base
from tests.lib import test_lib


current_dir = os.path.dirname(os.path.realpath(__file__))


class GCPCloudResourceTreeModuleTest(unittest.TestCase):
  """Tests for the Module class of the GCPCloudResourceTree."""

  def setUp(self):
    super().setUp()

    self._processor = gcp_crt.GCPCloudResourceTree(
        name='',
        cache_=mock.MagicMock(),
        container_manager_=mock.MagicMock(),
        telemetry_=mock.MagicMock(),
        publish_message_callback=mock.MagicMock())

  def testInitialization(self) -> None:
    """Tests that the processor can be initialized."""
    self.assertIsNotNone(self._processor)

  def testSetup(self) -> None:
    """Tests that the processor is set up correctly."""
    self._processor.SetUp(project_id='test-project-hkhalifa',
                          location='us-central1-a',
                          resource_name='vm1',
                          resource_id='1809669853321684335',
                          resource_type='gcp_instance',
                          mode='offline')
    self.assertEqual(self._processor.project_id, 'test-project-hkhalifa')
    self.assertEqual(self._processor.resource_name, 'vm1')
    self.assertEqual(self._processor.resource_type, 'gcp_instance')
    self.assertEqual(self._processor.mode, gcp_crt_helper.OperatingMode.OFFLINE)

  @mock.patch('dftimewolf.lib.processors.gcp_cloud_resource_tree.GCPCloudResourceTree._GetLogMessages') # pylint: disable=line-too-long
  # pylint: disable=invalid-name
  def testGetResourcesMetaDataFromLogs(self, _mock_GetLogMessages) -> None:
    """Tests creation of time ranges for logs query."""
    r1 = gcp_crt_helper.Resource()
    r1.creation_timestamp = '2021-09-30T03:00:00.000+07:00'
    r2 = gcp_crt_helper.Resource()
    r2.creation_timestamp = '2021-09-15T01:00:00.000+07:00'
    r3 = gcp_crt_helper.Resource()
    r3.creation_timestamp = '2021-11-01T06:00:00.000+07:00'
    #r1 and r2 are within 30 days
    self._processor.resources_dict['1'] = r1
    self._processor.resources_dict['2'] = r2
    #r3 is not within 30 days or r1 or r2
    self._processor.resources_dict['3'] = r3

    # pylint: disable=protected-access
    self._processor._GetResourcesMetaDataFromLogs('test-project-hkhalifa')

    # Type appeasement
    self.assertIsNotNone(r1.creation_timestamp)
    self.assertIsNotNone(r2.creation_timestamp)
    self.assertIsNotNone(r3.creation_timestamp)

    _mock_GetLogMessages.assert_has_calls([
        mock.call('test-project-hkhalifa',
                  r2.creation_timestamp - timedelta(hours=1),
                  r1.creation_timestamp + timedelta(hours=1)),
        mock.call('test-project-hkhalifa',
                  r3.creation_timestamp - timedelta(hours=1),
                  r3.creation_timestamp + timedelta(hours=1))
    ],
                                          any_order=True)

  @mock.patch('dftimewolf.lib.processors.gcp_cloud_resource_tree.gcp_common.CreateService') # pylint: disable=line-too-long
  # pylint: disable=invalid-name
  def testRetrieveListOfSnapshots(self, _mock_CreateService) -> None:
    """Tests retrieval of project snapshots."""
    file_path = os.path.join(current_dir, 'test_data',
                             'compute_api_snapshots_response.jsonl')
    with open(file_path) as json_file:
      response = json.load(json_file)
    _mock_CreateService.snapshots().list_next.return_value = None
    _mock_CreateService.snapshots().list().execute.return_value = response

    # pylint: disable=protected-access
    result = self._processor._RetrieveListOfSnapshots(
        'test-project-hkhalifa', _mock_CreateService)

    _mock_CreateService.snapshots().list.assert_called_with(
        project='test-project-hkhalifa')
    self.assertEqual(len(result), 1)
    sample_snapshot = result.get('9044040911901176879')
    self.assertIsNotNone(sample_snapshot)
    if sample_snapshot:
      self.assertEqual(sample_snapshot.name, 'ds-1')
      self.assertEqual(sample_snapshot.type, 'gce_snapshot')
      self.assertEqual(sample_snapshot.resource_name,'https://www.googleapis.com/compute/beta/projects/test-project-hkhalifa/global/snapshots/ds-1') # pylint: disable=line-too-long
      self.assertIsNotNone(sample_snapshot.parent)
      if sample_snapshot.parent:
        self.assertEqual(sample_snapshot.parent.id, '220309178143008111')
        self.assertEqual(sample_snapshot.parent.name, 'vm1')
        self.assertEqual(sample_snapshot.parent.type, 'gce_disk')
        self.assertEqual(sample_snapshot.parent.resource_name, 'https://www.googleapis.com/compute/beta/projects/test-project-hkhalifa/zones/us-central1-a/disks/vm1') # pylint: disable=line-too-long

  @mock.patch('dftimewolf.lib.processors.gcp_cloud_resource_tree.gcp_common.CreateService') # pylint: disable=line-too-long
  # pylint: disable=invalid-name
  def testRetrieveListOfInstanceTemplates(self, _mock_CreateService) -> None:
    """Tests retrieval of project instance templates."""
    file_path = os.path.join(current_dir, 'test_data',
                             'compute_api_instance_templates_response.jsonl')
    with open(file_path) as json_file:
      response = json.load(json_file)
    _mock_CreateService.instanceTemplates().list_next.return_value = None
    _mock_CreateService.instanceTemplates().list(
    ).execute.return_value = response

    # pylint: disable=protected-access
    result = self._processor._RetrieveListOfInstanceTemplates(
        'test-project-hkhalifa', _mock_CreateService)

    _mock_CreateService.instanceTemplates().list.assert_called_with(
        project='test-project-hkhalifa')
    self.assertEqual(len(result), 1)
    sample_instance_template = result.get('8635144168302720856')
    self.assertIsNotNone(sample_instance_template)
    if sample_instance_template:
      self.assertEqual(sample_instance_template.name, 'vm4')
      self.assertEqual(sample_instance_template.type, 'gce_instance_template')
      self.assertEqual(sample_instance_template.resource_name, 'https://www.googleapis.com/compute/beta/projects/test-project-hkhalifa/global/instanceTemplates/vm4') # pylint: disable=line-too-long
      self.assertIsNotNone(sample_instance_template.parent)
      if sample_instance_template.parent:
        self.assertEqual(sample_instance_template.parent.name, 'vm4')
        self.assertEqual(sample_instance_template.parent.type, 'gce_disk')

  @mock.patch('dftimewolf.lib.processors.gcp_cloud_resource_tree.gcp_common.CreateService') # pylint: disable=line-too-long
  # pylint: disable=invalid-name
  def testRetrieveListOfMachineImages(self, _mock_CreateService) -> None:
    """Tests retrieval of project machine images."""
    file_path = os.path.join(current_dir, 'test_data',
                             'compute_api_machine_images_response.jsonl')
    with open(file_path) as json_file:
      response = json.load(json_file)
    # pylint: disable=line-too-long
    _mock_CreateService.machineImages().list_next.return_value = None
    _mock_CreateService.machineImages().list(
    ).execute.return_value = response

    # pylint: disable=protected-access
    result = self._processor._RetrieveListOfMachineImages(
        'test-project-hkhalifa', _mock_CreateService)

    _mock_CreateService.machineImages().list.assert_called_with(
        project='test-project-hkhalifa')
    self.assertEqual(len(result), 1)
    sample_machine_image = result.get('7230903477004199227')
    self.assertIsNotNone(sample_machine_image)
    if sample_machine_image:
      self.assertEqual(sample_machine_image.name, 'vm2')
      self.assertEqual(sample_machine_image.type, 'gce_machine_image')
      self.assertEqual(sample_machine_image.resource_name, 'https://www.googleapis.com/compute/beta/projects/test-project-hkhalifa/global/machineImages/vm2') # pylint: disable=line-too-long
      self.assertIsNotNone(sample_machine_image.parent)
      if sample_machine_image.parent:
        self.assertEqual(sample_machine_image.parent.name, 'vm1')
        self.assertEqual(sample_machine_image.parent.type, 'gce_instance')
        self.assertEqual(sample_machine_image.parent.resource_name, 'https://www.googleapis.com/compute/beta/projects/test-project-hkhalifa/zones/us-central1-a/instances/vm1') # pylint: disable=line-too-long

  @mock.patch('dftimewolf.lib.processors.gcp_cloud_resource_tree.gcp_common.CreateService') # pylint: disable=line-too-long
  # pylint: disable=invalid-name
  def testRetrieveListOfDisks(self, _mock_CreateService) -> None:
    """Tests retrieval of project disks."""
    file_path = os.path.join(current_dir, 'test_data',
                             'compute_api_disks_response.jsonl')
    with open(file_path) as json_file:
      response = json.load(json_file)
    # pylint: disable=line-too-long
    _mock_CreateService.disks().aggregatedList_next.return_value = None
    _mock_CreateService.disks().aggregatedList().execute.return_value = response

    # pylint: disable=protected-access
    result = self._processor._RetrieveListOfDisks(
        'test-project-hkhalifa', _mock_CreateService)

    _mock_CreateService.disks().aggregatedList.assert_called_with(
        project='test-project-hkhalifa')
    self.assertEqual(len(result), 7)
    sample_disk = result.get('3984203342790800799')
    self.assertIsNotNone(sample_disk)
    if sample_disk:
      self.assertEqual(sample_disk.name, 'dc-1')
      self.assertEqual(sample_disk.type, 'gce_disk')
      self.assertEqual(sample_disk.resource_name, 'https://www.googleapis.com/compute/beta/projects/test-project-hkhalifa/zones/us-central1-a/disks/dc-1') # pylint: disable=line-too-long
      self.assertIsNotNone(sample_disk.parent)
      if sample_disk.parent:
        self.assertEqual(sample_disk.parent.id, '220309178143008111')
        self.assertEqual(sample_disk.parent.name, 'vm1')
        self.assertEqual(sample_disk.parent.type, 'gce_disk')
        self.assertEqual(sample_disk.parent.resource_name, 'https://www.googleapis.com/compute/beta/projects/test-project-hkhalifa/zones/us-central1-a/disks/vm1') # pylint: disable=line-too-long

  @mock.patch('dftimewolf.lib.processors.gcp_cloud_resource_tree.gcp_common.CreateService') # pylint: disable=line-too-long
  # pylint: disable=invalid-name
  def testRetrieveListOfDiskImages(self, _mock_CreateService) -> None:
    """Tests retrieval of project disk images."""
    file_path = os.path.join(current_dir, 'test_data',
                             'compute_api_disk_images_response.jsonl')
    with open(file_path) as json_file:
      response = json.load(json_file)
    _mock_CreateService.images().list_next.return_value = None
    _mock_CreateService.images().list().execute.return_value = response

    # pylint: disable=protected-access
    result = self._processor._RetrieveListOfDiskImages(
        'test-project-hkhalifa', _mock_CreateService)

    _mock_CreateService.images().list.assert_called_with(
        project='test-project-hkhalifa')
    self.assertEqual(len(result), 1)
    sample_disk_image = result.get('3532694798424618000')
    self.assertIsNotNone(sample_disk_image)
    if sample_disk_image:
      self.assertEqual(sample_disk_image.name, 'dm-1')
      self.assertEqual(sample_disk_image.type, 'gce_image')
      self.assertEqual(sample_disk_image.resource_name, 'https://www.googleapis.com/compute/beta/projects/test-project-hkhalifa/global/images/dm-1') # pylint: disable=line-too-long
      self.assertIsNotNone(sample_disk_image.parent)
      if sample_disk_image.parent:
        self.assertEqual(sample_disk_image.parent.id, '8096052277174395644')
        self.assertEqual(sample_disk_image.parent.name, 'vm3')
        self.assertEqual(sample_disk_image.parent.type, 'gce_disk')
        self.assertEqual(sample_disk_image.parent.resource_name, 'https://www.googleapis.com/compute/beta/projects/test-project-hkhalifa/zones/us-central1-a/disks/vm3') # pylint: disable=line-too-long

  @mock.patch('dftimewolf.lib.processors.gcp_cloud_resource_tree.gcp_common.CreateService') # pylint: disable=line-too-long
  # pylint: disable=invalid-name
  def testRetrieveListOfInstances(self, _mock_CreateService) -> None:
    """Tests retrieval of project instances."""
    file_path = os.path.join(current_dir, 'test_data',
                             'compute_api_instances_response.jsonl')
    with open(file_path) as json_file:
      response = json.load(json_file)
    # pylint: disable=line-too-long
    _mock_CreateService.instances().aggregatedList_next.return_value = None
    _mock_CreateService.instances().aggregatedList().execute.return_value = response # pylint: disable=line-too-long

    # pylint: disable=protected-access
    result = self._processor._RetrieveListOfInstances(
        'test-project-hkhalifa', _mock_CreateService)

    _mock_CreateService.instances().aggregatedList.assert_called_with(
        project='test-project-hkhalifa')
    self.assertEqual(len(result), 7)
    sample_instance = result.get('1809669853321684335')
    self.assertIsNotNone(sample_instance)
    if sample_instance:
      self.assertEqual(sample_instance.name, 'vm1')
      self.assertEqual(sample_instance.type, 'gce_instance')
      self.assertEqual(sample_instance.resource_name, 'https://www.googleapis.com/compute/beta/projects/test-project-hkhalifa/zones/us-central1-a/instances/vm1') # pylint: disable=line-too-long
      self.assertIsNotNone(sample_instance.parent)
      if sample_instance.parent:
        self.assertEqual(sample_instance.parent.name, 'vm1')
        self.assertEqual(sample_instance.parent.type, 'gce_disk')
        self.assertEqual(sample_instance.parent.resource_name, 'https://www.googleapis.com/compute/beta/projects/test-project-hkhalifa/zones/us-central1-a/disks/vm1') # pylint: disable=line-too-long


  @mock.patch.object(gcp_crt.GCPCloudResourceTree, "_SearchForDeletedResource")
  # pylint: disable=invalid-name
  def testGetResourceParentTree(self, _mock_SearchForDeletedResource) -> None:
    """Tests retrieval of resource parent tree."""
    file_path = os.path.join(current_dir, 'test_data',
                             'gcp-project-logs.jsonl')
    _mock_SearchForDeletedResource.return_value = None
    log_messages = []
    with open(file_path) as log_file:
      for line in log_file:
        log_messages.append(json.loads(line))
    # pylint: disable=protected-access
    self._processor._ParseLogMessages(log_messages)

    # pylint: disable=line-too-long
    parent_resource_of_vm1 = self._processor._GetResourceParentTree(
        self._processor.resources_dict['1809669853321684335'])

    self.assertIsNotNone(parent_resource_of_vm1)
    if parent_resource_of_vm1:
      self.assertEqual(parent_resource_of_vm1.name, 'vm1')
      self.assertEqual(parent_resource_of_vm1.type, 'gce_disk')
      self.assertEqual(parent_resource_of_vm1.resource_name, 'projects/test-project-hkhalifa/zones/us-central1-a/disks/vm1')
      self.assertIsNotNone(parent_resource_of_vm1.parent)
      if parent_resource_of_vm1.parent:
        self.assertEqual(parent_resource_of_vm1.parent.name, 'debian-10-buster-v20210916')
        self.assertEqual(parent_resource_of_vm1.parent.type, 'gce_image')
        self.assertEqual(parent_resource_of_vm1.parent.resource_name, 'projects/debian-cloud/global/images/debian-10-buster-v20210916')
        self.assertIsNone(parent_resource_of_vm1.parent.parent)
      # check if resource is in children
      self.assertEqual(len(parent_resource_of_vm1.children), 1)
      self.assertIn(self._processor.resources_dict['1809669853321684335'], parent_resource_of_vm1.children) # pylint: disable=line-too-long

    # Test if deleted resource is detected while building parent tree
    parent_resource_of_vm10 = self._processor._GetResourceParentTree(self._processor.resources_dict['963895663494893499']) # pylint: disable=line-too-long
    self.assertIsNotNone(parent_resource_of_vm10)
    _mock_SearchForDeletedResource.assert_called()

  def testParseLogMessages(self) -> None:
    """Tests parse log messages."""
    file_path_resources_dict = os.path.join(current_dir, 'test_data',
                             'resources_dict_dump.jsonl')
    with open(file_path_resources_dict) as resources_dict_file:
      stored_resources_dict = json.loads(resources_dict_file.read())

    file_path_logs = os.path.join(current_dir, 'test_data',
                             'gcp-project-logs.jsonl')
    log_messages = []
    with open(file_path_logs) as log_file:
      for line in log_file:
        log_messages.append(json.loads(line))

    # pylint: disable=protected-access
    self._processor._ParseLogMessages(log_messages)

    current_resources_dict = json.dumps(self._processor.resources_dict, cls=gcp_crt_helper.ResourceEncoder) # pylint: disable=line-too-long
    current_resources_dict = json.loads(current_resources_dict)
    self.assertEqual(len(self._processor.resources_dict), 32)
    self.assertEqual(stored_resources_dict, current_resources_dict)


_ZONE = 'projects/project/zones/zone-a'
_DATE = '2024-01-02T03:04:05.000+00:00'
_UTC = datetime.timezone.utc


def _Resource(resource_name='', identifier='', created=_DATE, parent=None):
  """Returns a resource."""
  resource = gcp_crt_helper.Resource()
  resource.resource_name = resource_name
  resource.id = identifier
  if created:
    resource.creation_timestamp = created
  resource.parent = parent
  return resource


class _ComputeAPI(object):
  """A compute API stub, which returns one page for every collection."""

  def __init__(self, response):
    self._response = response

  def _Collection(self):
    """Returns a collection stub."""
    request = types.SimpleNamespace(execute=lambda: self._response)
    return types.SimpleNamespace(
        list=lambda project: request, aggregatedList=lambda project: request,
        list_next=lambda **unused: None,
        aggregatedList_next=lambda **unused: None)

  disks = _Collection
  images = _Collection
  snapshots = _Collection
  instances = _Collection
  instanceTemplates = _Collection
  machineImages = _Collection


class GCPCloudResourceTreeProcessTest(modules_test_base.ModuleTestBase):
  """Tests SetUp, Process, log queries and parent relationships."""

  # pyrefly: ignore[bad-override-mutable-attribute]
  _module: gcp_crt.GCPCloudResourceTree

  # pylint: disable=protected-access

  def setUp(self):
    super().setUp()
    self._InitModule(gcp_crt.GCPCloudResourceTree)
    self._directory = test_lib.UseTemporaryDirectory(self)

  def _SetUpModule(self, mode='online', **kwargs):
    """Sets up the module."""
    self._module.SetUp('project', 'zone-a', 'gce_disk', mode, **kwargs)

  def _UseLogs(self, *results):
    """Makes the log queries return the results."""
    query = test_lib.Recorder(*results)
    log = test_lib.Recorder(types.SimpleNamespace(ExecuteQuery=query))
    test_lib.ReplaceAttribute(
        self, gcp_crt, 'gcp_log', types.SimpleNamespace(GoogleCloudLog=log))
    return query

  def _WriteLog(self, name, content):
    """Stores a file container with the content."""
    path = os.path.join(self._directory, name)
    with open(path, 'w', encoding='utf-8') as file_object:
      file_object.write(content)
    self._UpstreamStoreContainer(containers.File(name, path))

  def testSetUpErrors(self):
    """Tests a missing resource and an unknown mode."""
    with self.assertRaisesRegex(
        errors.DFTimewolfError, 'resource_id or resource_name'):
      self._SetUpModule()
    with self.assertRaisesRegex(
        errors.DFTimewolfError, 'Operational mode not set'):
      self._SetUpModule(mode='other', resource_id='1')
    self._SetUpModule(resource_id='1')
    self.assertEqual(self._module.mode, gcp_crt_helper.OperatingMode.ONLINE)

  def testProcessWithoutSetUp(self):
    """Tests that Process needs a project, location and type."""
    self._module.Process()
    self.assertIn('are not set', self.messages[0].message)

  def testProcessOffline(self):
    """Tests building a tree from log files, by resource name."""
    message = {'protoPayload': {
        'resourceName': f'{_ZONE:s}/disks/child',
        'request': {'@type': 'type/compute.disks.insert',
                    'sourceSnapshot': 'projects/project/global/snapshots/s'},
        'response': {'@type': 'type/operation', 'targetId': '1',
                     'insertTime': _DATE, 'user': 'user'}}}
    self._WriteLog('empty', '')
    self._WriteLog('log', json.dumps(message) + '\n')
    self._UpstreamStoreContainer(containers.File('no path', ''))
    self._SetUpModule(mode='offline', resource_name='child')

    with self.assertLogs(self._module.logger, level='WARNING') as logs:
      self._module.Process()

    self.assertIn('is empty', logs.output[0])
    self.assertIn('path is null or empty', logs.output[1])
    frames = self._DownstreamGetContainer(containers.DataFrame)
    self.assertEqual(len(frames), 1)
    self.assertEqual(
        # pyrefly: ignore[missing-attribute]
        frames[0].name, 'projects/project/global/snapshots/s resource tree')
    self.assertEqual(
        # pyrefly: ignore[missing-attribute]
        frames[0].data_frame['tree'].tolist(), ['s', '|----child'])
    # pyrefly: ignore[missing-attribute]
    self.assertEqual(frames[0].data_frame['id'].tolist(), ['', '1'])
    trees = [name for name in os.listdir(self._directory)
             if name.endswith('.txt')]
    self.assertEqual(len(trees), 1)
    with open(os.path.join(self._directory, trees[0]),
              encoding='utf-8') as file_object:
      self.assertIn('|----child', file_object.read())

  def testProcessOnlineNotFound(self):
    """Tests the online mode for an unknown resource."""
    resources_list = test_lib.Recorder()
    metadata = test_lib.Recorder()
    test_lib.ReplaceAttribute(
        self, self._module, '_GetListOfResources', resources_list)
    test_lib.ReplaceAttribute(
        self, self._module, '_GetResourcesMetaDataFromLogs', metadata)
    self._SetUpModule(resource_id='unknown')

    with self.assertLogs(self._module.logger, level='ERROR') as logs:
      self._module.Process()

    self.assertIn('Resource not found', logs.output[0])
    self.assertEqual(resources_list.calls, [(('project',), {})])
    self.assertEqual(metadata.calls, [(('project',), {})])
    self.assertEqual(self._DownstreamGetContainer(containers.DataFrame), [])

  def testParseNoFileContainer(self):
    """Tests that a missing container is an error."""
    # pyrefly: ignore[bad-argument-type]
    self._module._ParseLogMessagesFromFileContainer(None)
    self.assertIn('File container is null', self.messages[0].message)

  def testGetListOfResources(self):
    """Tests that the resources of all types are collected."""
    test_lib.ReplaceAttribute(
        self, gcp_crt, 'gcp_common',
        types.SimpleNamespace(CreateService=test_lib.Recorder('api')))
    names = ('Disks', 'DiskImages', 'Snapshots', 'Instances',
             'InstanceTemplates', 'MachineImages')
    for name in names:
      test_lib.ReplaceAttribute(
          self, self._module, f'_RetrieveListOf{name:s}',
          test_lib.Recorder({name: name}))

    self._module._GetListOfResources('project')

    self.assertEqual(sorted(self._module.resources_dict), sorted(names))

  def testGetLogMessagesOnlyNewPeriods(self):
    """Tests that a period is not queried twice."""
    query = self._UseLogs([])
    times = [datetime.datetime(2024, 1, day, tzinfo=_UTC)
             for day in range(1, 11)]

    self._module._GetLogMessages('project', times[3], times[5])
    self.assertEqual(
        self._module._GetLogMessages('project', times[3], times[4]), [])
    self._module._GetLogMessages('project', times[1], times[4])
    self._module._GetLogMessages('project', times[4], times[7], resource_id='9')

    filters = [call[1]['qfilter'][0] for call in query.calls]
    expected_periods = [(4, 6), (2, 4), (6, 8)]
    self.assertEqual(len(filters), len(expected_periods))
    for query_filter, (start, end) in zip(filters, expected_periods):
      self.assertIn(f'timestamp >= "2024-01-0{start:d}T00:00:00Z"', query_filter)
      self.assertIn(f'timestamp <= "2024-01-0{end:d}T00:00:00Z"', query_filter)
    self.assertNotIn('instance_id', filters[0])
    self.assertIn('resource.labels.instance_id="9"', filters[2])
    self.assertEqual(
        self._module.period_covered_by_retrieved_logs,
        {'start': times[1], 'end': times[7]})

  def testGetResourceParentTree(self):
    """Tests how the parent of a resource is found."""
    self._module.mode = gcp_crt_helper.OperatingMode.OFFLINE
    # pyrefly: ignore[bad-argument-type]
    self.assertIsNone(self._module._GetResourceParentTree(None))

    known = _Resource(f'{_ZONE:s}/disks/known', '1')
    self._module.resources_dict = {'1': known}
    for parent, expected in (
        (_Resource(f'{_ZONE:s}/disks/known'), known),
        (_Resource(f'{_ZONE:s}/disks/other', '1'), known),
        (_Resource(f'{_ZONE:s}/disks/unknown'), None)):
      child = _Resource(f'{_ZONE:s}/disks/child', '2', parent=parent)
      result = self._module._GetResourceParentTree(child)
      self.assertIs(result, expected or parent)
      self.assertIn(child, result.children)  # pyrefly: ignore[missing-attribute]

  def testGetResourceParentTreeDeleted(self):
    """Tests that a deleted parent is searched in the logs."""
    parent = _Resource(f'{_ZONE:s}/disks/parent', created='')
    found = _Resource(f'{_ZONE:s}/disks/parent', '3')
    search = test_lib.Recorder(found)
    test_lib.ReplaceAttribute(
        self, self._module, '_SearchForDeletedResource', search)
    child = _Resource(f'{_ZONE:s}/disks/child', '2', parent=parent)

    self.assertIs(self._module._GetResourceParentTree(child), found)

    self.assertEqual(search.calls, [((parent, child.creation_timestamp), {})])
    self.assertIs(self._module.resources_dict['3'], found)

  def testFindResource(self):
    """Tests the location and project filters."""
    resource = _Resource(f'{_ZONE:s}/disks/disk', '1')
    self._module.resources_dict = {'1': resource}
    find = self._module._FindResource
    self.assertIs(find('disk', 'gce_disk', 'zone-a', 'project'), resource)
    self.assertIsNone(find('disk', 'gce_disk', 'zone-b'))
    self.assertIsNone(find('disk', 'gce_disk', None, 'other'))
    self.assertIsNone(find('disk', 'gce_image'))

  def testSearchForDeletedResource(self):
    """Tests searching backwards until a complete resource is found."""
    self._module.project_id = 'project'
    resource = _Resource(f'{_ZONE:s}/disks/disk', '1')
    found = _Resource(f'{_ZONE:s}/disks/disk', '2')
    found.deletion_timestamp = _DATE
    logs = test_lib.Recorder([])
    test_lib.ReplaceAttribute(self, self._module, '_GetLogMessages', logs)

    def _Parse(unused_messages):
      if len(logs.calls) == 2:
        self._module.resources_dict['2'] = found

    test_lib.ReplaceAttribute(self, self._module, '_ParseLogMessages', _Parse)
    start = datetime.datetime.now(_UTC)

    result = self._module._SearchForDeletedResource(resource, start)

    self.assertIs(result, found)
    self.assertEqual(logs.calls[0], ((
        'project', start - datetime.timedelta(days=30),
        start + datetime.timedelta(minutes=20), '1'), {}))
    self.assertEqual(len(logs.calls), 2)

  def testSearchForDeletedResourceNotFound(self):
    """Tests that the search stops after 400 days."""
    self._module.project_id = 'project'
    resource = _Resource(f'{_ZONE:s}/disks/disk', '1')
    logs = test_lib.Recorder([])
    test_lib.ReplaceAttribute(self, self._module, '_GetLogMessages', logs)
    # A resource that is found, but that was not deleted, does not count.
    self._module.resources_dict = {'2': _Resource(f'{_ZONE:s}/disks/disk', '2')}
    start = datetime.datetime.now(_UTC) - datetime.timedelta(days=350)

    self.assertIsNone(
        self._module._SearchForDeletedResource(resource, start))
    self.assertEqual(len(logs.calls), 2)

    for arguments in ((None, start), (resource, None),
                      (_Resource('projects/x/global/images/i'), start)):
      # pyrefly: ignore[bad-argument-type]
      self.assertIsNone(self._module._SearchForDeletedResource(*arguments))
    self.assertEqual(len(logs.calls), 2)


class GCPCloudResourceTreeParseTest(modules_test_base.ModuleTestBase):
  """Tests parsing of log messages and compute API responses."""

  # pyrefly: ignore[bad-override-mutable-attribute]
  _module: gcp_crt.GCPCloudResourceTree

  # pylint: disable=protected-access

  def setUp(self):
    super().setUp()
    self._InitModule(gcp_crt.GCPCloudResourceTree)

  def _Message(self, method, resource_name, target_id, request=None):
    """Returns a log message of an operation."""
    request = dict(request or {})
    request['@type'] = f'type.googleapis.com/{method:s}'
    return {
        'resource': {'labels': {'project_id': 'project'}},
        'protoPayload': {
            'resourceName': resource_name,
            'requestMetadata': {
                'callerIp': '10.0.0.1', 'callerSuppliedUserAgent': 'agent'},
            'request': request,
            'response': {
                '@type': 'type/operation', 'targetId': target_id,
                'insertTime': _DATE, 'user': 'user'}}}

  def testIgnoredMessages(self):
    """Tests messages that add no resources."""
    error = self._Message('compute.disks.insert', f'{_ZONE:s}/disks/a', '1')
    error['protoPayload']['response']['@type'] = 'type/error'
    unsupported = self._Message('compute.networks.insert', 'a', '2')
    no_response = self._Message(
        'compute.disks.insert', f'{_ZONE:s}/disks/b', '3')
    del no_response['protoPayload']['response']
    messages = [{}, no_response, error, unsupported]

    with self.assertLogs(self._module.logger, level='WARNING') as logs:
      self._module._ParseLogMessages(messages)

    self.assertEqual(self._module.resources_dict, {})
    self.assertIn('compute.networks.insert not supported', logs.output[0])

  def testDelete(self):
    """Tests a delete operation."""
    self._module._ParseLogMessages([
        self._Message('compute.disks.delete', f'{_ZONE:s}/disks/a', '1')])

    resource = self._module.resources_dict['1']
    self.assertEqual(
        (resource.name, resource.deleted_by, resource.deleter_ip_address,
         resource.deleter_useragent),
        ('a', 'user', '10.0.0.1', 'agent'))
    self.assertEqual(
        resource.deletion_timestamp,
        datetime.datetime(2024, 1, 2, 3, 4, 5, tzinfo=_UTC))

  def testCreateSnapshot(self):
    """Tests new and known snapshots that were created from a disk."""
    message = self._Message(
        'compute.disks.createSnapshot', 'disk', '7', {'name': 'snapshot'})

    self._module._ParseLogMessages([message, message])

    self.assertEqual(list(self._module.resources_dict), ['7-snapshot'])
    snapshot = self._module.resources_dict['7-snapshot']
    self.assertEqual(
        snapshot.resource_name, 'projects/project/global/snapshots/snapshot')
    self.assertEqual(snapshot.creator_ip_address, '10.0.0.1')

  def testParentsFromRequest(self):
    """Tests parents from a source instance and from a known disk."""
    known = _Resource(f'{_ZONE:s}/disks/known', '1')
    self._module.resources_dict = {'1': known}

    self._module._ParseLogMessages([
        self._Message(
            'compute.machineImages.insert',
            'projects/project/global/machineImages/m', '2',
            {'sourceInstance': f'{_ZONE:s}/instances/i'}),
        self._Message(
            'compute.image.insert', 'projects/project/global/images/i', '3',
            {'sourceDisk': f'{_ZONE:s}/disks/known'})])

    parent = self._module.resources_dict['2'].parent
    # pyrefly: ignore[missing-attribute]
    self.assertEqual((parent.name, parent.type), ('i', 'gce_instance'))
    self.assertIs(self._module.resources_dict['3'].parent, known)

  def testInstanceDisks(self):
    """Tests all ways in which an instance gets its disks."""
    known = _Resource(f'{_ZONE:s}/disks/known', '1', created='')
    image = _Resource('projects/project/global/images/image', '2')
    self._module.resources_dict = {'1': known, '2': image}
    disks = [
        {'deviceName': 'known'},
        {'deviceName': 'from-image', 'initializeParams': {
            'sourceImage': 'projects/project/global/images/image'}},
        {'deviceName': 'from-snapshot', 'initializeParams': {
            'sourceSnapshot': 'projects/project/global/snapshots/s'}},
        {'deviceName': 'clone', 'source': f'{_ZONE:s}/disks/source'},
        {'deviceName': 'instance'}]

    self._module._ParseLogMessages([self._Message(
        'compute.instances.insert', f'{_ZONE:s}/instances/instance', '9',
        {'disks': disks})])

    instance = self._module.resources_dict['9']
    self.assertEqual(
        [disk.name for disk in instance.disks],
        ['known', 'from-image', 'from-snapshot', 'clone', 'instance'])
    self.assertEqual(known.created_by, 'user')
    self.assertEqual(known.creator_ip_address, '10.0.0.1')
    self.assertIs(instance.disks[1].parent, image)
    # pyrefly: ignore[missing-attribute]
    self.assertEqual(instance.disks[2].parent.type, 'gce_snapshot')
    # pyrefly: ignore[missing-attribute]
    self.assertEqual(instance.disks[3].parent.name, 'source')
    boot_disk = self._module.resources_dict['9-disk']
    self.assertIs(instance.parent, boot_disk)
    self.assertEqual(boot_disk.creation_timestamp, instance.creation_timestamp)

  def testInstanceFromMachineImage(self):
    """Tests that disks of a machine image have it as parent."""
    self._module._ParseLogMessages([self._Message(
        'compute.instances.insert', f'{_ZONE:s}/instances/instance', '9',
        {'sourceMachineImage': 'projects/project/global/machineImages/m',
         'disks': [{'deviceName': 'disk'}]})])

    instance = self._module.resources_dict['9']
    # pyrefly: ignore[missing-attribute]
    self.assertEqual(instance.disks[0].parent.name, 'm')
    self.assertIs(instance.parent, instance.disks[0])

  def testRetrieveListOfDisks(self):
    """Tests the sources of disks."""
    response = {'items': {'zone': {'disks': [
        {'id': '1', 'selfLink': f'{_ZONE:s}/disks/a', 'creationTimestamp': _DATE,
         'sourceSnapshot': 'projects/project/global/snapshots/s',
         'sourceSnapshotId': '11'},
        {'id': '2', 'selfLink': f'{_ZONE:s}/disks/b', 'creationTimestamp': _DATE,
         'sourceImage': 'projects/project/global/images/i',
         'sourceImageId': '12'}]}}}

    result = self._module._RetrieveListOfDisks('project', _ComputeAPI(response))

    self.assertEqual(
        # pyrefly: ignore[missing-attribute]
        [(disk.parent.name, disk.parent.type, disk.parent.id)
         for disk in result.values()],
        [('s', 'gce_snapshot', '11'), ('i', 'gce_image', '12')])

  def testRetrieveListOfDiskImages(self):
    """Tests an image of a snapshot."""
    response = {'items': [{
        'id': '1', 'selfLink': 'projects/project/global/images/i',
        'creationTimestamp': _DATE,
        'sourceSnapshot': 'projects/project/global/snapshots/s',
        'sourceSnapshotId': '11'}]}

    result = self._module._RetrieveListOfDiskImages(
        'project', _ComputeAPI(response))

    self.assertEqual(result['1'].parent.id, '11')  # pyrefly: ignore[missing-attribute]

  def testRetrieveListOfInstances(self):
    """Tests that known disks are used, and unknown get the machine image."""
    known = _Resource(f'{_ZONE:s}/disks/vm', '1')
    self._module.resources_dict = {'1': known}
    response = {'items': {'zone': {'instances': [{
        'id': '9', 'selfLink': f'{_ZONE:s}/instances/vm',
        'creationTimestamp': _DATE,
        'sourceMachineImage': 'projects/project/global/machineImages/m',
        'disks': [{'source': f'{_ZONE:s}/disks/vm'},
                  {'deviceName': 'local'}]}]}}}

    instance = self._module._RetrieveListOfInstances(
        'project', _ComputeAPI(response))['9']

    self.assertIs(instance.disks[0], known)
    self.assertIs(instance.parent, known)
    self.assertIn(instance, known.children)
    self.assertEqual(known.parent.name, 'm')  # pyrefly: ignore[missing-attribute]

  def testRetrieveListOfInstanceTemplates(self):
    """Tests templates with existing and new disks."""
    existing = _Resource(f'{_ZONE:s}/disks/existing', '1')
    device = _Resource(f'{_ZONE:s}/disks/device', '2')
    self._module.resources_dict = {'1': existing, '2': device}
    response = {'items': [{
        'id': '9',
        'selfLink': 'projects/project/global/instanceTemplates/template',
        'creationTimestamp': _DATE,
        'properties': {'disks': [
            {'source': f'{_ZONE:s}/disks/existing'},
            {'deviceName': 'device', 'initializeParams': {
                'sourceImage': 'projects/project/global/images/i'}}]}}]}

    template = self._module._RetrieveListOfInstanceTemplates(
        'project', _ComputeAPI(response))['9']

    self.assertEqual(template.disks, [existing, device])
    self.assertIn(template, existing.children)
    self.assertIn(template, device.children)
    self.assertEqual(device.parent.name, 'i')  # pyrefly: ignore[missing-attribute]

  def testRetrieveListOfMachineImages(self):
    """Tests that a known source instance is the parent."""
    instance = _Resource(f'{_ZONE:s}/instances/vm', '1')
    self._module.resources_dict = {'1': instance}
    response = {'items': [{
        'id': '9', 'selfLink': 'projects/project/global/machineImages/m',
        'creationTimestamp': _DATE,
        'sourceInstance': f'{_ZONE:s}/instances/vm'}]}

    result = self._module._RetrieveListOfMachineImages(
        'project', _ComputeAPI(response))

    self.assertIs(result['9'].parent, instance)


class ResourceTest(unittest.TestCase):
  """Tests the Resource class."""

  def testResourceName(self):
    """Tests that the resource name is built from the attributes."""
    location_types = gcp_crt_helper.LocationType
    test_cases = [
        ('gce_disk', location_types.ZONE, 'zones/here/disks'),
        ('gce_instance', location_types.REGION, 'regions/here/instances'),
        ('gce_image', location_types.GLOBAL, 'global/images'),
        ('gce_machine_image', location_types.GLOBAL, 'global/machineImages'),
        ('gce_instance_template', location_types.GLOBAL,
         'global/instanceTemplates'),
        ('gce_snapshot', location_types.GLOBAL, 'global/snapshots'),
        ('other', location_types.GLOBAL, 'global/other')]
    for resource_type, location_type, expected_path in test_cases:
      resource = gcp_crt_helper.Resource()
      resource.name = 'name'
      resource.project_id = 'project'
      resource.location = 'here'
      resource.type = resource_type
      resource.location_type = location_type
      self.assertEqual(
          resource.resource_name, f'projects/project/{expected_path:s}/name')

    resource.location_type = None
    self.assertEqual(resource.resource_name, '')

  def testResourceNameSetter(self):
    """Tests regional resources and unknown types."""
    resource = _Resource('projects/p/regions/r/things/n')
    self.assertEqual(
        (resource.type, resource.location, resource.project_id,
         resource.location_type),
        ('things', 'r', 'p', gcp_crt_helper.LocationType.REGION))

  def testTimestampsAndDeleted(self):
    """Tests timestamps as datetime, and IsDeleted."""
    date = datetime.datetime(2024, 1, 2, tzinfo=_UTC)
    resource = gcp_crt_helper.Resource()
    self.assertTrue(resource.IsDeleted())
    resource.creation_timestamp = date
    self.assertFalse(resource.IsDeleted())
    resource.deletion_timestamp = date
    self.assertTrue(resource.IsDeleted())
    self.assertEqual(resource.creation_timestamp, date)
    self.assertEqual(
        resource.AsDict()['deletion_timestamp'], '2024-01-02T00:00:00Z')

  def testTree(self):
    """Tests the tree with parents and grandchildren, as text and JSON."""
    root = _Resource(f'{_ZONE:s}/disks/root', '1')
    middle = _Resource(f'{_ZONE:s}/disks/middle', '2', parent=root)
    leaf = _Resource(f'{_ZONE:s}/disks/leaf', '3-disk', parent=middle)
    child = _Resource(f'{_ZONE:s}/disks/child', '4')
    grandchild = _Resource(f'{_ZONE:s}/disks/grandchild', '5')
    child.children.add(grandchild)
    leaf.children.add(child)
    leaf.deletion_timestamp = '2024-02-03T04:05:06.000+01:00'

    self.assertEqual(
        [entry['tree'] for entry in leaf.GenerateTree()],
        ['root', '|----middle', '|----|----leaf', '|----|----|----child',
         '|----|----|----|----grandchild'])
    rows = str(leaf).split('\n')
    self.assertEqual(len(rows), 11)
    self.assertEqual(
        [part.strip() for part in rows[6].split('|')[:7]],
        ['', 'gce_disk', '2024-01-02 03:04:05', '', '',
         '2024-02-03 03:05:06', ''])
    encoded = json.loads(
        json.dumps({'key': root}, cls=gcp_crt_helper.ResourceEncoder))
    self.assertEqual(encoded['key']['name'], 'root')
    with self.assertRaises(TypeError):
      json.dumps(object(), cls=gcp_crt_helper.ResourceEncoder)
