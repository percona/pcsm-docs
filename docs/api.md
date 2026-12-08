# {{pcsm.full_name}} HTTP API documentation

## Quick start guide

To get started with {{pcsm.full_name}} API:

1. Ensure the service is running on `http://localhost:2242`
2. Use the `/start` endpoint to begin replication
3. Monitor progress using the `/status` endpoint
4. Use `/pause` and `/resume` to control the replication process
5. Call `/finalize` when replication is complete

## Authentication

Currently, the API does not require authentication. However, it's recommended to run the service behind a reverse proxy with proper authentication in production environments.

## API endpoints

### POST /start

Starts the replication process.

#### Request 

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `includeNamespaces` | string[] | No | List of namespaces to include in replication (for example, ["db.*", "db.collection"]) |
| `excludeNamespaces` | string[] | No | List of namespaces to exclude from replication |
| `namespaceMapping` | object | No | Maps source database names to target database names. Collection names stay the same. See [Map source databases](#map-source-databases). |
| `nsCollisionResolution` | string | No | Controls how PCSM handles existing target data. Use `failDbs` (default), `failColls`, `dropDbs`, or `dropColls`. See [Existing target data](#existing-target-data). |
| `cloneSkipPresplit` | boolean | No | Set to `true` to skip pre-splitting collections on the sharded target. {{pcsm.short}} still shards each collection with the source shard key. If you omit this field, {{pcsm.short}} uses the value from its startup configuration, which defaults to `false`. Available starting with version 1.1.0. See [Skip pre-splitting](sharding.md#skip-pre-splitting). |
| `targetWriteConcern` | string | No | The write concern for data writes on the target during the initial clone and replication. Set it to `"majority"` or a positive integer from `"1"` to `"2147483647"`, passed as a string. {{pcsm.short}} rejects `"0"` and custom named write concerns. If you omit this field, {{pcsm.short}} uses `"majority"`. The `/resume` endpoint ignores this field. Available starting with version 1.1.0. See [Configure target write concern](install/usage.md#configure-target-write-concern) for usage and rollback risks. |
| `replNumWorkers` | int | No | Controls how many concurrent replication worker goroutines PCSM uses to apply DML (insert/update/replace/delete) events to the target cluster.|
| `replChangeStreamBatchSize` | int | No | Sets the maximum number of change stream events PCSM will request and read from MongoDB per batch while streaming changes from the source cluster. |
| `replEventQueueSize` | int | No | Controls the size of the internal event queue used by the replication subsystem. |
| `replWorkerQueueSize` | int | No | Defines the maximum number of replication events that each replication worker thread can queue before processing.  |
| `replBulkOpsSize` | int | No | Defines the maximum number of operations that can be grouped together into a single bulk apply batch during replication. |
| `cloneSegmentSize` | string | No | Defines the byte size of each clone segment processed during the initial clone phase. Specify either a plain integer number of bytes (for example, `1048576`) or a human-readable size string accepted by the server, for example `500MB` or `1GiB`. |


Examples:

```bash
curl -X POST http://localhost:2242/start -d '{
    "includeNamespaces": ["dbName.*", "anotherDB.collName1", "anotherDB.collName2"],
    "excludeNamespaces": ["dbName.collName"],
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
- In HA deployments, this endpoint returns HTTP `409` with `error: "not_active"` when the request reaches a standby instance. See [HA responses](#ha-responses) for the optional `me`, `role`, and `group` fields that can also appear in this response.

Example:

```json
{ "ok": true }
```

#### Map source databases

Use namespace mapping when you need a different database name on the target. Configure the mapping at the start of the run. You can't change the mapping during the run.

Use a PCSM server that supports namespace mapping. A 1.1.0 server ignores `namespaceMapping`. The run then uses the original database names. In a high availability deployment, use the same supported PCSM version on every instance throughout the migration.

To replicate `dbA.orders` into `dbB.orders`, use one of these methods:

=== "Command line"

    ```bash
    pcsm start --include-namespaces "dbA.orders" --namespace-mapping "dbA=dbB"
    ```

=== "HTTP API"

    ```bash
    curl -X POST http://localhost:2242/start \
      -H 'Content-Type: application/json' \
      --data '{"includeNamespaces":["dbA.orders"],"namespaceMapping":{"dbA":"dbB"}}'
    ```

Namespace filters match source names. PCSM clones `dbA.orders` into `dbB.orders`. PCSM applies subsequent changes to `dbB.orders`.

Use explicit database names in the mapping. PCSM doesn't accept collection names or patterns as mapping entries. Unmapped databases keep their names. PCSM applies each mapping once. For example, with `a=b` and `b=c`, source `a` uses target `b`.

Repeat `--namespace-mapping` or pass comma-separated `src=dst` pairs. Use the HTTP API for database names that contain `,` or `=`. If several entries use the same source key, the last target wins. A self-mapping leaves the database name unchanged.

When using the HTTP API, send `namespaceMapping` once as a JSON object with string values. You can omit the field or use `{}` to run without a mapping. PCSM returns HTTP `400` for malformed input, such as `null`, a non-string value, or a repeated top-level `namespaceMapping` field.

PCSM checks that the namespace filter selects at least part of each mapped source database. Source and target database names must be 1 to 63 bytes. Source names cannot contain NUL, a slash, a backslash, a dot, a space, a double quote, `$`, or `*`. Target names also cannot contain `<`, `>`, `:`, `|`, or `?`. PCSM rejects duplicate targets and the reserved targets `admin`, `config`, `local`, and `percona_clustersync_mongodb` regardless of ASCII letter case.

Check `GET /status` for `"namespaceMapping": {"dbA": "dbB"}`. PCSM retains the mapping across pause and resume. Failover between instances on the same version also preserves the mapping.

##### Existing target data

Set `nsCollisionResolution` in the request body or use `pcsm start --ns-collision-resolution`.

| Policy | Behavior when a target name is occupied |
|---|---|
| `failDbs` (default) | Fails before writing to the occupied target database. |
| `failColls` | Fails before writing to an occupied target collection or view. Use this policy to preserve unrelated collections in the target database. |
| `dropDbs` | Drops the entire occupied target database on first use, including collections outside the replication filter. |
| `dropColls` | Drops and recreates each collection the run copies or recreates. |

Collision checks do not detect or coordinate with other writers. Keep other writers out of target databases under `failDbs` and `dropDbs`. Under `failColls`, keep other writers away from collection names the run uses.

##### Source `dropDatabase` events

Source `dropDatabase` events affect the mapped target database. Namespace filters match source names.

| Policy | After the initial clone | During the initial clone |
|---|---|---|
| `failDbs`, `dropDbs` | PCSM drops the target database used by the run, even when the filter selects only some source collections. | PCSM drops selected collections only. |
| `failColls` | PCSM drops only the collections and views this run created in the target database. | PCSM drops those collections and views when the filter selects the source database. |
| `dropColls` | PCSM drops all target collections and views only when the filter selects the full source database. | PCSM drops all target collections and views only when the filter selects the full source database. |

##### Mapping failures and recovery

A mapping collision occurs when two source databases resolve to the same target database at the same time. For example, `dbA=dbB` can conflict with an unmapped source database named `dbB`. The collision fails the run under every policy before the second source database writes there.

The full target namespace (`database.collection`) can be at most 255 bytes for an unsharded collection or view and 235 bytes for a sharded collection. A longer target database name can put a collection over this limit.

For a mapping collision or an oversized namespace found in the initial clone inventory, `/start` can return `{"ok": true}`. Check `GET /status` for the failure. Correct the mapping or filter, then start the run again.

If either error stops replication after the clone, `pcsm resume --from-failure` replays the failed event and encounters the same error. [Stop every PCSM instance and reset the stored state](high-availability.md#reset-ha-state). Handle the data left on the target as existing target data before you start a new run with a corrected mapping or filter.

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

| Field | Type | Description |
|-------|------|-------------|
| `ok` | boolean | Operation success status |
| `state` | string | Current replication state |
| `info` | string | Additional information about the current state|
| `error`| string | (optional): The error message if the operation failed.
| `lagTimeSeconds` | number | Current lag time in logical seconds between source and target clusters. |
| `eventsRead` | number | Total number of events read from the source |
| `eventsApplied` | number | Total number of events applied to the target |
| `namespaceMapping` | object | Source-to-target database mapping for the run. PCSM omits this field if the run has no mapping. |
| `lastReplicatedOpTime.ts` | string | The timestamp of the last replicated operation time.  |
| `lastReplicatedOpTime.isoDate` | date.Time | The human-readable representation of the last replicated operation time.  |
| `initialSync.completed` | boolean | Initial sync completion status |
| `initialSync.lagTime` | number | The lag time in logical seconds until the initial sync completed|
| `initialSync.cloneCompleted` | boolean | Clone process completion status |
| `initialSync.estimatedCloneSizeBytes` | number | Estimated total size to clone (bytes) |
| `initialSync.clonedSizeBytes` | number | Current cloned size (bytes) |
| `finalization.completed` | boolean | Finalization completion status |
| `finalization.startedAt` | string | RFC3339 timestamp when finalization started (omitted when status restored from a recovered checkpoint) |
| `finalization.completedAt` | string | RFC3339 timestamp when finalization completed (omitted while finalization in progress) |
| `finalization.unsuccessfulIndexes` | array | List of indexes that were not finalized successfully (omitted when empty) |
| `finalization.unsuccessfulIndexes[].namespace` | string | Source namespace in `database.collection` format. |
| `finalization.unsuccessfulIndexes[].targetNamespace` | string | Target namespace in `database.collection` format. PCSM includes this field when it differs from `namespace`. |
| `finalization.unsuccessfulIndexes[].indexName` | string | Index name |
| `finalization.unsuccessfulIndexes[].keys` | object | Index key specification |
| `finalization.unsuccessfulIndexes[].type` | string | Machine-readable failure category (`failed`, `incomplete`, `inconsistent`) |
| `finalization.unsuccessfulIndexes[].reason` | string | Human-readable reason why finalization failed for this index |

In HA deployments, this endpoint returns HTTP `409` with `error: "not_active"` when the request reaches a standby instance. See [HA responses](#ha-responses) for the optional `me`, `role`, and `group` fields that can also appear in this response.

Example:

```json
{
  "ok": true,
  "state": "finalized",
  "info": "Finalized",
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

| Field | Type | Description |
|-------|------|-------------|
| `me.instanceId` | string | Identifier of the instance that handled the request |
| `role` | string | Role of the instance that handled the request (`ACTIVE` or `STANDBY`) |
| `message` | string | Present in every `not_active` response. States the role of the responding instance and the `host:port` of the ACTIVE instance when one is known |
| `group.name` | string | Name of the HA group, set with `--group-name` |
| `group.term` | number | HA term advertised by the instance that handled the request |
| `group.members` | array | Live members observed by the instance |
| `group.members[].instanceId` | string | Identifier of the listed member |
| `group.members[].host` | string | Hostname of the listed member |
| `group.members[].port` | number | Port of the listed member |
| `group.members[].role` | string | Role of the listed member (`ACTIVE` or `STANDBY`) |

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
