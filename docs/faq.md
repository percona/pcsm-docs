# FAQ

## What are the typical use cases for {{pcsm.full_name}}?

{{pcsm.full_name}} is a data migration tool that you can use for various use cases. Among them are:

- Migration from MongoDB Atlas or MongoDB Enterprise to Percona Server for MongoDB.
- Cluster synchronization across environments, such as staging to production.
- Setup of live replication for backup, testing, or audit environments.
- Downtime minimization during a migration by using continuous sync until cutover.

## Which MongoDB versions are supported?

- Source clusters: MongoDB 6.0.17 and later, including Atlas, MongoDB Enterprise Server, and Percona Server for MongoDB
- Target clusters: Percona Server for MongoDB 6.0.17 and later.
- Starting with 0.9.0 you can also replicate between [uneven versions](./version-compatibility.md#version-compatibility-matrix).

    Check [Supported deployments](deployment.md) to learn more.

## Can I sync from Atlas to a self-hosted Percona Server for MongoDB?

Yes. {{pcsm.full_name}} is explicitly built to support Atlas to Percona Server for MongoDB migrations with minimal effort.

## Does {{pcsm.full_name}} require a replica set on the source or target?

Yes. Standalone MongoDB instances are not supported. The source and target must be replica sets or sharded clusters in one of the [supported deployment topologies](deployment.md).

## Does {{pcsm.full_name}} support sharded clusters?

Yes. Sharded MongoDB clusters are supported as both sources and targets.

## Does {{pcsm.full_name}} support bidirectional sync?

No. {{pcsm.full_name}} currently supports one-way synchronization only (source → target). To migrate in the opposite direction, you must start a new, independent one-way run with the connection strings reversed; this does not reverse or continue the original synchronization run. The original run's state and checkpoints cannot be reused. In the new run, the former source becomes the target and already holds the data, so [choose a collision resolution](install/usage.md#choose-a-collision-resolution) before you start.

## Is there a way to monitor sync progress?

Yes. {{pcsm.full_name}} provides Prometheus metrics exposed at the `/metrics` endpoint and provides detailed logging for sync status, lag, and errors. See how you can [configure monitoring with PMM](pmm-setup.md). You can also use a monitoring tool of your choice.

## Can I filter which databases or collections to sync?

Yes. {{pcsm.full_name}} allows you to include/exclude filters for specific databases or collections. You can do it both via the API and using the CLI. To learn more, see [PCSM usage](install/usage.md#start-the-filtered-replication).

## How does {{pcsm.full_name}} handle failures?

{{pcsm.full_name}} is designed with resilience in mind:

- It supports automatic retries on transient errors.
- It uses checkpointing to resume from the last known sync point after a restart.
- Logs include detailed error reporting for troubleshooting.

## Can I use the target if the source cluster goes down?

Yes, if initial sync has completed, {{pcsm.short}} keeps running, and the replication `state` is not `failed`, you can finalize replication and use the target for reads and writes. {{pcsm.short}} connects to the source cluster at startup, so it cannot start or restart while the source is unavailable. However, finalization can succeed even if some source changes are missing from the target. Review replication progress and accept the risk of missing data before proceeding.

See [Finalize after losing the source cluster](install/usage.md#finalize-after-losing-the-source-cluster) for the steps and limitations.

## What database read and write concerns are used?
By default, Percona ClusterSync for MongoDB uses the `"majority"` read concern for reads on the source cluster and the `"majority"` write concern for writes to the target cluster. Starting with 1.1.0, you can choose a different write concern for clone and replication data writes when you start a run. Checkpoints, HA state, and catalog operations always use `"majority"`. See [Configure target write concern](install/usage.md#configure-target-write-concern).

## Why are indexes larger after migrating data with Percona ClusterSync?

In some cases, indexes on the destination cluster may be significantly larger after migration. This is typically due to differences in physical storage layout, not the data or indexes themselves.

Possible causes include:

- Different WiredTiger compression settings between source and destination (for example `zstd` vs `snappy`)
- Percona ClusterSync performs inserts, updates, and deletes during synchronization, which can fragment collections and indexes
- Percona ClusterSync copies documents in `_id` order; if secondary indexes are not correlated with `_id`, index pages may become inefficiently organized, causing additional B-tree page splits and larger indexes
- Different MongoDB or WiredTiger versions
- Different prefix compression settings

Potential mitigation strategies include:

- Rebuilding indexes after migration (`reIndex` or drop/recreate indexes)
- Running `compact`
- Performing a rolling initial sync after the data migration is complete

Larger index files do not necessarily indicate data inconsistency or corruption, and query performance may remain unchanged.