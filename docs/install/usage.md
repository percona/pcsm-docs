# Use {{pcsm.full_name}}

{{pcsm.full_name}} doesn't automatically start data replication after startup. It has the `idle` status indicating that it is ready to accept requests.

!!! tip "Understanding the workflow"

    For an overview of how {{pcsm.short}} works and the replication workflow stages, see [How {{pcsm.full_name}} works](../intro.md).

You can interact with {{pcsm.full_name}} using the command-line interface or via the HTTP API. Read more about [{{pcsm.short}} HTTP API](../api.md).

For command-line subcommands, responses are written to `stdout` while logs and errors are written to `stderr`. For details on capturing command output, see [Logging](../logging.md).

!!! warning "Check the target before you start"
    Starting with version 1.2.0, {{pcsm.short}} no longer overwrites existing target data by default. A run fails if a target database it needs to write to already exists. You can choose a different behavior, but two of the options delete target data. One of them, `dropDbs`, removes whole databases, including collections outside your namespace filter. Read [Choose a collision resolution](#choose-a-collision-resolution) before you start.

## Start the replication

Start the replication process between source and target clusters. {{pcsm.short}} starts copying the data from the source to the target. First it does the initial sync by cloning the data and then applying all the changes that happened since the clone start. 

Then it uses [change streams :octicons-link-external-16:](https://www.mongodb.com/docs/manual/changeStreams/) to track changes on the source and replicate them to the target.

=== "Command line"

    ```{.bash data-prompt="$"}
    $ pcsm start
    ```

    ??? example "Expected output"

        ```{.json .no-copy}
        {
          "ok": true
        }
        ```

=== "HTTP API"
    
    Send a POST request to the `/start` endpoint:

    ```{.bash data-prompt="$"}
    $ curl -X POST http://localhost:2242/start 

    ```

### Choose a collision resolution

!!! admonition "Version added: 1.2.0"

A namespace collision happens when a run is about to write to a target database or collection that already exists and that the run didn't create. Choose whether the run should fail on a collision or drop the existing database or collection and continue.

Earlier versions dropped and recreated the selected target collections during the initial clone. Starting with version 1.2.0, the default `failDbs` resolution stops the run before the clone copies any data if an occupied target database would cause a collision. To restore the earlier overwrite behavior, start the run with `--ns-collision-resolution=dropColls`.

To set the resolution, pass `--ns-collision-resolution` to `pcsm start` or set `nsCollisionResolution` in the `/start` request body. The following examples use `failColls`:

=== "Command line"

    ```{.bash data-prompt="$"}
    $ pcsm start --ns-collision-resolution=failColls
    ```

=== "HTTP API"

    ```{.bash data-prompt="$"}
    $ curl -X POST http://localhost:2242/start \
        -H "Content-Type: application/json" \
        --data '{"nsCollisionResolution":"failColls"}'
    ```

The option takes effect only when the {{pcsm.short}} server runs version 1.2.0 or later. A 1.1.0 server ignores `nsCollisionResolution` and overwrites the selected collections.

You can use one of the following values:

| Value | What {{pcsm.short}} checks | On a collision | Use it when |
|-------|-----------------|----------------|-------------|
| `failDbs` (default) | The target database | The run fails before it writes to that database. The error lists every occupied database. | The target databases don't exist yet. |
| `failColls` | The exact collection or view name | The run fails before it writes to that collection or view. Other collections in the same database don't count. | The target database holds other data, but not the collections you're migrating. |
| `dropDbs` | The target database | {{pcsm.short}} drops the whole database, including collections outside your namespace filter, and continues. | The whole target database is disposable. |
| `dropColls` | Nothing | {{pcsm.short}} drops each selected collection right before it copies or recreates it. This is how earlier versions behaved. | You want the earlier overwrite behavior. |

With `failDbs` and `dropDbs`, a target database counts as occupied if it holds any collection or view. Empty ones count, and so do ones outside your namespace filter.

For example, you start a run with `--include-namespaces "db1.coll1"`, and `db1` already exists on the target with some other collection in it:

* With the default `failDbs`, the run fails.
* With `failColls`, the run goes ahead unless `db1.coll1` itself is already on the target.
* With `dropDbs`, {{pcsm.short}} drops `db1` and everything in it, then continues.

!!! warning "Two values delete target data"
    `dropColls` drops every selected collection that exists on the target. `dropDbs` goes further and drops the whole occupied database, including collections outside your namespace filter. It does this whenever the run first needs that database, which can be long after the start, for example when a new database appears on the source during replication. {{pcsm.short}} logs `Dropped occupied target database "<db>"` for each database it drops.

{{pcsm.short}} never drops the `admin`, `config`, `local`, or `percona_clustersync_mongodb` databases.

The values are case-sensitive. `pcsm start` rejects an unknown value before it sends the request, and the `/start` endpoint returns `ok: false` with the error. You can't set the resolution through an environment variable or a server option.

The resolution belongs to the run. {{pcsm.short}} saves it and keeps it through a restart and an [HA takeover](../high-availability.md#checkpoint-recovery). `pcsm resume` has no flag for it and `/resume` ignores the field, so the only way to change it is to start a new run. To see which value a run uses, check `nsCollisionResolution` in the `pcsm status` output.

!!! note "A successful start doesn't mean the run passed the check"
    With `failDbs` and `failColls`, `pcsm start` returns `ok: true` even if the run then fails on a collision. {{pcsm.short}} checks the target as the initial clone begins, before it copies anything. During replication, it checks again the first time it writes to a database or collection it hasn't used yet, such as a database created on the source after the start. So always run `pcsm status` after you start.

When a run hits a collision, `pcsm status` shows `state: "failed"` and an error like this one:

```{.text .no-copy}
start clone: check target databases: namespace collision: target database "db1" already exists
```

To fix it, see [Recover from a namespace collision](../troubleshooting.md#recover-from-a-namespace-collision).

!!! warning "Keep other writers out of the target"
    {{pcsm.short}} tracks only what the run itself created. It can't tell when another application, or another {{pcsm.short}} run, writes to the same target. For the whole run, keep other writers out of the target databases the run uses (`failDbs`, `dropDbs`) or away from its collection names (`failColls`). With `failDbs`, once {{pcsm.short}} has checked a database, it treats everything in that database as its own, so a collection that another writer adds later isn't protected. Standby instances in the same HA group don't count as other writers.

### Source database drops

When a database is [dropped :octicons-link-external-16:](https://www.mongodb.com/docs/manual/reference/command/dropDatabase/){:target="_blank"} on the source, what happens on the target depends on the resolution and on whether the initial clone has finished.

| Resolution | During the initial clone | After the initial clone |
|---|---|---|
| `failDbs`, `dropDbs` | If the run uses the target database and the filter matches the database drop, {{pcsm.short}} drops every non-system collection and view in it. Otherwise it skips the drop. | {{pcsm.short}} drops the whole target database the run uses, even if your filter selects only some of its collections. |
| `failColls` | {{pcsm.short}} drops only the collections and views that this run created, and only if the filter matches the database drop. | {{pcsm.short}} drops only the collections and views that this run created. |
| `dropColls` | If the filter matches the database drop, {{pcsm.short}} drops every non-system collection and view in the target database, including ones the run never copied. | The same. |

For example, including only `db.orders` does not select the database drop. Including `db.*` and excluding `db.other` still selects the database drop.

!!! warning "Data outside the filter isn't safe"
    Data outside your namespace filter isn't safe in a target database that the run uses. A source database drop can remove it along with the replicated collections. A source rename can overwrite it, as described in [Source renames across the namespace filter](#source-renames-across-the-namespace-filter).

    With `failDbs` and `dropDbs`, a `dropDatabase` command sent by the previous active instance can take effect after a failover, even after the new active instance has recreated the target database. If a failover overlaps a database drop and recreation, verify the target data before cutover.

To drop the target database, `failDbs` and `dropDbs` need the `dropDatabase` privilege on the target. See [Grant the `dropDatabase` privilege](authentication.md#grant-the-dropdatabase-privilege). On a sharded target, a database drop removes more than the collections. See [Target database drops](../sharding.md#target-database-drops).

### Source renames across the namespace filter

A [rename :octicons-link-external-16:](https://www.mongodb.com/docs/manual/reference/command/renameCollection/){:target="_blank"} on the source can move a collection into or out of your namespace filter. The resolution decides how {{pcsm.short}} handles it.

| Rename | `failDbs`, `failColls` | `dropDbs`, `dropColls` |
|---|---|---|
| Out of the filter. The old name is included, the new one isn't. | {{pcsm.short}} drops its copy under the old name and logs a warning. It writes nothing at the new name. | {{pcsm.short}} applies the rename. If a collection already exists at the new name on the target, {{pcsm.short}} overwrites it, even though it is outside the filter. |
| Into the filter. The old name isn't included, the new one is. | The run fails. Documents written before the rename were never copied, so {{pcsm.short}} can't build a complete copy. [Recovery](../troubleshooting.md#recover-from-a-namespace-collision) takes a new run. | {{pcsm.short}} skips the rename. |

The resolution also affects [`$out` :octicons-link-external-16:](https://www.mongodb.com/docs/manual/reference/operator/aggregation/out/){:target="_blank"} on the source. With `failDbs` and `failColls`, the result of an `$out` into a collection that the filter includes by its exact name reaches the target after the initial sync. With `dropDbs` and `dropColls`, it doesn't, which is also how version 1.1.0 behaves.

### Configure target write concern

!!! admonition "Version added: 1.1.0"

By default, {{pcsm.short}} writes data to the target with `majority` [write concern :octicons-link-external-16:](https://www.mongodb.com/docs/manual/reference/write-concern/){:target="_blank"}. This applies to documents copied during the initial clone and to changes applied during replication. Write concern controls how many members must acknowledge a write before MongoDB reports it as successful. Waiting for a majority is the safest option, but if target secondaries fall behind, writes can stall while they wait.

You can set the write concern to `majority` or to a positive integer from `1` to `2147483647`, which is the number of members that must acknowledge each write. {{pcsm.short}} rejects `0` (unacknowledged writes) and custom named write concerns.

When you set the write concern to `1`, only the primary of the target replica set needs to acknowledge each write. On a sharded target, that's the primary of each affected shard. This can reduce write stalls when target secondaries lag behind.

The setting applies only to data writes. Checkpoints, high availability (HA) state, and DDL operations, such as creating collections and indexes, always use `majority`.

!!! warning "Acknowledged writes can be rolled back"
    With a write concern below `majority`, the target primary confirms a write before enough secondaries have it to survive a failover. If that primary fails and another member takes over, MongoDB can roll back writes the old primary had already confirmed. {{pcsm.short}} still saves its checkpoints with `majority`, but that doesn't protect the data written before them. On a sharded target, the same applies to every shard. If a rollback happens, you might need to start a fresh sync.

Keep `majority` if automatic recovery must preserve data durability. Use a lower value only for a controlled migration where you can restart and validate the copy after a target failure. While you run below `majority`:
{.power-number}

1. Avoid [stepping down :octicons-link-external-16:](https://www.mongodb.com/docs/manual/reference/method/rs.stepDown/){:target="_blank"} the target primary.

2. Keep the source available and verify that the target is consistent before cutover.

For details on rollbacks, see [Rollbacks during replica set failover :octicons-link-external-16:](https://www.mongodb.com/docs/manual/core/replica-set-rollbacks/){:target="_blank"} in the MongoDB documentation.

With any write concern, a slow target makes {{pcsm.short}} fall behind the source. Monitor the [source oplog window](../oplog-sizing.md#extend-the-oplog-window-if-the-lag-approaches-its-limit) and extend it before the changes {{pcsm.short}} still needs to apply are removed from the oplog.

The following examples set the write concern to `1`:

=== "Command line"

    ```{.bash data-prompt="$"}
    $ pcsm start --target-write-concern=1
    ```

=== "HTTP API"

    Send the value as a string in the `/start` request:

    ```{.bash data-prompt="$"}
    $ curl -X POST http://localhost:2242/start \
        -H "Content-Type: application/json" \
        --data '{"targetWriteConcern": "1"}'
    ```

=== "Environment variable"

    Set the variable for the `pcsm start` command:

    ```{.bash data-prompt="$"}
    $ export PCSM_TARGET_WRITE_CONCERN=1
    $ pcsm start
    ```

If you set both, the `--target-write-concern` flag takes precedence over `PCSM_TARGET_WRITE_CONCERN`. Only `pcsm start` reads the variable. The {{pcsm.short}} server ignores it and has no startup option for target write concern, so a run started without a per-run value uses `majority`. {{pcsm.short}} also ignores any write concern set in the target connection string.

The write concern belongs to the run. {{pcsm.short}} saves the value and keeps it through checkpoint recovery and [HA takeover](../high-availability.md#checkpoint-recovery). The CLI rejects `--target-write-concern` on `pcsm resume`. The HTTP `/resume` endpoint ignores `targetWriteConcern`. To change the write concern, start a new run. Keep in mind that a new run follows the [collision resolution](#choose-a-collision-resolution), and by default it fails if the target databases still exist.

To confirm which value is in effect, check the [logs](../logging.md). When a run starts or recovers, the clone and replication components log `Config: TargetWriteConcern: <value>`.

## Start the filtered replication

You can replicate the whole dataset or specific namespaces - databases and collections. You can specify what namespaces to include and/or exclude from the replication. 

To include or exclude a specific database and all collections it includes, pass it in the format `mydb.*`.

When both include and exclude filters are used, the exclude filter takes precedence. For instance, if you include all collections in the `mydb` database but exclude `mydb.users`, PCSM will replicate all collections from `mydb` **except** `mydb.users`.

=== "Command line"

    ```{.bash data-prompt="$"}
    $ pcsm start \
      --include-namespaces="db1.collection1,db2.collection2" \
      --exclude-namespaces="db3.collection3"
    $ pcsm status
    ```

    ??? example "Expected response from `pcsm start`"

        ```{.json .no-copy}
        {
          "ok": true
        }
        ```

=== "HTTP API"
    
    Send a POST request to the `/start` endpoint:

    ```{.bash data-prompt="$"}
    $ curl -X POST http://localhost:2242/start -d '{
        "includeNamespaces": ["db1.collection1", "db2.collection2"],
        "excludeNamespaces": ["db3.collection3"]
    }'
    ```

Check [replication status](#check-the-replication-status) until `initialSync.completed` is `true`. For a test with all three collections on the source and an empty target, verify the target data. Confirm that `db1.collection1` and `db2.collection2` contain the source documents. Confirm that `db3.collection3` is absent.

To replicate the selected collections into a database with a different name, [map the source database](../namespace-mapping.md) when you start the run. The filters keep using the source names.

## Pause the replication

Pause the replication to reduce the synchronization load on your clusters during peak traffic or high CPU or I/O pressure, or while you troubleshoot an issue.

### Pause manually

You can pause the replication at any moment. {{pcsm.short}} stops the replication, saves the timestamp, and enters the `paused` state. {{pcsm.short}} uses the saved timestamp after you [resume the replication](#resume-the-replication).

=== "Command line"

    ```{.bash data-prompt="$"}
    $ pcsm pause
    ```

=== "HTTP API"

    Send a POST request to the `/pause` endpoint:

    ```{.bash data-prompt="$"}
    $ curl -X POST http://localhost:2242/pause
    ```

### Pause automatically after initial sync

To pause replication automatically when initial sync completes, set `pauseOnInitialSync` to `true` in the `/start` request.

For example:

```{.bash data-prompt="$"}
$ curl -X POST http://localhost:2242/start \
    -H "Content-Type: application/json" \
    --data '{"pauseOnInitialSync": true}'
```

!!! admonition "Version added: 1.2.0"

If {{pcsm.short}} restarts or fails over after the initial clone completes but before the automatic pause takes effect, it keeps the pending pause. If recovery finds an interrupted initial clone, the run stops in the `failed` state and you need to start a new one. Set `pauseOnInitialSync` again in that `/start` request. The interrupted clone leaves partial data on the target, and the new run fails if a target database it clones into already exists. Drop those databases first, or start the run with a namespace collision resolution that drops them. See [Failover during the initial clone](../high-availability.md#failover-during-the-initial-clone).

Check the [status response](../api.md#get-status) to monitor the pause:

* `pauseOnInitialSync: true` means the automatic pause is requested and not accepted yet. Once `initialSync.completed` is `true`, check that `state` changes to `pausing` and then `paused`. If replication keeps running, pause it manually.

* {{pcsm.short}} omits `pauseOnInitialSync` once it accepts the automatic pause, and when you don't request one. At that point `state` is `pausing` while queued writes drain, then `paused`, or `failed` if the drain fails.

To continue, run `pcsm resume` or send `POST /resume`. The automatic pause happens once per run. In rare cases, a restart or failover shortly after the automatic pause pauses replication again. Resume it the same way.

## Resume the replication

Resume the replication. {{pcsm.short}} changes the state to `running` and copies the changes that occurred from the timestamp it saved when you paused the replication. Then it continues monitoring data changes and replicating them in real time. 

=== "Command line"

    ```{.bash data-prompt="$"}
    $ pcsm resume
    ```

=== "HTTP API"

    Send a POST request to the `/resume` endpoint:

    ```{.bash data-prompt="$"}
    $ curl -X POST http://localhost:2242/resume
    ```

The replication may fail for some reason, like lost connectivity or the like. In this case you can resume replication by adding the `--from-failure` flag to the `resume` command:

=== "Command line"

    ```{.bash data-prompt="$"}
    $ pcsm resume --from-failure
    ```

=== "HTTP API"

    Send a POST request to the `/resume` endpoint:

    ```{.bash data-prompt="$"}
    $ curl -X POST http://localhost:2242/resume -d '{
        "fromFailure": true
    }'
    ```


## Check the replication status

Check the current status of the replication process.

=== "Command line"

    ```{.bash data-prompt="$"}
    $ pcsm status
    ```

=== "HTTP API"

    Send a GET request to the `/status` endpoint:

    ```{.bash data-prompt="$"}
    $ curl http://localhost:2242/status
    ```

## Finalize the replication

When you no longer need / want to replicate data, finalize the replication. {{pcsm.short}} stops replication, creates the required indexes on the target, and stops. This is a one-time operation. You cannot restart the replication after you finalized it. If you run the `start` command, {{pcsm.short}} will start the replication anew, with the initial sync. 

=== "Command line"

    ```{.bash data-prompt="$"}
    $ pcsm finalize
    ```

=== "HTTP API"
    
    Send a POST request to the `/finalize` endpoint:

    ```{.bash data-prompt="$"}
    $ curl -X POST http://localhost:2242/finalize
    ```

### Finalize after losing the source cluster

If the source cluster becomes unavailable after initial sync completes, you can still finalize replication and use the target cluster for reads and writes, as long as {{pcsm.short}} keeps running and the replication `state` is not `failed`. {{pcsm.short}} connects to the source cluster at startup, so it cannot start or restart while the source is unavailable. This applies to replica sets and sharded clusters.

!!! warning "The target might have missing data"
    Finalization can succeed even when the target is behind the source. Changes that did not reach {{pcsm.short}} before the outage can be missing from the target, even if replication appeared caught up. {{pcsm.short}} cannot verify that the target contains all changes made before the source became unavailable. Consider the impact of any missing changes on your application before using the target.

Before finalizing, check the replication status:
{.power-number}

1. Check the [replication status](#check-the-replication-status) and confirm that `initialSync.completed` is true. You cannot finalize before initial sync completes.

2. Review `lastReplicatedOpTime` in the status response and compare it with the time the source became unavailable. Do not rely in this case on `lagTimeSeconds` which is calculated from the source cluster time.

    Neither value guarantees that the target contains all source changes.

3. Check whether replication was paused before the outage. Any changes made on the source during the pause can be missing from the target.

    For example, if replication was paused and the source received new writes before becoming unavailable, finalization can still succeed. Those writes can remain missing from the target.

To finalize replication:
{.power-number}

1. Run `pcsm finalize` or send a `POST` request to `/finalize`, as shown above. {{pcsm.short}} first pauses replication and waits for queued writes to drain. If the request times out during the pause, finalization does not start. Wait until `state` is `paused` and run the command again. If `state` becomes `failed`, you cannot finalize.

2. [Check finalization status](#check-finalization-status) until `state` is `finalized` and `finalization.completed` is `true`.

3. Review any [unsuccessful indexes](#unsuccessful-indexes) before using the target for reads and writes. With the source unavailable, {{pcsm.short}} cannot recheck `incomplete` or `inconsistent` indexes against the source. They stay in `unsuccessfulIndexes` even though finalization completes, so resolve them on the target yourself.

This behavior is also listed in [Known limitations](../limitations.md#finalization-after-source-loss). 

### Check finalization status

You can use the `/status` endpoint to monitor finalization progress and inspect the outcome after it completes.

During finalization, `/status` indicates that finalization is in progress. After it completes, `/status` reports the finalization result, including whether any index builds were unsuccessful.

For general `/status` endpoint details, see the [{{pcsm.short}} HTTP API](../api.md). The example below shows the finalization-specific fields returned after finalization completes.

??? example "Example: Finalization completed with one failed index"

    ```{.json .no-copy}
    {
      "ok": true,
      "state": "finalized",
      "info": "Finalized",
      "nsCollisionResolution": "failDbs",
      "lagTimeSeconds": 0,
      "eventsRead": 1234,
      "eventsApplied": 1234,
      "initialSync": {
        "completed": true,
        "cloneCompleted": true,
        "clonedSizeBytes": 1073741824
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
            "keys": {"email": 1}
          }
        ]
      }
    }
    ```

The `unsuccessfulIndexes` array will not appear if there are no unsuccessful indexes.

#### Unsuccessful indexes

The `unsuccessfulIndexes` array lists indexes that could not be finalized successfully on the target cluster. During finalization, PCSM recreates `failed` indexes from their stored specifications. It rechecks `incomplete` and `inconsistent` indexes against the source and recreates them from the current source specification only if the index still exists on the source, is no longer building, and is consistent across source shards. Only indexes that remain unsuccessful are reported in the `unsuccessfulIndexes` array. With the source unavailable, PCSM cannot recheck `incomplete` or `inconsistent` indexes, so they remain in `unsuccessfulIndexes` even though finalization completes. Each entry contains:

| **Field** | **Type** | **Description** |
|---|---|---|
| `namespace` | string | Source namespace containing the index, in `database.collection` format. |
| `targetNamespace` | string | Target namespace containing the index. {{pcsm.short}} includes this field when it differs from `namespace`. |
| `indexName` | string | The index name as registered in the data store. |
| `type` | string | Machine-readable problem category. |
| `keys` | object | Key specification: field names mapped to their sort order or index type. |
| `reason` | string | Human-readable explanation of what was observed during this finalize attempt. |

The `type` field can contain the following values:

| **Type** | **Reason** |  **What it means** |
|---|---|---|
| `failed` | `MongoDB error message (not stable)` | The index build was attempted and encountered an error and could not be completed successfully. As a result, the index is not available in a usable state on the target cluster. |
| `incomplete` | `MongoDB error message (not stable)` | The index could not be successfully recreated during the finalization phase. PCSM reports the index as incomplete, and the reason contains the error message returned by MongoDB during the failed recreation attempt.|
| `inconsistent` | `index is missing on one or more source shards` | Indexes that exist on some shards but are missing on others. |
