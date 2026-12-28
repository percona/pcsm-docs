> For the complete documentation index, see [llms.txt](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/llms.txt).

# Percona ClusterSync for MongoDB HTTP API documentation

## Quick start guide

To get started with Percona ClusterSync for MongoDB API:

1. Ensure the service is running on `http://localhost:2242`
1. Use the `/start` endpoint to begin replication
1. Monitor progress using the `/status` endpoint
1. Use `/pause` and `/resume` to control the replication process
1. Call `/finalize` when replication is complete

## Authentication

Currently, the API does not require authentication. However, it’s recommended to run the service behind a reverse proxy with proper authentication in production environments.

## API endpoints

### POST /start

Starts the replication process.

#### Request

| Parameter                   | Type     | Required | Description                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| --------------------------- | -------- | -------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `pauseOnInitialSync`        | boolean  | No       | Set to `true` to pause replication automatically when initial sync completes. Default: `false`. Starting with version 1.2.0, PCSM keeps a pending pause after a restart or HA failover. See [Pause automatically after initial sync](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/install/usage.md#pause-automatically-after-initial-sync).                                                                                                                                                                                                     |
| `includeNamespaces`         | string[] | No       | List of namespaces to include in replication (for example, [“db.\*”, “db.collection”])                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| `excludeNamespaces`         | string[] | No       | List of namespaces to exclude from replication                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| `nsCollisionResolution`     | string   | No       | Sets what PCSM does when a target database or collection that the run needs to write to already exists. Use `failDbs` (default), `failColls`, `dropDbs`, or `dropColls`. Values are case-sensitive. The `/resume` endpoint ignores this field. Available starting with version 1.2.0. See [Choose a collision resolution](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/install/usage.md#choose-a-collision-resolution).                                                                                                                         |
| `namespaceMapping`          | object   | No       | Maps source database names to target database names, as a JSON object with string values. For example, `{"dbA": "dbB"}`. Collection names stay the same. Available starting with version 1.2.0. See [Namespace mapping](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/namespace-mapping.md).                                                                                                                                                                                                                                                     |
| `cloneSkipPresplit`         | boolean  | No       | Set to `true` to skip pre-splitting collections on the sharded target. PCSM still shards each collection with the source shard key. If you omit this field, PCSM uses the value from its startup configuration, which defaults to `false`. Available starting with version 1.1.0. See [Skip pre-splitting](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/sharding.md#skip-pre-splitting).                                                                                                                                                        |
| `targetWriteConcern`        | string   | No       | The write concern for data writes on the target during the initial clone and replication. Set it to `"majority"` or a positive integer from `"1"` to `"2147483647"`, passed as a string. PCSM rejects `"0"` and custom named write concerns. If you omit this field, PCSM uses `"majority"`. The `/resume` endpoint ignores this field. Available starting with version 1.1.0. See [Configure target write concern](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/install/usage.md#configure-target-write-concern) for usage and rollback risks. |
| `replNumWorkers`            | int      | No       | Controls how many concurrent replication worker goroutines PCSM uses to apply DML (insert/update/replace/delete) events to the target cluster.                                                                                                                                                                                                                                                                                                                                                                                                                    |
| `replChangeStreamBatchSize` | int      | No       | Sets the maximum number of change stream events PCSM will request and read from MongoDB per batch while streaming changes from the source cluster.                                                                                                                                                                                                                                                                                                                                                                                                                |
| `replEventQueueSize`        | int      | No       | Controls the size of the internal event queue used by the replication subsystem.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| `replWorkerQueueSize`       | int      | No       | Defines the maximum number of replication events that each replication worker thread can queue before processing.                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| `replBulkOpsSize`           | int      | No       | Defines the maximum number of operations that can be grouped together into a single bulk apply batch during replication.                                                                                                                                                                                                                                                                                                                                                                                                                                          |
| `cloneSegmentSize`          | string   | No       | Defines the byte size of each clone segment processed during the initial clone phase. Specify either a plain integer number of bytes (for example, `1048576`) or a human-readable size string accepted by the server, for example `500MB` or `1GiB`.                                                                                                                                                                                                                                                                                                              |

Examples:

```bash
curl -X POST http://localhost:2242/start -d '{
    "includeNamespaces": ["dbName.*", "anotherDB.collName1", "anotherDB.collName2"],
    "excludeNamespaces": ["dbName.collName"],
    "nsCollisionResolution": "failColls",
    "replWorkerFlushInterval": "1s",
    "replWorkerBulkQueueSize": 3
}'
```

```bash
curl -X POST "http://localhost:2242/start" \
  -H "Content-Type: application/json" \
  --data '{
    "replChangeStreamBatchSize": 10000,
    "replEventQueueSize": 5000,
    "replWorkerQueueSize": 5000,
    "replBulkOpsSize": 5000
  }'
```

#### Response

- `ok`: Boolean indicating if the operation was successful.
- `error` (optional): Error message if the operation failed.
- A successful response means that PCSM accepted the run. The collision checks come later, as the initial clone begins, so check [`/status`](#get-status) for the run state and any error.
- In HA deployments, this endpoint returns HTTP `409` with `error: "not_active"` when the request reaches a standby instance. See [HA responses](#ha-responses) for the optional `me`, `role`, and `group` fields that can also appear in this response.

Example:

```json
{ "ok": true }
```

### POST /finalize

Finalizes the replication process.

#### Request

Example:

```bash
curl -X POST http://localhost:2242/finalize
```

#### Response

- `ok`: Boolean indicating if the operation was successful.
- `error` (optional): Error message if the operation failed.
- In HA deployments, this endpoint returns HTTP `409` with `error: "not_active"` when the request reaches a standby instance. See [HA responses](#ha-responses) for the optional `me`, `role`, and `group` fields that can also appear in this response.

Example:

```json
{ "ok": true }
```

### POST /pause

Pauses the replication process.

#### Request

Example:

```bash
curl -X POST http://localhost:2242/pause
```

#### Response

- `ok`: Boolean indicating if the operation was successful.
- `error` (optional): Error message if the operation failed.
- In HA deployments, this endpoint returns HTTP `409` with `error: "not_active"` when the request reaches a standby instance. See [HA responses](#ha-responses) for the optional `me`, `role`, and `group` fields that can also appear in this response.

Example:

```json
{ "ok": true }
```

### POST /resume

Resumes the replication process.

#### Request

Example:

```bash
curl -X POST http://localhost:2242/resume
```

Resume from failure:

```bash
curl -X POST http://localhost:2242/resume -d '{
  "fromFailure": true
}'
```

#### Response

- `ok`: Boolean indicating if the operation was successful.
- `error` (optional): Error message if the operation failed.
- In HA deployments, this endpoint returns HTTP `409` with `error: "not_active"` when the request reaches a standby instance. See [HA responses](#ha-responses) for the optional `me`, `role`, and `group` fields that can also appear in this response.

Example:

```json
{ "ok": true }
```

### GET /status

The /status endpoint provides the current state of the Percona ClusterSync for MongoDB replication process, including its progress, lag, and event processing details.

#### Request

Example:

```bash
curl -X GET http://localhost:2242/status
```

#### Response

The following are response fields:

| Field                                                | Type      | Description                                                                                                                                                                                                                                                            |
| ---------------------------------------------------- | --------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `ok`                                                 | boolean   | Operation success status                                                                                                                                                                                                                                               |
| `state`                                              | string    | Current replication state                                                                                                                                                                                                                                              |
| `nsCollisionResolution`                              | string    | Available starting with version 1.2.0. The collision resolution that the run uses. Present only when a run exists. See [Choose a collision resolution](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/install/usage.md#choose-a-collision-resolution). |
| `pauseOnInitialSync`                                 | boolean   | Available starting with version 1.2.0. `true` means the automatic pause after initial sync is still pending. The field is omitted if you didn’t request an automatic pause, or once PCSM accepts the pause. Use `state` to check whether replication is `paused`.      |
| `info`                                               | string    | Additional information about the current state                                                                                                                                                                                                                         |
| `error`                                              | string    | (optional): The error message if the operation failed.                                                                                                                                                                                                                 |
| `lagTimeSeconds`                                     | number    | Current lag time in logical seconds between source and target clusters.                                                                                                                                                                                                |
| `eventsRead`                                         | number    | Total number of events read from the source                                                                                                                                                                                                                            |
| `eventsApplied`                                      | number    | Total number of events applied to the target                                                                                                                                                                                                                           |
| `namespaceMapping`                                   | object    | Available starting with version 1.2.0. Source-to-target database mapping for the run. PCSM omits this field if the run has no mapping.                                                                                                                                 |
| `lastReplicatedOpTime.ts`                            | string    | The timestamp of the last replicated operation time.                                                                                                                                                                                                                   |
| `lastReplicatedOpTime.isoDate`                       | date.Time | The human-readable representation of the last replicated operation time.                                                                                                                                                                                               |
| `initialSync.completed`                              | boolean   | Initial sync completion status                                                                                                                                                                                                                                         |
| `initialSync.lagTime`                                | number    | The lag time in logical seconds until the initial sync completed                                                                                                                                                                                                       |
| `initialSync.cloneCompleted`                         | boolean   | Clone process completion status                                                                                                                                                                                                                                        |
| `initialSync.estimatedCloneSizeBytes`                | number    | Estimated total size to clone (bytes)                                                                                                                                                                                                                                  |
| `initialSync.clonedSizeBytes`                        | number    | Current cloned size (bytes)                                                                                                                                                                                                                                            |
| `finalization.completed`                             | boolean   | Finalization completion status                                                                                                                                                                                                                                         |
| `finalization.startedAt`                             | string    | RFC3339 timestamp when finalization started (omitted when status restored from a recovered checkpoint)                                                                                                                                                                 |
| `finalization.completedAt`                           | string    | RFC3339 timestamp when finalization completed (omitted while finalization in progress)                                                                                                                                                                                 |
| `finalization.unsuccessfulIndexes`                   | array     | List of indexes that were not finalized successfully (omitted when empty)                                                                                                                                                                                              |
| `finalization.unsuccessfulIndexes[].namespace`       | string    | Source namespace in `database.collection` format.                                                                                                                                                                                                                      |
| `finalization.unsuccessfulIndexes[].targetNamespace` | string    | Available starting with version 1.2.0. Target namespace in `database.collection` format. PCSM includes this field when it differs from `namespace`.                                                                                                                    |
| `finalization.unsuccessfulIndexes[].indexName`       | string    | Index name                                                                                                                                                                                                                                                             |
| `finalization.unsuccessfulIndexes[].keys`            | object    | Index key specification                                                                                                                                                                                                                                                |
| `finalization.unsuccessfulIndexes[].type`            | string    | Machine-readable failure category (`failed`, `incomplete`, `inconsistent`)                                                                                                                                                                                             |
| `finalization.unsuccessfulIndexes[].reason`          | string    | Human-readable reason why finalization failed for this index                                                                                                                                                                                                           |

In HA deployments, this endpoint returns HTTP `409` with `error: "not_active"` when the request reaches a standby instance. See [HA responses](#ha-responses) for the optional `me`, `role`, and `group` fields that can also appear in this response.

Example:

```json
{
  "ok": true,
  "state": "finalized",
  "info": "Finalized",
  "nsCollisionResolution": "failDbs",
  "lagTimeSeconds": 0,
  "eventsRead": 0,
  "eventsApplied": 0,
  "lastReplicatedOpTime": {
    "ts": "1779199363.1",
    "isoDate": "2026-05-19T14:02:43Z"
  },
  "initialSync": {
    "estimatedCloneSizeBytes": 328116,
    "clonedSizeBytes": 328116,
    "completed": true,
    "cloneCompleted": true
  },
  "finalization": {
    "completed": true,
    "startedAt": "2026-05-07T10:30:00Z",
    "completedAt": "2026-05-07T10:30:42Z",
    "unsuccessfulIndexes": [
      {
        "namespace": "mydb.users",
        "indexName": "email_unique_idx",
        "type": "failed",
        "reason": "recreate index mydb.users.email_unique_idx: duplicate key error",
        "keys": {
          "email": 1
        }
      }
    ]
  }
}
```

### HA responses

The `/status`, `/start`, `/pause`, `/resume`, and `/finalize` endpoints can return the following HA fields. The `message` field is present in every `not_active` response. The other fields are optional and are included only when PCSM observes more than one live member:

| Field                        | Type   | Description                                                                                                                                     |
| ---------------------------- | ------ | ----------------------------------------------------------------------------------------------------------------------------------------------- |
| `me.instanceId`              | string | Identifier of the instance that handled the request                                                                                             |
| `role`                       | string | Role of the instance that handled the request (`ACTIVE` or `STANDBY`)                                                                           |
| `message`                    | string | Present in every `not_active` response. States the role of the responding instance and the `host:port` of the ACTIVE instance when one is known |
| `group.name`                 | string | Name of the HA group, set with `--group-name`                                                                                                   |
| `group.term`                 | number | HA term advertised by the instance that handled the request                                                                                     |
| `group.members`              | array  | Live members observed by the instance                                                                                                           |
| `group.members[].instanceId` | string | Identifier of the listed member                                                                                                                 |
| `group.members[].host`       | string | Hostname of the listed member                                                                                                                   |
| `group.members[].port`       | number | Port of the listed member                                                                                                                       |
| `group.members[].role`       | string | Role of the listed member (`ACTIVE` or `STANDBY`)                                                                                               |

When one of these requests reaches a standby instance, PCSM returns HTTP `409` with `error: "not_active"` and can include the HA fields shown above:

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

## Error handling

The API uses standard HTTP status codes and returns error messages in the following format:

```json
{
    "ok": false,
    "error": "Detailed error message"
}
```

Common error scenarios:

- 400 Bad Request: Invalid request parameters
- 404 Not Found: Endpoint not found
- 500 Internal Server Error: Server-side issues
