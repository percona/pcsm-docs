# {{pcsm.full_name}} commands

## Overview

Percona ClusterSync for MongoDB is a replication tool for MongoDB clusters. It provides commands to manage and monitor the replication process between source and target MongoDB clusters.

## Commands

### Common flags

The following flag is available on all subcommands:

| Name     | Description                                                                                                                                                            |
| -------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `--port` | Port number of the running PCSM server to connect to (default: `2242`). Use this when the server is listening on a non-default port (e.g., `pcsm status --port 3000`). |


### version

Display the current version of Percona ClusterSync for MongoDB.

```{.bash data-prompt="$"}
$ pcsm version
```

### status

Get the status of the replication process.

```{.bash data-prompt="$"}
$ pcsm status
```

If the PCSM server is running on a non-default port, specify it with `--port` flag:

```{.bash data-prompt="$"}
$ pcsm status --port 3000
```


### start

Starts cluster replication.

```{.bash data-prompt="$"}
$ pcsm start
```

To start a filtered replication, pass the namespaces (databases and collections) that you want to include/exclude from replication. 

```{.bash data-prompt="$"}
$ pcsm start \
--include-namespaces="db1.collection1,db2.collection2" \
--exclude-namespaces="db3.collection3"
```

To include or exclude a specific database and all collections it includes, pass it in the format `mydb.*`.

Available flags:


| Name | Description|
| -----| -----------|
| `--include-namespaces` | Replicate only the specified namespaces. Multiple namespaces are supported as a comma separated list. The number of namespaces to specify is unlimited|
| `--exclude-namespaces` | Replicate everything except the specified namespaces. Multiple namespaces are supported as a comma separated list. The number of namespaces to specify is unlimited. <br> When both `--include-namespaces` and  `--exclude-namespaces` flags are specified, the exclude filters take precedence. For example, if the `--include-namespaces` includes `db1.*` and `--exclude-namespaces` has `db1.users`, {{pcsm.short}} syncs all collections of `db1` **except** `db1.users`.|
| `--namespace-mapping` | Map source databases to target databases using `src=dst` pairs. Repeat the flag or specify comma-separated pairs. Filters still use source names. Available starting with version 1.2.0. See [Namespace mapping](namespace-mapping.md). |
| `--clone-num-parallel-collections` | Number of collections to copy in parallel during clone. |
| `--clone-num-read-workers` | Number of read workers that read collection segments from the source. Shared for all collections.|
| `--clone-num-insert-workers` | Number of insert workers that write batches to the target. Shared for all collections.|
| `--clone-segment-size` | Defines the size of each clone segment processed during the initial clone phase.|
| `--clone-skip-presplit` | Skips pre-splitting collections on the sharded target. {{pcsm.short}} still shards each collection with the source shard key but keeps the initial chunk layout that MongoDB creates. Default: `false`. Available starting with version 1.1.0. See [Skip pre-splitting](sharding.md#skip-pre-splitting). |
| `--target-write-concern` | Sets the write concern for data written to the target. Use `majority` or a number from `1` to `2147483647`. `0` and custom named write concerns aren't allowed. Works only with `pcsm start`. Default: `majority`. Available starting with version 1.1.0. See [Configure target write concern](install/usage.md#configure-target-write-concern) for usage and rollback risks. |
| `--ns-collision-resolution` | Sets what {{pcsm.short}} does when a target database or collection that the run needs to write to already exists. Use `failDbs`, `failColls`, `dropDbs`, or `dropColls`. Values are case-sensitive. Works only with `pcsm start`. Default: `failDbs`. Available starting with version 1.2.0. See [Choose a collision resolution](install/usage.md#choose-a-collision-resolution). |
| `--repl-num-workers` | Controls how many concurrent replication worker goroutines PCSM uses to apply DML (insert/update/replace/delete) events to the target cluster.|
| `--repl-change-stream-batch-size`| Sets the maximum number of change stream events PCSM will request and read from MongoDB per batch while streaming changes from the source cluster.|
| `--repl-event-queue-size`| Controls the size of the internal event queue used by the replication subsystem.|
| `--repl-worker-queue-size`| Defines the maximum number of replication events that each replication worker thread can queue before processing|
| `--repl-bulk-ops-size`| Defines the maximum number of operations that can be grouped together into a single bulk apply batch during replication.|


### reset

`pcsm reset` clears {{pcsm.short}} state by deleting its metadata collections from the target. Application data stays on the target. That data includes documents from an earlier run or an interrupted clone.

Stop every {{pcsm.short}} instance that uses the target. This includes standbys. Set `PCSM_TARGET_URI` in your shell to the [target connection string](install/authentication.md#set-mongodb-connection-string-uri). Verify that the URI points to the intended target before you run reset:

```{.bash data-prompt="$"}
$ pcsm reset --target "$PCSM_TARGET_URI"
```

A successful reset reports `OK: reset all`.

!!! warning "Preserve target data before another run"
    `dropDbs` drops whole occupied target databases. `dropColls` drops existing selected target collections. Review [Choose a collision resolution](install/usage.md#choose-a-collision-resolution) before you remove target data or select a drop option.

Restart {{pcsm.short}} after reset. Start replication from the initial sync with the intended run options. Check `pcsm status` after `pcsm start`, even if the start response says `ok: true`. By default, the run fails if a target database the run needs already exists. See [Recovery steps](troubleshooting.md#recovery-steps).

### finalize

Finalize cluster replication.

```{.bash data-prompt="$"}
$ pcsm finalize
```

### pause

Pause cluster replication.

```{.bash data-prompt="$"}
$ pcsm pause
```

### resume

Resume cluster replication.

```{.bash data-prompt="$"}
$ pcsm resume
```

Available flags:

| Name | Description|
| -----| -----------|
| `--from-failure` | Resume replication from the last failure point |
