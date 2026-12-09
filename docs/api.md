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
| `namespaceMapping` | object | No | Maps source database names to target database names. Collection names stay the same. Available starting with version 1.2.0. See [Map source databases](#map-source-databases). |
| `nsCollisionResolution` | string | No | What {{pcsm.short}} does when the target database or collection the run is about to write to already exists: `failDbs` (default), `failColls`, `dropDbs`, or `dropColls`. Available starting with version 1.2.0. See [Existing target data](#existing-target-data). |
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

!!! admonition "Version added: 1.2.0"

By default, {{pcsm.short}} writes each source database to a database with the same name on the target. With namespace mapping, you can replicate a source database under a different name. This helps in a partial migration where the target already uses the source's database names.

The mapping works at the database level. Collection names stay the same, and any database you don't map keeps its name.

!!! warning
    Make sure every {{pcsm.short}} instance runs version 1.2.0 or later before you start. A 1.1.0 server ignores `namespaceMapping` and starts the run with the original database names. In a high availability deployment, keep all instances on the same version until the migration is finalized.

For example, to replicate `dbA.orders` into `dbB.orders`:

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

Namespace filters always match source names. That's why the filter above says `dbA.orders` and not `dbB.orders`. {{pcsm.short}} clones the collection into `dbB.orders` and applies all later changes there.

To map several databases, repeat the flag or separate the pairs with commas. Both commands below do the same thing:

```bash
pcsm start --namespace-mapping "dbA=dbB" --namespace-mapping "dbC=dbD"
pcsm start --namespace-mapping "dbA=dbB,dbC=dbD"
```

If a database name contains `,` or `=`, set the mapping in the `/start` request body. The command line can't express those names.

You set the mapping when you start the run, and you can't change it afterwards. {{pcsm.short}} stores the mapping with the run, so it survives a pause and resume as well as an HA failover. To confirm the mapping in use, look for `namespaceMapping` in the [`GET /status`](#get-status) response:

```json
"namespaceMapping": { "dbA": "dbB" }
```

##### Mapping rules

{{pcsm.short}} checks the mapping at start. If an entry breaks one of these rules, nothing starts and the response is `{"ok": false}` with the reason in `error`:

* Each entry maps one database name to another. Collection names and patterns such as `dbA.*` are not accepted.
* A database name is 1 to 63 bytes long. A source name can't contain NUL, `/`, `\`, `.`, a space, `"`, `$`, or `*`. A target name also can't contain `<`, `>`, `:`, `|`, or `?`.
* The target can't be `admin`, `config`, `local`, or `percona_clustersync_mongodb`, in any letter case.
* Two source databases can't map to the same target. {{pcsm.short}} ignores letter case when it compares targets.
* The namespace filter must select at least part of every source database you map.

Some entries look odd but are accepted:

* Mapping a database to itself changes nothing.
* If the same source database appears more than once, the last entry wins.
* Mappings don't chain. With `dbA=dbB` and `dbB=dbC`, {{pcsm.short}} writes `dbA` to `dbB` and `dbB` to `dbC`.

In the request body, `namespaceMapping` must be a JSON object with string values. Leave the field out or send `{}` to run without a mapping. For anything else, such as `null` or a non-string value, {{pcsm.short}} returns HTTP `400` with the reason in the response.

##### Mapping failures and recovery

Two problems can pass the start checks and fail the run later.

**Mapping collision.** Two source databases in the same run end up on the same target database. This happens when you map `dbA=dbB` and the run also replicates a source database named `dbB` that you didn't map. The run fails under every collision policy, before the second database writes anything to the target. Dropping the target database or choosing a drop policy doesn't fix it. Separate the two databases instead: map the second one as well, for example `dbA=dbB,dbB=dbC`, or exclude it with the namespace filter.

**Target namespace too long.** A longer database name makes the full `database.collection` name longer on the target than on the source. MongoDB allows up to 255 bytes, or 235 bytes for a sharded collection on a sharded target. Whether a name fits depends on the collection name too, so {{pcsm.short}} can't catch this at start. The run fails before it sends the command with the oversized name, and the error contains `invalid namespace mapping`.

What you do next depends on when the run failed:

| When the run fails | What to do |
|---|---|
| Before the initial clone copies data | `/start` still returns `{"ok": true}`, so check `GET /status` for the failure. Fix the mapping or the namespace filter and start the run again. |
| During replication | `pcsm resume --from-failure` replays the same event and fails again. Stop every {{pcsm.short}} instance and [reset the stored state](high-availability.md#reset-ha-state). Then start a new run with a corrected mapping or filter. The target still holds data from the failed run, so treat it as [existing target data](#existing-target-data): clean it up, or start with `dropDbs` or `dropColls`. A drop policy only replaces data under the names the new run writes to. If you changed the mapping, remove the old target database yourself. |

#### Existing target data

!!! admonition "Version added: 1.2.0"

Earlier versions dropped and recreated every selected collection on the target when a run started. {{pcsm.short}} now first checks whether the target database or collection the run is about to write to already exists. By default, the run stops instead of overwriting it. A database counts as existing if it has any collection or view, even an empty one, so leftovers from an earlier attempt also stop the run.

To choose a different behavior, set `nsCollisionResolution` in the request body or pass `--ns-collision-resolution` to `pcsm start`. The policy applies to the whole run, with or without a namespace mapping. You set it for each run: neither this option nor the namespace mapping has an environment variable or a server-wide default. {{pcsm.short}} rejects the start if the value is not one of the four below.

| Policy | What happens when the target is occupied |
|---|---|
| `failDbs` (default) | The run fails before it writes to a target database that already exists. The error lists every occupied database. |
| `failColls` | The run fails before it writes to a target collection or view that already exists. Other collections in the same database are fine. Use this policy when the target database also holds data that the run doesn't touch. |
| `dropDbs` | {{pcsm.short}} drops the whole occupied database, including collections outside your namespace filter, and continues. |
| `dropColls` | {{pcsm.short}} doesn't check. It drops each collection right before it copies or recreates it. This is how versions before 1.2.0 behaved. |

Keep the following in mind:

* With `failDbs` and `failColls`, `/start` still returns `{"ok": true}`. Check `GET /status` to see whether the run failed on occupied target data.
* A 1.1.0 server ignores `nsCollisionResolution` and overwrites the selected collections, as earlier versions did. Confirm the server version before you rely on a policy.
* {{pcsm.short}} never drops `admin`, `config`, `local`, or `percona_clustersync_mongodb`.
* `failDbs` and `dropDbs` need the `dropDatabase` privilege on the target. The roles listed in [Configure authentication](install/authentication.md) don't grant it. Without it, the run fails with an `Unauthorized` error the first time it has to drop a database. See [Grant the `dropDatabase` privilege](install/authentication.md#grant-the-dropdatabase-privilege).
* {{pcsm.short}} only tracks what the run itself created. It doesn't detect other applications or other {{pcsm.short}} runs that write to the same target. Until the run ends, keep other writers out of the target databases the run uses (`failDbs`, `dropDbs`) or away from its collection names (`failColls`).

If a run fails because the target is occupied, the fix depends on when it failed:

| When the run fails | What to do |
|---|---|
| At start, before the initial clone | {{pcsm.short}} hasn't changed any data on the target. Remove the occupied database or collection, or choose another policy. Then start the run again. |
| During replication | Remove the occupied target database (`failDbs`) or collection (`failColls`). Then run `pcsm resume --from-failure`, which replays the failed event. |

#### Source `dropDatabase` events

When someone drops a database on the source, the effect on the target depends on the policy and on whether the initial clone has finished. With a namespace mapping, the drop applies to the mapped target database.

| Policy | After the initial clone | During the initial clone |
|---|---|---|
| `failDbs`, `dropDbs` | {{pcsm.short}} drops the whole target database, even if your filter selects only some of its collections. | {{pcsm.short}} drops only the selected collections. |
| `failColls` | {{pcsm.short}} drops only the collections and views that this run created in the target database. | The same, if the filter selects the source database. |
| `dropColls` | {{pcsm.short}} drops every collection and view in the target database, including ones the run never copied, but only if the filter selects the whole source database. | The same. |

If the run uses that target database for another source database, {{pcsm.short}} leaves it untouched and replication continues.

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
| `namespaceMapping` | object | Source-to-target database mapping for the run. {{pcsm.short}} omits this field if the run has no mapping. |
| `nsCollisionResolution` | string | Collision policy for the run. Present whenever a run exists, including when the run uses the default. See [Existing target data](#existing-target-data). |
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
