> For the complete documentation index, see [llms.txt](https://docs.percona.com/percona-clustersync-for-mongodb/1.3.0/llms.txt).

# Troubleshooting guide

This guide helps you recover Percona ClusterSync for MongoDB after an unexpected interruption, whether it occurs during initial data clone or real-time replication.

## Recover PCSM during initial data clone

Percona ClusterSync for MongoDB can interrupt because of various reasons. For example, it is restarted, abnormally exits or loses connection to the source or destination cluster for an extended time. In any of these cases you must restart the initial data clone.

### Symptoms

After subsequently starting the service, you may see such messages:

Sample error messages

```text
2026-06-02T10:43:46.854Z INF Found Recovery Data. Recovering... s=recovery
Error: new server: recover Percona ClusterSync for MongoDB: recover: cannot resume: replication is not started or not resuming from failure
2026-06-02T10:43:46.856Z FTL error="new server: recover Percona ClusterSync for MongoDB: recover: cannot resume: replication is not started or not resuming from failure"
```

### Recovery steps

To recover PCSM, do the following:

1. Stop the `pcsm` service:

   ```bash
   $ sudo systemctl stop pcsm
   ```

1. Reset the PCSM state with the following command and pass the connection string URL to the target deployment:

   ```bash
   $ pcsm reset --target <target-mongodb-uri>
   ```

   The command does the following:

   - Connects to the target MongoDB deployment
   - Deletes the metadata collections
   - Restores the `pcsm` service from the `failed` state

   The reset doesn’t remove the application data that the interrupted clone copied to the target. Starting with version 1.2.0, the next run fails by default if those target databases still exist. Clean up the target before you start, or start with `dropDbs` or `dropColls` once you know what they delete. See [Choose a collision resolution](https://docs.percona.com/percona-clustersync-for-mongodb/1.3.0/install/usage.md#choose-a-collision-resolution).

1. Restart `pcsm`

   ```bash
   $ sudo systemctl start pcsm
   ```

1. Start data replication from scratch:

   ```bash
   $ pcsm start
   ```

## Recover from a namespace collision

A run fails with a namespace collision when the target already holds a database or collection that the run needs to write to. `pcsm status` shows `state: "failed"` and an error like this one:

```text
start clone: check target databases: namespace collision: target database "db1" already exists
```

What you do next depends on when and why the run failed:

| Failure                                                                                             | What to do                                                                                                                                                                                                                                                                                                  |
| --------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Collision at start, before the clone copies data                                                    | Nothing on the target has changed. Move or drop the data that is in the way, keeping what you need, or pick another [collision resolution](https://docs.percona.com/percona-clustersync-for-mongodb/1.3.0/install/usage.md#choose-a-collision-resolution). Then run `pcsm start` again.                     |
| Collision during replication                                                                        | Remove the reported target database (`failDbs`) or collection (`failColls`). Then run `pcsm resume --from-failure`, which replays the failed event. This works as long as the source oplog still covers the run’s resume position.                                                                          |
| With `failColls`, a collision on an empty collection that the run created right before PCSM crashed | Drop that collection. Then run `pcsm resume --from-failure`.                                                                                                                                                                                                                                                |
| `Unauthorized` on `dropDatabase`                                                                    | [Grant the `dropDatabase` privilege](https://docs.percona.com/percona-clustersync-for-mongodb/1.3.0/install/authentication.md#grant-the-dropdatabase-privilege). Then run `pcsm start` again if the run failed at start, or `pcsm resume --from-failure` if it failed during replication.                   |
| A source rename moved a collection into the namespace filter (`failDbs`, `failColls`)               | A resume replays the same rename and fails again, so you need a new run. Stop every PCSM instance, run [`pcsm reset`](https://docs.percona.com/percona-clustersync-for-mongodb/1.3.0/pcsm-commands.md#reset), clean up the target, restart the PCSM instances, and run `pcsm start` on the active instance. |

## Recover PCSM during real-time replication

PCSM can successfully complete the initial data clone and then interrupt unexpectedly, during the real-time replication. The recovery steps differ depending on how PCSM stopped.

### Unexpected shutdown

If PCSM exits unexpectedly, restart the service with the same PCSM version. PCSM can resume replication from the last saved checkpoint. To change versions, follow the [PCSM upgrade procedure](https://docs.percona.com/percona-clustersync-for-mongodb/1.3.0/upgrade.md#upgrade-pcsm).

Version added: 1.2.0

Checkpoint recovery also restores the run’s saved tuning and any pending `pauseOnInitialSync` request. Changing tuning flags or environment variables before you restart doesn’t affect the current run. See [Checkpoint recovery](https://docs.percona.com/percona-clustersync-for-mongodb/1.3.0/high-availability.md#checkpoint-recovery).

Example logs

```text
2026-06-02T10:43:46.854Z INF Starting Cluster Replication s=pcsm
2026-06-02T10:43:46.854Z DBG Change Replication is resuming s=repl
2026-06-02T10:43:46.854Z INF Change Replication resumed op_ts=[1748887947,1] s=repl
2026-06-02T10:43:46.856Z DBG Checkpoint saved s=checkpointing
```

### Replication fails while PCSM is running

The `pcsm` process is active but the replication may fail due to a temporary connection issue or other reasons. After you resolve the reason of failure (restore the connection), follow these steps to recover PCSM:

1. Check current replication status:

   ```bash
   $ pcsm status
   ```

   Sample output

   ```text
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

1. Resume the replication from the last successful checkpoint:

   ```bash
   $ pcsm resume --from-failure
   ```

1. Confirm that the replication has resumed:

   ```bash
   pcsm status
   ```

   Sample output after successful resume

   ```text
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

Note

If replication still fails after using the `pcsm resume --from-failure`, even after you restored the connectivity, the target cluster availability or any other underlying issue, you’ll need to start over. Refer to the [Recover PCSM during initial data clone](#recover-pcsm-during-initial-data-clone) section and reset the PCSM state to begin replication from scratch.
