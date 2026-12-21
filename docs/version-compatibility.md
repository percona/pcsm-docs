# Cross-version replication

{{pcsm.full_name}} (PCSM) supports replication only for the MongoDB binary major-version combinations listed in the compatibility matrix below. The matrix covers binary versions; PCSM also checks the feature compatibility version (FCV) on both clusters when it starts. A supported binary-version pair must also meet the FCV requirements in the [FCV section](#feature-compatibility-version-fcv).

At startup, PCSM rejects a binary-version downgrade, where the source major version is higher than the target's. It also rejects startup when the source FCV is higher than the target FCV, or when either cluster is changing its FCV.

## Supported scenarios

The table lists the supported source and target versions. Both clusters must meet the [minimum MongoDB versions](deployment.md). The target can run the same major version as the source or a higher one marked as supported in the table.

## Version compatibility matrix

| Source version | Target version | Supported | Notes |
|----------------|----------------|-----------|-------|
| 6.0.x | 6.0.x | **Yes** | The minimum supported version is 6.0.17 |
| 6.0.x | 7.0.x | **Yes** | — |
| 6.0.x | 8.0.x | **Yes** | — |
| 7.0.x | 7.0.x | **Yes** | — |
| 7.0.x | 8.0.x | **Yes** | — |
| 8.0.x | 8.0.x | **Yes** | — |
| 8.0.x | 7.0.x | **No** | Downgrade replication is not supported. |
| 7.0.x | 6.0.x | **No** | Downgrade replication is not supported. |
| Any higher major version | Any lower major version | **No** | Downgrade paths are not supported. |

Use only the version combinations listed as supported in the table above. Unsupported binary-version combinations may start successfully, but they are not tested or officially supported.

## Feature compatibility version (FCV)

{{pcsm.short}} checks the FCV of both deployments when each process starts. The account that {{pcsm.short}} uses on each deployment needs the privilege for that deployment’s topology:

| Deployment | Required FCV read privilege | Built-in roles that grant this privilege |
|------------|-----------------------------|------------------------------------------|
| Replica set | `getParameter` action on the cluster resource | `clusterMonitor`, `backup`, `restore`, `clusterAdmin`, `root` |
| Sharded cluster through `mongos` | `find` on `admin.system.version` | `backup`, `restore`, `userAdminAnyDatabase`, `root` |

These privileges apply to the FCV check. The account still needs the permissions for replication. `clusterMonitor` alone does not grant the required `find` privilege on a sharded cluster.

{{pcsm.short}} cannot start if an FCV is unreadable, missing, or invalid. An FCV read error identifies the deployment as `source FCV` or `target FCV`. If the error reports an authorization failure, verify the account’s privilege on that deployment before you restart {{pcsm.short}}.

To check FCV on a self-managed deployment:

- **Replica set:** Connect to the primary and run `db.adminCommand({ getParameter: 1, featureCompatibilityVersion: 1 })`.

- **Sharded cluster:** Connect to `mongos` and run `db.getSiblingDB("admin").getCollection("system.version").findOne({ _id: "featureCompatibilityVersion" })`.

Use the collection query with every `mongos` version. The `getParameter` command through `mongos` does not reliably report the cluster FCV.

To change the FCV, see [setFeatureCompatibilityVersion :octicons-link-external-16:](https://www.mongodb.com/docs/manual/reference/command/setFeatureCompatibilityVersion/){:target="_blank"} in the MongoDB documentation.

- The source FCV must be equal to or lower than the target FCV. For example, both deployments can run MongoDB 8.0 binaries without both deployments having FCV 8.0. With source FCV 8.0 and target FCV 7.0, {{pcsm.short}} rejects startup with this error:

    ```text
    source FCV 8.0 is higher than target FCV 7.0; replication is not supported
    ```

    Raise the target FCV to at least the source FCV before you restart {{pcsm.short}}.

- When the FCV check passes, {{pcsm.short}} logs both values. Equal FCVs do not trigger an FCV warning. If the source FCV is lower, {{pcsm.short}} warns that the opposite direction fails the FCV check. Swapping the clusters requires a new synchronization. For that run, the original target's FCV must be no higher than the original source's, and the swapped deployment and binary-version combination must also be supported.

- {{pcsm.short}} rejects startup during an FCV upgrade or downgrade on either deployment. The error identifies the affected deployment. The error reports the FCV and any transition values. Complete the FCV change before you start {{pcsm.short}}. If `setFeatureCompatibilityVersion` fails, resolve the MongoDB error. Rerun the command before you start {{pcsm.short}}.

- PCSM compares FCV values numerically. For example, FCV 8.10 is higher than FCV 8.2.

{{pcsm.short}} checks FCV only at process startup. {{pcsm.short}} does not recheck running processes. Promotion of a standby does not trigger another check. A process cannot restart if the source FCV exceeds the target FCV. Complete the target FCV increase before you raise the source FCV.

## Limitations

For a full list of constraints that apply to this feature, see the [limitations](./limitations.md#cross-version-replication) section.
