> For the complete documentation index, see [llms.txt](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/llms.txt).

# High availability during replication

Version added: 1.0.0

Percona ClusterSync for MongoDB (PCSM) supports active-standby high availability during replication. Run two or more instances against the same source and target, and one of them takes charge while the rest wait. If the active instance becomes unavailable, another takes over and resumes replication from the last checkpoint.

High availability is always enabled and requires no configuration. A single instance runs without failover. To get failover, start a second instance with the same source and target.

Important

High availability applies to the **replication phase after the initial clone completes**.

The initial clone is not resumable. If the active PCSM instance fails during the clone, a standby becomes active, but the interrupted clone cannot continue. Start a new synchronization run to clone the data again.

## How high availability works

The instances coordinate through a lease stored on the target cluster, so the MongoDB deployment you already have is the only coordinator involved. Exactly one instance holds the lease at a time. That instance is `ACTIVE` and runs replication.

PCSM uses the following mechanisms to ensure safe failover and track instance membership:

### Lease election

PCSM uses a lease to ensure that only one instance is ACTIVE at a time. Lease acquisition and renewal use atomic single-document operations. If several standby instances try to acquire an expired lease, only one can become active.

PCSM evaluates lease expiration using the target MongoDB server clock. Differences between the clocks on PCSM hosts therefore do not affect the election.

For more information about atomic single-document operations, see [Atomicity and Transactions](https://www.mongodb.com/docs/manual/core/write-operations-atomicity/) in the MongoDB documentation.

PCSM stores the lease as a single document in the `percona_clustersync_mongodb.lease` collection. For example:

```sh
{ "_id": "lease", 
  "group": "default", 
  "term": 7, 
  "instanceId": "b3f1c2a4-9d7e-4c11-8a2f-1e6b0d5c9a77",         
  "electionDate": { "$date": "2026-07-17T09:14:02.190Z" }, 
  "expiresAt": { "$date": "2026-07-17T09:20:41.882Z" } 
}
```

The document identifies the active instance and records the current lease term, election time, and expiration time.

### Term fencing

Each lease has a `term` value that increases whenever a new `ACTIVE` instance is elected. PCSM includes this value in every checkpoint written by the active instance.

If a previous active instance resumes after losing its lease, its checkpoint writes contain an outdated term and are rejected. The instance then switches to `STANDBY`, which prevents it from overwriting the current replication state.

### Checkpoint recovery

When a standby becomes `ACTIVE`, PCSM resumes replication from the last persisted checkpoint. Failover uses the existing recovery mechanism and happens automatically.

Starting with version 1.1.0, HA takeover also keeps the target write concern selected for the run. HA state and checkpoints always use `majority`. However, if you choose a lower write concern for data writes, acknowledged data can roll back after a target primary failover. Read [Configure target write concern](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/install/usage.md#configure-target-write-concern) before you choose a lower value.

Starting with version 1.2.0, HA takeover also keeps the [collision resolution](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/install/usage.md#choose-a-collision-resolution) selected for the run. The active instance reports it in `/status`.

The default timings are:

| **Setting**                          | **Value**                                                                           |
| ------------------------------------ | ----------------------------------------------------------------------------------- |
| Lease TTL                            | 10 seconds; [configurable starting with version 1.1.0](#configure-the-ha-lease-ttl) |
| Lease renewal by the active instance | Every 3 seconds                                                                     |
| Heartbeat interval                   | Every 3 seconds                                                                     |
| Stale member threshold               | 3 missed heartbeats                                                                 |

If the active instance stops unexpectedly, a standby can take over after the lease expires and continue replication from the latest checkpoint.

Version added: 1.2.0

After a restart or HA failover, PCSM restores the run’s clone and replication tuning, bulk write mode, and any pending [`pauseOnInitialSync`](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/install/usage.md#pause-automatically-after-initial-sync) request. Startup flags and environment variables on the recovering instance don’t override these saved settings, so they stay fixed for the run. To change them, you have to abandon the run: stop all PCSM instances, [reset PCSM state](#reset-ha-state), restart PCSM, and start a new run with the settings you want. The new run clones the data again from scratch. The reset doesn’t remove the data the earlier run copied, and a new run fails if a target database it clones into already exists. Drop those databases before you start the new run, or start it with a namespace collision resolution that drops them. `pcsm start` still returns success when the run fails this way, so check `pcsm status`.

Settings that PCSM tunes automatically stay automatic. For example, if the replication worker count is automatic, PCSM recalculates it from the CPU count of the recovering instance. To keep performance consistent, run all PCSM instances on hosts with the same specifications. See [Set up high availability](#set-up-high-availability).

### Instance membership

Each PCSM instance records its identity and liveness information in the `percona_clustersync_mongodb.members` collection on the target cluster. The instance refreshes this information with each heartbeat.

For example:

```sh
{
  "_id": "b3f1c2a4-9d7e-4c11-8a2f-1e6b0d5c9a77",
  "group": "default",
  "host": "pcsm0",
  "port": 2242,
  "role": "ACTIVE",
  "term": 7,
  "pcsmVersion": "1.0.0",
  "startedAt": { "$date": "2026-07-17T09:14:02.113Z" },
  "lastHeartbeat": { "$date": "2026-07-17T09:20:31.882Z" }
}
```

A member that does not send a heartbeat within the stale-member threshold is removed from the current group view.

## Set up high availability

Run at least two PCSM instances on separate hosts, containers, or pods. Configure every instance with the same source and target clusters.

For example, run the following command on each host:

```bash
pcsm \
    --source "<source-mongodb-uri>" \
    --target "<target-mongodb-uri>"
```

Note

Run all PCSM instances on hosts with the same specifications, including CPU count. This keeps automatic tuning consistent after a failover.

No additional HA option is required.

If you run multiple PCSM instances on the same host, configure a different `--port` for each instance. For protection against a host failure, run the instances on separate hosts or pods.

See [Start PCSM](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/install/start-pcsm.md) for startup options and [Percona ClusterSync for MongoDB startup configuration](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/install/parameters.md) for the available parameters.

### Identify the HA group

You can use `--group-name` or the `PCSM_GROUP_NAME` environment variable to assign a name that identifies the HA deployment in member information, API responses, metrics, and logs.

For example:

```sh
pcsm \
    --source "<source-mongodb-uri>" \
    --target "<target-mongodb-uri>" \
    --group-name migration-1
```

The default group name is `default`.

Important

In PCSM 1.0.0, the group name is used for identification and observability. It does not isolate HA coordination between different groups that use the same target cluster.

Do not rely on different group names to create independent HA deployments against the same target.

### Configure the HA lease TTL

Version added: 1.1.0

The lease time to live (TTL) controls how long the active PCSM instance keeps its lease when it can’t renew it. Once the TTL runs out, that instance stops being active. This applies whether you run a single instance or several instances in HA mode.

The default TTL is 10 seconds, which keeps failover fast. But a target outage can last longer than that, for example during a slow primary election. When it does, the active instance loses its lease. Replication restarts from the last checkpoint. If the initial clone was in progress, it fails and you must start it again.

A longer TTL helps PCSM survive short outages. However, if the active instance fails, failover takes longer.

#### Set the TTL

Set the TTL when you start the PCSM server. You can use a command-line option or an environment variable. The `pcsm start` command and the `/start` request do not accept this setting.

**Command-line option**

```bash
$ pcsm \
    --source "<source-mongodb-uri>" \
    --target "<target-mongodb-uri>" \
    --ha-lease-ttl=60s
```

**Environment variable**

```bash
$ export PCSM_HA_LEASE_TTL=60s
$ pcsm \
    --source "<source-mongodb-uri>" \
    --target "<target-mongodb-uri>"
```

Both examples set the TTL to one minute. If you set both, the command-line option takes precedence.

Use the same value on every instance. Mismatched values won’t cause conflicts, but a standby always waits for the expiry set by the active instance. So failover timing depends on whichever instance is active.

| Setting     | Value                                                          |
| ----------- | -------------------------------------------------------------- |
| Default     | `10s`                                                          |
| Minimum TTL | `10s`. PCSM won’t start if you set a nonzero value below this. |
| Maximum     | No upper limit                                                 |
| `0`         | Use the default                                                |
| Format      | `10s`, `60s`, `1m`                                             |

To confirm which value PCSM is using, check the startup log. For the examples above, you’ll see:

```text
Config: HALeaseTTL: 1m0s
```

#### Outage tolerance and failover timing

Choose a TTL based on how long a target outage you want to tolerate and how much failover delay you can accept.

| Scenario                   | Effect of a longer TTL                                                                                                                                       |
| -------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Brief target outage        | The active instance is less likely to lose its lease. Replication keeps running, and an initial clone in progress can finish without a new `/start` request. |
| The active instance fails  | A standby can’t take over until the failed instance’s lease expires, so failover takes longer.                                                               |
| A single instance restarts | The restarted instance may wait up to the full TTL for its previous lease to expire before it becomes active.                                                |

Note

A longer TTL does not guarantee that replication continues through an outage of that length. A failed checkpoint write has the same effect as losing the lease, and the TTL does not change when that happens:

- If the target has no primary, for example during an election or a network partition, the checkpoint write fails after the 30-second server selection timeout, which you can’t change. Replication restarts from the last checkpoint about 30 to 45 seconds into the outage, however long the TTL is.
- If the primary stays writable but majority acknowledgements are delayed, the checkpoint write waits up to the MongoDB operation timeout (`--mongodb-operation-timeout`, default `5m`). In this case a longer TTL does extend how long PCSM tolerates the outage.

The initial clone is not resumable. If it is interrupted, [start a new synchronization run](#failover-during-the-initial-clone).

See [Startup configuration](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/install/parameters.md) for the complete list of server options and environment variables.

## Failover during the initial clone

High availability applies to the replication phase after the initial clone completes. The initial clone is not resumable because PCSM does not persist progress for individual collections.

If the `ACTIVE` instance becomes unavailable during the initial clone, a standby is promoted. During recovery, the new `ACTIVE` detects that the clone was interrupted and stops the synchronization. PCSM reports the reason in the logs and through the /status endpoint:

```sh
initial clone interrupted by failover and is not resumable; start a new run to re-clone from scratch
```

Important

To recover, start a new synchronization run on the `ACTIVE` instance. PCSM starts the initial clone again from the beginning. Automatic recovery from the last checkpoint becomes available after the initial clone completes and PCSM enters the replication phase.

The interrupted clone leaves its data on the target. With the default `failDbs` resolution, the new run fails when it finds those databases. Clean up the target first, or start with `dropDbs` or `dropColls`. See [Choose a collision resolution](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/install/usage.md#choose-a-collision-resolution).

See the [PCSM HTTP API](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/api.md) for information about the `/status` endpoint and [Start the replication](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/install/usage.md#start-the-replication) for information about starting a new synchronization run.

## Operate an HA deployment

During normal operation, you need to know which PCSM instance is active, send replication commands to that instance, and monitor all members of the deployment. PCSM exposes the information you need through its API and `/metrics` endpoint.

### Check the active instance

Use the `percona_clustersync_mongodb_ha_active` metric to check the role of a PCSM instance:

```bash
curl -sS http://localhost:2242/metrics | grep percona_clustersync_mongodb_ha_active
```

A value of `1` identifies the active instance. A value of `0` identifies a standby.

When PCSM sees more than one live member, API responses can also include the `me`, `role`, and `group` fields. These fields identify the instance that handled the request and list the live PCSM instances and their current roles.

For example, an operational request sent to a standby returns HTTP `409` with `error: "not_active"`:

```json
{
  "ok": false,
  "error": "not_active",
  "message": "This instance is STANDBY. Active is running on pcsm0:2242.",
  "me": {
    "instanceId": "<instance-id>"
  },
  "role": "STANDBY",
  "group": {
    "term": 0,
    "members": [
      {
        "instanceId": "<instance-id>",
        "host": "pcsm0",
        "port": 2242,
        "role": "ACTIVE"
      },
      {
        "instanceId": "<instance-id>",
        "host": "pcsm1",
        "port": 2243,
        "role": "STANDBY"
      }
    ]
  }
}
```

The response shows which instance handled the request and identifies the current active member.

Important

The `me`, `role`, and `group` fields are included only when the instance observes more than one live member. Applications that consume the PCSM API must therefore treat these fields as optional. The `message` field is always present in a `not_active` response and includes the `host:port` of the active instance when the responding instance knows it.

A single PCSM instance returns API responses without these fields.

See the [PCSM HTTP API](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/api.md) for endpoint details.

### Send operational commands to the active instance

Replication commands must be sent to the active PCSM instance.

The following endpoints return HTTP `409` with `error: "not_active"` when called on a standby:

- `/status`
- `/start`
- `/pause`
- `/resume`
- `/finalize`

When group information is available, the 409 response includes the member list so you can locate the active instance.

See [PCSM commands](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/pcsm-commands.md) for information about managing a synchronization run.

## Configure health probes

Use `/metrics` for liveness and readiness probes in an HA deployment. This endpoint is available regardless of whether an instance is active or standby.

Do not use `/status` for a readiness probe. A healthy standby returns HTTP `409` from this endpoint because replication status is available only from the active instance.

Warning

A healthy standby returns HTTP `409` from this endpoint because replication status is available only from the active instance. A probe pointed there marks every standby unhealthy. For Kubernetes deployments, see [Configure Liveness, Readiness and Startup Probes](https://kubernetes.io/docs/tasks/configure-pod-container/configure-liveness-readiness-startup-probes/) .

## High availability metrics

PCSM exposes the following HA metrics through `/metrics`:

| Metric                                                  | Description                                                                                                             |
| ------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------- |
| `percona_clustersync_mongodb_ha_active`                 | Shows the current role. `1` means ACTIVE and `0` means STANDBY.                                                         |
| `percona_clustersync_mongodb_ha_term`                   | Shows the HA lease term that this instance advertises.                                                                  |
| `percona_clustersync_mongodb_ha_role_transitions_total` | Counts role changes for the PCSM instance.                                                                              |
| `percona_clustersync_mongodb_ha_info`                   | Reports instance information. The metric has a constant value of `1` and includes the `instance_id` and `group` labels. |

You can use these metrics to identify the active instance, detect role changes, and monitor failover behavior.

## Reset HA state

The `pcsm reset` command clears all stored PCSM state on the target cluster: the HA lease, the member document of each instance, and the replication checkpoints.

Warning

Stop all PCSM server instances that use the target cluster before running this command. Do not reset HA state while PCSM is running.

```bash
pcsm reset --target "<target-mongodb-uri>"
```

Use this command only when you need to clear stored PCSM state.

## Upgrade PCSM

Follow the [PCSM upgrade procedure](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/upgrade.md#upgrade-pcsm) to stop all instances, reset the stored state, and start the upgraded instances. Checkpoint recovery requires the PCSM version that wrote the checkpoint.

## Next steps

- [Use the PCSM HTTP API](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/api.md)
- [Manage synchronization with PCSM commands](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/pcsm-commands.md)
- [Set up observability with Percona Monitoring and Management](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/pmm-setup.md)
