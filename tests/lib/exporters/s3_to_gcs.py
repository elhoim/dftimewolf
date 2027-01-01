#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Tests the S3ToGCSCopy module."""

import types
import unittest
from unittest import mock

from libcloudforensics.errors import ResourceCreationError
from libcloudforensics.providers.gcp.internal import project as gcp_project

from dftimewolf.lib import errors
from dftimewolf.lib.containers import containers
from dftimewolf.lib.exporters import s3_to_gcs
from tests.lib import modules_test_base
from tests.lib import test_lib


FAKE_AWS_REGION = 'fake-region-1'
FAKE_AWS_AZ = FAKE_AWS_REGION + 'a'
FAKE_S3_OBJECTS = 's3://fake-s3-bucket/one,s3://fake-s3-bucket/two'

FAKE_GCP_PROJECT_NAME = 'fake-project'
FAKE_GCS_BUCKET = 'fake-gcs-bucket'
FAKE_GCP_ZONE = 'fake-zone'
FAKE_GCP_PROJECT = gcp_project.GoogleCloudProject(
    FAKE_GCP_PROJECT_NAME)
FAKE_GCP_LIST_BUCKETS_RESPONSE = []
FAKE_GCP_CREATE_BUCKET_RESPONSE = {}

FAKE_STATE_S3_OBJECT_LIST = [
  containers.AWSS3Object('s3://fake-s3-bucket/one'),
  containers.AWSS3Object('s3://fake-s3-bucket/two'),
]

FAKE_EXPECTED_OUTPUT = [
  'gs://fake-gcs-bucket/one',
  'gs://fake-gcs-bucket/two'
]

class S3ToGCSCopyTest(modules_test_base.ModuleTestBase):
  """Tests for the Google Cloud disk exporter."""

  _module: s3_to_gcs.S3ToGCSCopy  # pyrefly: ignore[bad-override-mutable-attribute]

  def setUp(self):
    self._InitModule(s3_to_gcs.S3ToGCSCopy)
    super().setUp()

  # pylint: disable=line-too-long
  @mock.patch('libcloudforensics.providers.gcp.internal.storage.GoogleCloudStorage.ListBuckets')
  # pylint: enable=line-too-long
  def testSetUp(self, mock_gcp_list_buckets):
    """Tests SetUp of the exporter."""
    mock_gcp_list_buckets.return_value = FAKE_GCP_LIST_BUCKETS_RESPONSE

    self._module.SetUp(FAKE_AWS_REGION,
        FAKE_GCP_PROJECT_NAME,
        FAKE_GCS_BUCKET,
        FAKE_S3_OBJECTS)

    expected_objects = FAKE_S3_OBJECTS.split(',')
    actual_objects = [c.path for \
        c in self._module.GetContainers(containers.AWSS3Object)]

    self.assertEqual(FAKE_AWS_REGION, self._module.aws_region)
    self.assertEqual(FAKE_GCP_PROJECT_NAME, self._module.dest_project_name)
    self.assertEqual(FAKE_GCS_BUCKET, self._module.dest_bucket)
    self.assertEqual(sorted(expected_objects), sorted(actual_objects))

  # pylint: disable=line-too-long
  @mock.patch('libcloudforensics.providers.gcp.internal.project.GoogleCloudProject')
  @mock.patch('libcloudforensics.providers.gcp.internal.storage.GoogleCloudStorage.ListBuckets')
  @mock.patch('libcloudforensics.providers.gcp.internal.storage.GoogleCloudStorage.CreateBucket')
  @mock.patch('dftimewolf.lib.exporters.s3_to_gcs.S3ToGCSCopy._SetBucketServiceAccountPermissions')
  @mock.patch('libcloudforensics.providers.gcp.internal.storagetransfer.GoogleCloudStorageTransfer.S3ToGCS')
  @mock.patch('time.sleep', return_value=None)
  # pylint: enable=line-too-long
  def testProcessFromParams(self,
      mock_sleep,
      mock_s3_to_gcs,
      mock_set_bucket_perms,
      mock_gcp_create_bucket,
      mock_gcp_list_buckets,
      mock_gcp_project):
    """Tests the exporter's Process() function when the list comes from
    passed in parameters."""
    mock_gcp_project.return_value = FAKE_GCP_PROJECT
    mock_gcp_list_buckets.return_value = FAKE_GCP_LIST_BUCKETS_RESPONSE
    mock_gcp_create_bucket.return_value = FAKE_GCP_CREATE_BUCKET_RESPONSE
    mock_set_bucket_perms.return_value = None
    mock_s3_to_gcs.return_value = None
    mock_sleep.return_value = None

    self._module.SetUp(FAKE_AWS_REGION,
        FAKE_GCP_PROJECT_NAME,
        FAKE_GCS_BUCKET,
        FAKE_S3_OBJECTS)

    self._ProcessModule()

    expected_output = ['gs://fake-gcs-bucket/one', 'gs://fake-gcs-bucket/two']
    actual_output = [c.path for \
        c in self._module.GetContainers(containers.GCSObject)]

    self.assertEqual(sorted(expected_output), sorted(actual_output))

  # pylint: disable=line-too-long
  @mock.patch('libcloudforensics.providers.gcp.internal.project.GoogleCloudProject')
  @mock.patch('libcloudforensics.providers.gcp.internal.storage.GoogleCloudStorage.ListBuckets')
  @mock.patch('libcloudforensics.providers.gcp.internal.storage.GoogleCloudStorage.CreateBucket')
  @mock.patch('dftimewolf.lib.exporters.s3_to_gcs.S3ToGCSCopy._SetBucketServiceAccountPermissions')
  @mock.patch('libcloudforensics.providers.gcp.internal.storagetransfer.GoogleCloudStorageTransfer.S3ToGCS')
  @mock.patch('time.sleep', return_value=None)
  # pylint: enable=line-too-long
  def testProcessFromState(self,
      mock_sleep,
      mock_s3_to_gcs,
      mock_set_bucket_perms,
      mock_gcp_create_bucket,
      mock_gcp_list_buckets,
      mock_gcp_project):
    """Tests the exporter's Process() function when the list comes from
    a passed in state container."""
    mock_gcp_project.return_value = FAKE_GCP_PROJECT
    mock_gcp_list_buckets.return_value = FAKE_GCP_LIST_BUCKETS_RESPONSE
    mock_gcp_create_bucket.return_value = FAKE_GCP_CREATE_BUCKET_RESPONSE
    mock_set_bucket_perms.return_value = None
    mock_s3_to_gcs.return_value = None
    mock_sleep.return_value = None

    for c in FAKE_STATE_S3_OBJECT_LIST:
      self._module.StoreContainer(c)

    self._module.SetUp(FAKE_AWS_REGION,
        FAKE_GCP_PROJECT_NAME,
        FAKE_GCS_BUCKET)

    self._ProcessModule()

    expected_output = ['gs://fake-gcs-bucket/one', 'gs://fake-gcs-bucket/two']
    actual_output = [c.path for \
        c in self._module.GetContainers(containers.GCSObject)]

    self.assertEqual(sorted(expected_output), sorted(actual_output))


class S3ToGCSCopyErrorTest(modules_test_base.ModuleTestBase):
  """Tests bucket handling and errors of S3ToGCSCopy."""

  _module: s3_to_gcs.S3ToGCSCopy  # pyrefly: ignore[bad-override-mutable-attribute]

  def setUp(self):
    super().setUp()
    self._InitModule(s3_to_gcs.S3ToGCSCopy)
    request = types.SimpleNamespace(
        execute=lambda: {'accountEmail': 'account@host'})
    accounts = types.SimpleNamespace(get=lambda projectId: request)
    self._storage = types.SimpleNamespace(
        CreateBucket=test_lib.Recorder(),
        ListBuckets=test_lib.Recorder([]))
    self._project = types.SimpleNamespace(
        storage=self._storage,
        storagetransfer=types.SimpleNamespace(
            GcstApi=lambda: types.SimpleNamespace(
                googleServiceAccounts=lambda: accounts),
            S3ToGCS=test_lib.Recorder()))
    test_lib.ReplaceAttribute(
        self, s3_to_gcs, 'gcp_project', types.SimpleNamespace(
            GoogleCloudProject=test_lib.Recorder(self._project)))
    self._policy = types.SimpleNamespace(bindings=[], version=1)
    self._bucket = types.SimpleNamespace(
        get_iam_policy=test_lib.Recorder(self._policy),
        set_iam_policy=test_lib.Recorder())
    test_lib.ReplaceAttribute(
        self, s3_to_gcs, 'storage_client',
        lambda project: types.SimpleNamespace(
            get_bucket=lambda unused_name: self._bucket))

  def testSetUpWithoutBucket(self):
    """Tests that a destination bucket is required."""
    with self.assertRaisesRegex(
        errors.DFTimewolfError, 'No destination GCP bucket'):
      self._module.SetUp('region', 'project', '', 's3://a/b')
    self.assertEqual(
        self._module.GetContainers(containers.AWSS3Object), [])

  def testPreProcessCreatesBucket(self):
    """Tests that a bucket is created, and the account gets access."""
    self._module.SetUp('region', 'project', 'bucket')

    self._module.PreProcess()
    self._module.PostProcess()

    self.assertEqual(self._storage.CreateBucket.calls, [(('bucket',), {})])
    self.assertEqual(self._policy.version, 3)
    self.assertEqual(self._policy.bindings, [
        {'role': 'roles/storage.legacyBucketWriter',
         'members': ['serviceAccount:account@host']},
        {'role': 'roles/storage.objectViewer',
         'members': ['serviceAccount:account@host']}])
    self.assertEqual(
        self._bucket.set_iam_policy.calls, [((self._policy,), {})])

  def testPreProcessExistingBucket(self):
    """Tests that an existing bucket is not created."""
    self._storage.ListBuckets = test_lib.Recorder([{'id': 'bucket'}])
    self._module.SetUp('region', 'project', 'bucket')
    self._module.PreProcess()
    self.assertEqual(self._storage.CreateBucket.calls, [])

  def testBucketCreationError(self):
    """Tests that a bucket that cannot be created raises."""
    self._storage.CreateBucket = test_lib.Recorder(
        ResourceCreationError('no quota', __name__))
    self._module.SetUp('region', 'project', 'bucket')
    with self.assertRaisesRegex(errors.DFTimewolfError, 'no quota'):
      self._module.PreProcess()
    self.assertEqual(self._bucket.set_iam_policy.calls, [])

  def testPermissionError(self):
    """Tests that an error to set permissions raises."""
    self._bucket.set_iam_policy = test_lib.Recorder(ValueError('denied'))
    self._module.SetUp('region', 'project', 'bucket')
    with self.assertRaisesRegex(errors.DFTimewolfError, 'denied'):
      self._module.PreProcess()

  def testProcessFilter(self):
    """Tests that only objects that match the filter are copied."""
    self._module.SetUp(
        'region', 'project', 'bucket', object_filter='s3://a/keep')

    self._module.Process(containers.AWSS3Object('s3://a/skip'))
    self._module.Process(containers.AWSS3Object('s3://a/keep'))

    self.assertEqual(self._project.storagetransfer.S3ToGCS.calls, [
        (('s3://a/keep', 'regiona', 'gs://bucket'), {})])
    self.assertEqual(
        # pyrefly: ignore[missing-attribute]
        [item.path for item in self._DownstreamGetContainer(
            containers.GCSObject)], ['gs://bucket/keep'])
    self.assertEqual(self._module.GetThreadPoolSize(), 30)


if __name__ == '__main__':
  unittest.main()
