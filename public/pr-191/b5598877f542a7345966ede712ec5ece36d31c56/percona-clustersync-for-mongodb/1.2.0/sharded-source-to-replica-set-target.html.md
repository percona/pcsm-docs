> For the complete documentation index, see [llms.txt](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/llms.txt).

# Replicate from a sharded cluster to a replica set

Version added: 1.0.0

Starting with version 1.0.0, Percona ClusterSync for MongoDB (PCSM) supports replication from a sharded MongoDB cluster to a replica set. This lets you migrate data from a sharded deployment without having to recreate the source sharding configuration on the target.

For example, you can use this topology when moving data from a sharded MongoDB Atlas or MongoDB Enterprise deployment to a Percona Server for MongoDB replica set.

For information about sharded cluster support, see [Sharding support in Percona ClusterSync for MongoDB](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/sharding.md).

## Overview

When the PCSM server starts, it detects that the source is sharded and the target is a replica set.

During the initial sync, PCSM creates every source collection selected for replication on the target, including the sharded ones, as a regular collection. It doesn’t carry over the source shard key, because a replica set has no shards to distribute documents across and doesn’t support [`shardCollection`](https://www.mongodb.com/docs/manual/reference/command/shardCollection/) .

During change replication, PCSM skips `shardCollection` events coming from the source [change stream](https://www.mongodb.com/docs/manual/changeStreams/) and keeps applying the data changes it supports. No additional configuration is required.

Note

A collection that is sharded on the source is created as a regular collection on the replica set target. The collection data is copied, but the target collection isn’t sharded.

## What is replicated

Warning

`_id` values must be unique across all source shards. PCSM does not verify their uniqueness. If duplicates exist, documents may be silently skipped or overwritten without causing the synchronization to fail.

| **On the source**                    | **On the replica set target**                                                                           |
| ------------------------------------ | ------------------------------------------------------------------------------------------------------- |
| Sharded collection                   | Created as a regular collection. The shard key isn’t applied because it doesn’t apply to a replica set. |
| Unsharded collection                 | Created and copied as in a replica set to replica set sync.                                             |
| Chunk distribution and primary shard | Not preserved. PCSM replicates data, not cluster metadata.                                              |

## Before you start

- Ensure that `_id` values are unique across all source shards in every collection you want to replicate.
- Ensure the source and target MongoDB versions meet the version requirements.
- Configure authentication for both deployments.
- Configure the source connection string with the `mongos` hostname and port. Configure the target connection string with the replica set members.
- Verify that PCSM can connect to both the source sharded cluster and the target replica set.

## Connection string format

Point the source URI at the `mongos` hostname and port. Point the target URI at the replica set members and name the replica set:

**Example**

```sh
PCSM_SOURCE_URI="mongodb://source-user:password@mongos-source:27017/admin" 

PCSM_TARGET_URI="mongodb://target-user:password@target1:27017,target2:27017,target3:27017/admin?replicaSet=rs0"
```

In this example, `mongos-source:27017` is the `mongos` endpoint for the source sharded cluster. The target URI lists the replica set members and identifies the replica set as `rs0`.

## Usage

The commands and API endpoints are the same as for any other topology. See [Percona ClusterSync for MongoDB commands](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/pcsm-commands.md) for the command reference.

Walkthrough: sharded source to replica set target

Follow these steps:

1. Create two clusters: one sharded source cluster and one target replica set.

1. Create two collections on the sharded cluster:

   1. `sharded_coll` (sharded)
   1. `plain_collection` (unsharded)

1. Add documents to both the collections.

1. Start replication:

   ```sh
   pcsm start
   ```

1. Check the replication status. `clonedSizeBytes` matches `estimatedCloneSizeBytes`, and the state is `running`:

   ```text
   pcsm status
   { 
       "ok": true, 
       "state": "running", 
       "info": "Replicating Changes", 
       "nsCollisionResolution": "failDbs",
       "lagTimeSeconds": 0, 
       "eventsRead": 0, 
       "eventsApplied": 0, 
       "lastReplicatedOpTime": { 
           "ts": "1787645813.1", 
           "isoDate": "2026-08-25T08:16:53Z" 
       }, 
       "initialSync": { 
           "estimatedCloneSizeBytes": 7490, 
           "clonedSizeBytes": 7490, 
           "completed": true, 
           "cloneCompleted": true 
       } 
   }
   ```

1. Run the same query against both deployments and compare the results to confirm that both collections are present and that document counts match:

   ```javascript
   db.sharded_coll.countDocuments()
   db.plain_collection.countDocuments()
   ```

   The collection that was sharded on the source appears here as a regular collection. That is expected.

1. Finalize the sync:

   ```bash
   $ pcsm finalize
   ```

1. Check the status again until the state is `finalized`:

   ```bash
   $ pcsm status
   ```

   ```json
   {
     "ok": true,
     "state": "finalized",
     "info": "Finalized",
     "nsCollisionResolution": "failDbs",
     "lagTimeSeconds": 1,
     "eventsRead": 0,
     "eventsApplied": 0,
     "lastReplicatedOpTime": {
       "ts": "1787645817.1",
       "isoDate": "2026-08-25T08:16:57Z"
     },
     "initialSync": {
       "estimatedCloneSizeBytes": 7490,
       "clonedSizeBytes": 7490,
       "completed": true,
       "cloneCompleted": true
     },
     "finalization": {
       "completed": true,
       "startedAt": "2026-08-25T08:16:57.539447026Z",
       "completedAt": "2026-08-25T08:16:57.539557888Z"
     }
   }
   ```

1. Check the replication logs and confirm that no errors were recorded. For details, see [Logging in Percona ClusterSync for MongoDB](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/logging.md).

1. Confirm that the documents for both `plain_collection` and `sharded_coll` got copied to the destination cluster.

## Next steps

- [Install Percona ClusterSync for MongoDB](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/installation.md)
- [Configure authentication](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/install/authentication.md)
- [Start replication](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/install/usage.md)
- [Monitor replication status](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/install/usage.md#check-the-replication-status)
- [Monitor PCSM performance with Percona Monitoring and Management](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/pmm-setup.md)

## Learn more

[Shard Keys](https://www.mongodb.com/docs/manual/core/sharding-shard-key/)
