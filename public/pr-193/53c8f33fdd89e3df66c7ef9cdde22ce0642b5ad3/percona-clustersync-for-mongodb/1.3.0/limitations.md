> For the complete documentation index, see [llms.txt](https://docs.percona.com/percona-clustersync-for-mongodb/1.3.0/llms.txt).

# Known issues and limitations

This page lists known limitations for using Percona ClusterSync for MongoDB (PCSM).

## Versions and topology

- MongoDB versions that reached End-of-Life are not supported
- PCSM connects only to the primary node in the replica set. You cannot force connection to secondary members using the [directConnection](https://www.mongodb.com/docs/manual/reference/connection-string/#connection-string-formats) option. This option is ignored.

## Cross-version replication

- **FCV is checked only at startup**

  Version added: 1.2.0

  Each PCSM process checks the FCV on both clusters at startup. PCSM does not recheck FCV while a process is running or when an HA standby is promoted.

  For a planned FCV increase on both clusters, raise the target FCV first. PCSM cannot start if the source FCV is higher than the target FCV or if either cluster is changing its FCV. This startup rule does not change the [limitations on upgrades during a sync](#other). See [FCV compatibility](https://docs.percona.com/percona-clustersync-for-mongodb/1.3.0/version-compatibility.md#feature-compatibility-version-fcv).

- **Downgrade replication is not supported**

  PCSM blocks startup if the source major version is higher than the target major version.

## Sharded clusters

The following limitations apply specifically to sharded cluster replication:

- When both the source and target are sharded clusters, PCSM does not continuously replicate sharding metadata. For ranged shard keys, PCSM uses the source chunk boundaries to initialize the target during the initial sync. Subsequent chunk migrations, splits, and merges aren’t reproduced on the target.
- The primary shard assignment is not preserved. The target cluster can use a different primary shard.
- Zone configuration is not replicated. See [Zones for sharded data](https://www.mongodb.com/docs/manual/core/zone-sharding/) .
- Don’t reshard a collection during an active synchronization.   Running `reshardCollection`, `unshardCollection`, or `refineCollectionShardKey` on a collection included in an active synchronization puts PCSM into a **failure state**. Complete or stop the synchronization first.
- Replica set to sharded cluster migrations do not apply a shard key. PCSM can copy data from a replica set source to a sharded cluster target, but the migrated collections remain unsharded. If you need sharded collections on the target, apply the required shard key separately.

## Data types

- Queryable encryption is not supported
- Users and roles are not synchronized
- Timeseries collections are not supported
- `system.*` collections are not replicated
- [Clustered collections](https://www.mongodb.com/docs/manual/core/clustered-collections/) with indexes that have the `expireAfterSeconds` field defined are not supported because the change stream does not provide a Time-to-Live (TTL) value for the index
- Capped collections created or converted as the result of `cloneCollectionAsCapped` and `convertToCapped` commands are not supported. These operations don’t change the event and are not captured by the change streams.
- [Percona Memory Engine](https://docs.percona.com/percona-server-for-mongodb/8.0/inmemory.html) is not supported
- Persistent Query Settings (added in MongoDB 8) are not supported
- Documents that have [field names with periods and dollar signs](https://www.mongodb.com/docs/manual/core/dot-dollar-considerations/) are not supported

## MongoDB Atlas

Atlas M0 and Flex clusters do not support the `appendOplogNote` command. Therefore, Atlas M0 and Flex clusters are not supported as PCSM sources.

PCSM uses `appendOplogNote` on the source cluster to:

- establish a safe timestamp before the initial data clone
- advance the source change-stream frontier when the source is idle

To use any of these Atlas clusters as a PCSM source, upgrade the cluster to a dedicated tier, such as M10 or higher. See the MongoDB Atlas documentation for [modifying a cluster](https://www.mongodb.com/docs/atlas/scale-cluster/) for current upgrade procedures and limitations.

## Finalization after source loss

After the source cluster becomes unavailable, finalization cannot guarantee that the target contains all source data. It can succeed even when the target is behind the source, including when replication was paused before the outage. PCSM cannot verify that the target was caught up at the time of source loss.

For prerequisites and checks, see [Finalize after losing the source cluster](https://docs.percona.com/percona-clustersync-for-mongodb/1.3.0/install/usage.md#finalize-after-losing-the-source-cluster).

## Collection renames during the initial clone

If applications [rename collections](https://www.mongodb.com/docs/manual/reference/command/renameCollection/) on the source while the initial clone is running, the target can end up with stale collections:

- A copy of a collection can stay on the target under its old name.
- A later rename that reuses that old name can overwrite the copy.
- A collection that a rename with `dropTarget` replaced on the source can stay on the target.

This applies to every [collision resolution](https://docs.percona.com/percona-clustersync-for-mongodb/1.3.0/install/usage.md#choose-a-collision-resolution). If collections were renamed during the clone, compare the collection names on the source and target before the cutover.

## Other

The following limitations apply:

- You cannot resume the clone phase after it fails. Resolve the issue and start a new synchronization run from the beginning. The data that the failed clone copied stays on the target, so [choose a collision resolution](https://docs.percona.com/percona-clustersync-for-mongodb/1.3.0/install/usage.md#choose-a-collision-resolution) for the new run or clean up the target first.
- Starting with version 1.2.0, schema changes such as a create, drop, rename, or index build take longer to replicate, because PCSM saves a checkpoint before and after each one. Expect slower replication for workloads with frequent `$out`, index builds, or collection creation.
- Arbitrary database upgrades during a sync are not supported. For supported staged upgrades from lower to higher MongoDB major versions, follow the cross-version replication procedure.
- Reverse synchronization, from the target cluster back to the source, is not supported.
- External authentication through Kerberos, LDAP, and AWS IAM is not supported.
