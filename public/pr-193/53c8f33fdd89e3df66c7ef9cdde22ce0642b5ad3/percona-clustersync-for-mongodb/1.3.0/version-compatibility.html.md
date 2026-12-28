> For the complete documentation index, see [llms.txt](https://docs.percona.com/percona-clustersync-for-mongodb/1.3.0/llms.txt).

# Cross-version replication

Percona ClusterSync for MongoDB (PCSM) supports replication only for the MongoDB binary major-version combinations listed in the compatibility matrix below. The matrix covers binary versions; PCSM also checks the feature compatibility version (FCV) on both clusters when it starts. A supported binary-version pair must also meet the FCV requirements in the [FCV section](#feature-compatibility-version-fcv).

At startup, PCSM rejects a binary-version downgrade, where the source major version is higher than the target’s. It also rejects startup when the source FCV is higher than the target FCV, or when either cluster is changing its FCV.

## Supported scenarios

The table lists the supported source and target versions. Both clusters must meet the [minimum MongoDB versions](https://docs.percona.com/percona-clustersync-for-mongodb/1.3.0/deployment.md). The target can run the same major version as the source or a higher one marked as supported in the table.

## Version compatibility matrix

| Source version           | Target version          | Supported | Notes                                   |
| ------------------------ | ----------------------- | --------- | --------------------------------------- |
| 6.0.x                    | 6.0.x                   | **Yes**   | The minimum supported version is 6.0.17 |
| 6.0.x                    | 7.0.x                   | **Yes**   | —                                       |
| 6.0.x                    | 8.0.x                   | **Yes**   | —                                       |
| 7.0.x                    | 7.0.x                   | **Yes**   | —                                       |
| 7.0.x                    | 8.0.x                   | **Yes**   | —                                       |
| 8.0.x                    | 8.0.x                   | **Yes**   | —                                       |
| 8.0.x                    | 7.0.x                   | **No**    | Downgrade replication is not supported. |
| 7.0.x                    | 6.0.x                   | **No**    | Downgrade replication is not supported. |
| Any higher major version | Any lower major version | **No**    | Downgrade paths are not supported.      |

Use only the version combinations listed as supported in the table above. Unsupported binary-version combinations may start successfully, but they are not tested or officially supported.

## Feature compatibility version (FCV)

Version added: 1.2.0

PCSM checks the FCV of both clusters when each PCSM process starts. To check FCV on a self-managed deployment:

- **Replica set:** Connect to the primary and run `db.adminCommand({ getParameter: 1, featureCompatibilityVersion: 1 })`.
- **Sharded cluster:** Connect to `mongos` and run `db.getSiblingDB("admin").getCollection("system.version").findOne({ _id: "featureCompatibilityVersion" })`.

To change the FCV, see [setFeatureCompatibilityVersion](https://www.mongodb.com/docs/manual/reference/command/setFeatureCompatibilityVersion/) in the MongoDB documentation.

- The source FCV must be equal to or lower than the target FCV. If the source FCV is higher, PCSM rejects startup with an error such as `source FCV 8.0 is higher than target FCV 7.0; replication is not supported`.
- If the source FCV is lower than the target FCV, the FCV check passes and PCSM logs a warning. Swapping the clusters requires a new synchronization. For that run, the original target’s FCV must be no higher than the original source’s, and the swapped deployment and binary-version combination must also be supported.
- PCSM rejects startup while either cluster is upgrading or downgrading its FCV. Complete the FCV change before starting PCSM. If the FCV change failed, resolve the MongoDB error and rerun `setFeatureCompatibilityVersion`.
- PCSM compares FCV values numerically. For example, FCV 8.10 is higher than FCV 8.2.

PCSM checks FCV only when a process starts. It does not recheck running processes or repeat the check when an HA standby is promoted. If a PCSM process restarts while the source FCV is higher than the target FCV, it cannot start until the target FCV catches up.

## Limitations

For a full list of constraints that apply to this feature, see the [limitations](https://docs.percona.com/percona-clustersync-for-mongodb/1.3.0/limitations.md#cross-version-replication) section.
