#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Tests the GCStoGCEImage module."""

import types
import unittest
from unittest import mock

from absl.testing import parameterized
from googleapiclient.errors import HttpError
import httplib2
from libcloudforensics.providers.gcp.internal import project as gcp_project
from libcloudforensics.providers.gcp.internal import compute

from dftimewolf.lib import errors
from dftimewolf.lib.containers import containers
from dftimewolf.lib.exporters import gcs_to_gce_image
from tests.lib import modules_test_base
from tests.lib import test_lib


FAKE_GCS_OBJECTS = 'gs://fake-gcs-bucket/one,gs://fake-gcs-bucket/two'
FAKE_GCP_PROJECT_NAME = 'fake-project'
FAKE_GCP_PROJECT = gcp_project.GoogleCloudProject(
    FAKE_GCP_PROJECT_NAME)
FAKE_ROLE_LIST = {
  'roles': [
    {
      'name': 'projects/fake-project/roles/disk_build_role',
      'title': 'disk_build_role',
      'description': 'disk_build_role',
      'etag': 'BwXMs700pUk='
    }
  ]
}
FAKE_PROJECT_GET = {
  'projectNumber': '123456789012'
}
FAKE_IMPORT_IMAGE_RESPONSES = [
  compute.GoogleComputeImage(
    FAKE_GCP_PROJECT_NAME,
    'fake_zone',
    'fake-gcs-bucket-one'),
  compute.GoogleComputeImage(FAKE_GCP_PROJECT_NAME,
  'fake_zone',
  'fake-gcs-bucket-two')
]
FAKE_STATE_GCS_OBJECT_LIST = [
  containers.GCSObject('gs://fake-gcs-bucket/one'),
  containers.GCSObject('gs://fake-gcs-bucket/two')
]


class GCSToGCEImageTest(modules_test_base.ModuleTestBase):
  """Tests for the Google Cloud disk exporter."""

  _module: gcs_to_gce_image.GCSToGCEImage  # pyrefly: ignore[bad-override-mutable-attribute]

  def setUp(self):
    self._InitModule(gcs_to_gce_image.GCSToGCEImage)
    super().setUp()

  # pylint: disable=line-too-long,unused-argument
  @mock.patch('libcloudforensics.providers.gcp.internal.common.default', return_value = ('', None))
  # pylint: enable=line-too-long
  def testSetUp(self, mock_auth_default):
    """Tests SetUp of the exporter."""
    self._module.SetUp(FAKE_GCP_PROJECT_NAME, FAKE_GCS_OBJECTS)

    actual_objects = [c.path for \
        c in self._module.GetContainers(containers.GCSObject)]

    self.assertEqual(FAKE_GCP_PROJECT_NAME, self._module.dest_project_name)
    self.assertEqual(sorted(actual_objects), sorted([
        'gs://fake-gcs-bucket/one',
        'gs://fake-gcs-bucket/two']))

  # pylint: disable=line-too-long,unused-argument
  @mock.patch('libcloudforensics.providers.gcp.internal.project.GoogleCloudProject', return_value = FAKE_GCP_PROJECT)
  @mock.patch('libcloudforensics.providers.gcp.internal.compute.GoogleCloudCompute.ImportImageFromStorage')
  @mock.patch('libcloudforensics.providers.gcp.internal.common.default', return_value = ('', None))
  @mock.patch('googleapiclient.discovery.Resource')
  @mock.patch('time.sleep', return_value=None)
  # pylint: enable=line-too-long
  def testProcessFromParams(self,
      mock_sleep,
      mock_gcp_service,
      mock_auth_default,
      mock_lcf_import_image_from_storage,
      mock_gcp_project):
    """Tests the exporter's Process() function when the list comes from
    passed in parameters."""
    mock_lcf_import_image_from_storage.side_effect = FAKE_IMPORT_IMAGE_RESPONSES
    mock_gcp_service().roles().list().execute.return_value = FAKE_ROLE_LIST
    mock_gcp_service().roles().list_next.return_value = None
    mock_gcp_service().projects().get().execute.return_value = FAKE_PROJECT_GET

    self._module.SetUp(FAKE_GCP_PROJECT_NAME, FAKE_GCS_OBJECTS)

    self._ProcessModule()

    actual_output = [c.name for \
        c in self._module.GetContainers(containers.GCEImage)]

    self.assertEqual(sorted(actual_output), sorted([
        'fake-gcs-bucket-one',
        'fake-gcs-bucket-two']))

  # pylint: disable=line-too-long
  @mock.patch('libcloudforensics.providers.gcp.internal.project.GoogleCloudProject', return_value = FAKE_GCP_PROJECT)
  @mock.patch('libcloudforensics.providers.gcp.internal.compute.GoogleCloudCompute.ImportImageFromStorage')
  @mock.patch('libcloudforensics.providers.gcp.internal.common.default', return_value = ('', None))
  @mock.patch('googleapiclient.discovery.Resource')
  @mock.patch('time.sleep', return_value=None)
  # pylint: enable=line-too-long
  def testProcessFromState(self,
      mock_sleep,
      mock_gcp_service,
      mock_auth_default,
      mock_lcf_import_image_from_storage,
      mock_gcp_project):
    """Tests the exporter's Process() function when the list comes from
    a passed in state container."""
    mock_gcp_service().roles().list().execute.return_value = FAKE_ROLE_LIST
    mock_gcp_service().roles().list_next.return_value = None
    mock_gcp_service().projects().get().execute.return_value = FAKE_PROJECT_GET
    mock_lcf_import_image_from_storage.side_effect = FAKE_IMPORT_IMAGE_RESPONSES

    for c in FAKE_STATE_GCS_OBJECT_LIST:
      self._module.StoreContainer(c)

    self._module.SetUp(FAKE_GCP_PROJECT_NAME)

    self._ProcessModule()

    actual_output = [c.name for \
        c in self._module.GetContainers(containers.GCEImage)]

    self.assertEqual(sorted(actual_output), sorted([
        'fake-gcs-bucket-one',
        'fake-gcs-bucket-two']))


def _Call(result):
  """Returns an API method stub, whose request has the result."""
  return test_lib.Recorder(
      types.SimpleNamespace(execute=test_lib.Recorder(result)))


class GCSToGCEImageRoleTest(modules_test_base.ModuleTestBase):
  """Tests how GCSToGCEImage prepares and removes the IAM role."""

  _module: gcs_to_gce_image.GCSToGCEImage  # pyrefly: ignore[bad-override-mutable-attribute]

  def setUp(self):
    super().setUp()
    self._InitModule(gcs_to_gce_image.GCSToGCEImage)
    self._module.dest_project_name = 'project'
    self._role_name = (
        f'projects/project/roles/{gcs_to_gce_image.IMAGE_BUILD_ROLE_NAME:s}')
    self._sleep = test_lib.Recorder()
    test_lib.ReplaceAttribute(
        self, gcs_to_gce_image, 'time',
        types.SimpleNamespace(sleep=self._sleep))

    self._listed_roles: list[dict] = []
    self._project_roles = types.SimpleNamespace(
        create=_Call({'name': 'created'}),
        get=_Call({'title': 't', 'description': 'd',
                   'includedPermissions': ['extra']}),
        patch=_Call({}),
        undelete=_Call({'name': 'undeleted'}),
        delete=_Call({}))
    roles = types.SimpleNamespace(
        list=lambda **unused: types.SimpleNamespace(
            execute=lambda: {'roles': self._listed_roles}),
        list_next=lambda **unused: None)
    projects = types.SimpleNamespace(roles=lambda: self._project_roles)
    self._module.iam_service = types.SimpleNamespace(
        roles=lambda: roles, projects=lambda: projects)

    self._policy = {'bindings': [
        {'role': 'roles/iam.serviceAccountUser', 'members': ['user:a']},
        {'role': 'used', 'members': []},
        {'role': 'roles/storage.objectViewer', 'members': []}]}
    self._set_policy = _Call({})
    crm_projects = types.SimpleNamespace(
        get=_Call({'projectNumber': '123'}),
        getIamPolicy=_Call(self._policy),
        setIamPolicy=self._set_policy)
    test_lib.ReplaceAttribute(
        self, gcs_to_gce_image, 'common', types.SimpleNamespace(
            CreateService=lambda *unused: types.SimpleNamespace(
                projects=lambda: crm_projects)))

  @parameterized.named_parameters(
      ('missing', None, 'created'),
      ('deleted', True, 'undeleted'),
      ('existing', False, ''))
  def testPreProcess(self, deleted, expected_name):
    """Tests a missing, a deleted and an existing role."""
    if deleted is not None:
      self._listed_roles.append(
          {'name': self._role_name, 'deleted': deleted})
    expected_name = expected_name or self._role_name
    self._policy['bindings'][1]['role'] = expected_name

    self._module.PreProcess()

    self.assertEqual(self._module.role_name, expected_name)
    patch = self._project_roles.patch.calls[0][1]
    self.assertEqual(patch['name'], expected_name)
    self.assertEqual(
        patch['body']['includedPermissions'],
        gcs_to_gce_image.REQUIRED_PERMS + ['extra'])
    bindings = self._set_policy.calls[0][1]['body']['policy']['bindings']
    self.assertEqual(
        [binding['members'] for binding in bindings], [
            ['user:a', 'serviceAccount:123@cloudbuild.gserviceaccount.com'],
            ['serviceAccount:123@cloudbuild.gserviceaccount.com'],
            ['serviceAccount:123-compute@developer.gserviceaccount.com']])
    self.assertEqual(self._sleep.calls, [((30,), {})])

  def testPostProcessError(self):
    """Tests that an error to delete the role raises."""
    self._project_roles.delete = test_lib.Recorder(
        HttpError(httplib2.Response({'status': 403}), b'denied'))
    with self.assertRaisesRegex(errors.DFTimewolfError, 'denied'):
      self._module.PostProcess()
    self.assertEqual(self._module.GetThreadPoolSize(), 10)

  def testPreProcessError(self):
    """Tests that an IAM error raises."""
    self._project_roles.create = test_lib.Recorder(
        HttpError(httplib2.Response({'status': 403}), b'denied'))
    with self.assertRaisesRegex(errors.DFTimewolfError, 'denied'):
      self._module.PreProcess()
    self.assertEqual(self._project_roles.patch.calls, [])


if __name__ == '__main__':
  unittest.main()
