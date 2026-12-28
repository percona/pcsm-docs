# Troubleshooting guide

This guide helps you recover {{pcsm.full_name}} after an unexpected interruption, whether it occurs during initial data clone or real-time replication.

## Recover PCSM during initial data clone

{{pcsm.full_name}} can interrupt because of various reasons. For example, it is restarted, abnormally exits or loses connection to the source or destination cluster for an extended time. In any of these cases you must restart the initial data clone.

### Symptoms

After subsequently starting the service, you may see such messages:

??? example "Sample error messages"

    ```{.text .no-copy}
    2026-06-02T10:43:46.854Z INF Found Recovery Data. Recovering... s=recovery
    Error: new server: recover Percona ClusterSync for MongoDB: recover: cannot resume: replication is not started or not resuming from failure
    2026-06-02T10:43:46.856Z FTL error="new server: recover Percona ClusterSync for MongoDB: recover: cannot resume: replication is not started or not resuming from failure"
    ```

### Recovery steps 

To recover PCSM, do the following:
{.power-number}

1. Stop every {{pcsm.short}} instance that uses the target. This includes standbys. If you use systemd, run this command on each instance host:

    ```{.bash data-prompt="$"}
    $ sudo systemctl stop pcsm
    ```

2. Set `PCSM_TARGET_URI` in your shell to the [target connection string](install/authentication.md#set-mongodb-connection-string-uri). Verify that the URI points to the intended target before you run reset:

    ```{.bash data-prompt="$"}
    $ pcsm reset --target "$PCSM_TARGET_URI"
    ```

    A successful reset reports `OK: reset all`. Reset connects to the target. The command deletes {{pcsm.short}} metadata collections. Application data stays on the target. That data includes documents from the interrupted clone.

    In version 1.2.0, `failDbs` is the default. The run fails in this mode if a target database the run needs already exists.

    !!! warning "Preserve target data before another run"
        `dropDbs` drops whole occupied target databases. `dropColls` drops existing selected target collections. Review [Choose a collision resolution](install/usage.md#choose-a-collision-resolution) before you remove target data or select a drop option.

3. Restart the {{pcsm.short}} instances. If you use systemd, run this command on each instance host:

    ```{.bash data-prompt="$"}
    $ sudo systemctl start pcsm
    ```

4. Start replication from the initial sync on the active instance. The example starts an unfiltered run with default options. Pass the intended filters and run options when your run requires them:

    ```{.bash data-prompt="$"}
    $ pcsm start
    $ pcsm status
    ```

    A response of `ok: true` acknowledges the start request. Check the status for `state: "failed"` and a collision error. If the run reports a collision, see [Recover from a namespace collision](#recover-from-a-namespace-collision).

## Recover from a namespace collision

A run fails with a namespace collision when the target already holds a database or collection that the run needs to write to. `pcsm status` shows `state: "failed"` and an error like this one:

```{.text .no-copy}
start clone: check target databases: namespace collision: target database "db1" already exists
```

What you do next depends on when and why the run failed:

| Failure | What to do |
|---|---|
| Collision at start, before the clone copies data | Nothing on the target has changed. Move or drop the data that is in the way, keeping what you need, or pick another [collision resolution](install/usage.md#choose-a-collision-resolution). Then run `pcsm start` again. |
| Collision during replication | Remove the reported target database (`failDbs`) or collection (`failColls`). Then run `pcsm resume --from-failure`, which replays the failed event. This works as long as the source oplog still covers the run's resume position. |
| With `failColls`, a collision on an empty collection that the run created right before {{pcsm.short}} crashed | Drop that collection. Then run `pcsm resume --from-failure`. |
| `Unauthorized` on `dropDatabase` | [Grant the `dropDatabase` privilege](install/authentication.md#grant-the-dropdatabase-privilege). Then run `pcsm start` again if the run failed at start, or `pcsm resume --from-failure` if it failed during replication. |
| A source rename moved a collection into the namespace filter (`failDbs`, `failColls`) | A resume replays the same rename and fails again, so you need a new run. Stop every {{pcsm.short}} instance, run [`pcsm reset`](pcsm-commands.md#reset), clean up the target, restart the {{pcsm.short}} instances, and run `pcsm start` on the active instance. |

## Recover PCSM during real-time replication

PCSM can successfully complete the initial data clone and then interrupt unexpectedly, during the real-time replication. The recovery steps differ depending on how PCSM stopped.

### Unexpected shutdown

If PCSM exits unexpectedly, restart the service with the same PCSM version. PCSM can resume replication from the last saved checkpoint. To change versions, follow the [PCSM upgrade procedure](upgrade.md#upgrade-pcsm).

!!! admonition "Version added: 1.2.0"

Checkpoint recovery also restores the run's saved tuning and any pending `pauseOnInitialSync` request. Changing tuning flags or environment variables before you restart doesn't affect the current run. See [Checkpoint recovery](high-availability.md#checkpoint-recovery).

??? example "Example logs"

    ```{.text .no-copy}
    2026-06-02T10:43:46.854Z INF Starting Cluster Replication s=pcsm
    2026-06-02T10:43:46.854Z DBG Change Replication is resuming s=repl
    2026-06-02T10:43:46.854Z INF Change Replication resumed op_ts=[1748887947,1] s=repl
    2026-06-02T10:43:46.856Z DBG Checkpoint saved s=checkpointing
    ```

### Replication fails while PCSM is running

The `pcsm` process is active but the replication may fail due to a temporary connection issue or other reasons. After you resolve the reason of failure (restore the connection), follow these steps to recover PCSM:


1. Check current replication status:

    ```{.bash data-prompt="$"}
    $ pcsm status
    ```

    ??? example "Sample output"
        
        ```{.text .no-copy}
         {
           "ok": false,
           "error": "change replication: bulk write: server selection error: context deadline exceeded, current topology: { Type: ReplicaSetNoPrimary, Servers: [{ Addr: sandra-xps15:28017, Type:          Unknown, Last error: dial tcp 127.0.1.1:28017: connect: connection refused }, ] }",
           "state": "failed",
           "info": "Failed",
           "nsCollisionResolution": "failDbs",
           "lagTimeSeconds": 140,
           "eventsRead": 2301,
           "eventsApplied": 2301,
           "lastReplicatedOpTime": {"ts": "1748889570.1", "isoDate": "2025-06-02T18:39:30Z"},
           "initialSync": {
             "clonedSizeBytes": 0,
             "completed": true,
             "cloneCompleted": true
           }
         }
        ```

2. Resume the replication from the last successful checkpoint:
    
    ```{.bash data-prompt="$"}
    $ pcsm resume --from-failure
    ```

3. Confirm that the replication has resumed:
   
    ```{.bash data-prompt="$"}
    pcsm status
    ```

    ??? example "Sample output after successful resume"
  
        ```{.text .no-copy}
        {
          "ok": true,
          "state": "running",
          "info": "Replicating Changes",
          "nsCollisionResolution": "failDbs",
          "lagTimeSeconds": 140,
          "eventsRead": 2301,
          "eventsApplied": 2301,
          "lastReplicatedOpTime": {"ts": "1748889570.1", "isoDate": "2025-06-02T18:39:30Z"},
          "initialSync": {
            "lagTimeSeconds": 140,
            "clonedSizeBytes": 0,
            "completed": true,
            "cloneCompleted": true
          }
        }
        ```

!!! note

    If replication still fails after using the `pcsm resume --from-failure`, even after you restored the connectivity, the target cluster availability or any other underlying issue, you'll need to start over. Refer to the [Recover PCSM during initial data clone](#recover-pcsm-during-initial-data-clone) section and reset the PCSM state to begin replication from scratch.
