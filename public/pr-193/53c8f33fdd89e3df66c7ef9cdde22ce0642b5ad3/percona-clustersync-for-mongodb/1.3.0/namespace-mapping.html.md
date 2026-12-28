> For the complete documentation index, see [llms.txt](https://docs.percona.com/percona-clustersync-for-mongodb/1.3.0/llms.txt).

# Namespace mapping

Version added: 1.2.0

By default, PCSM writes each source database to a database with the same name on the target. With namespace mapping, you can replicate a source database under a different name. This helps in a partial migration where the target already uses the source’s database names.

The mapping works at the database level. Collection names stay the same, and any database you don’t map keeps its name.

Warning

Make sure every PCSM instance runs version 1.2.0 or later before you start. A 1.1.0 server ignores `namespaceMapping` and starts the run with the original database names. In a high availability deployment, keep all instances on the same version until the migration is finalized.

You set the mapping when you start the run, and you can’t change it afterwards. PCSM stores the mapping with the run, so it survives a pause and resume as well as an HA failover.

## Map a database

To replicate `dbA.orders` into `dbB.orders`, start the run like this:

**Command line**

```bash
pcsm start --include-namespaces "dbA.orders" --namespace-mapping "dbA=dbB"
```

**HTTP API**

```bash
curl -X POST http://localhost:2242/start \
  -H 'Content-Type: application/json' \
  --data '{"includeNamespaces":["dbA.orders"],"namespaceMapping":{"dbA":"dbB"}}'
```

Namespace filters always match source names. That’s why the filter above says `dbA.orders` and not `dbB.orders`. PCSM clones the collection into `dbB.orders` and applies all later changes there. If someone drops `dbA` on the source after the clone, `failDbs` (the default) and `dropDbs` drop the entire target database `dbB` that the run uses, even though the filter selects only `dbA.orders`. See [Source database drops](https://docs.percona.com/percona-clustersync-for-mongodb/1.3.0/install/usage.md#source-database-drops) for how each collision resolution handles the drop.

## Map several databases

Repeat the flag or separate the pairs with commas. Both commands below do the same thing:

```bash
pcsm start --namespace-mapping "dbA=dbB" --namespace-mapping "dbC=dbD"
pcsm start --namespace-mapping "dbA=dbB,dbC=dbD"
```

If a database name contains `,` or `=`, set the mapping in the `/start` request body. The command line can’t express those names.

## Check the mapping

To confirm the mapping in use, look for `namespaceMapping` in the [`GET /status`](https://docs.percona.com/percona-clustersync-for-mongodb/1.3.0/api.md#get-status) response:

```json
{ "namespaceMapping": { "dbA": "dbB" } }
```

## Mapping rules

PCSM checks the mapping at start. If an entry breaks one of these rules, nothing starts and the response is `{"ok": false}` with the reason in `error`:

- Each entry maps one database name to another. Collection names and patterns such as `dbA.*` are not accepted.
- A database name is 1 to 63 bytes long. A source name can’t contain NUL, `/`, `\`, `.`, a space, `"`, `$`, or `*`. A target name also can’t contain `<`, `>`, `:`, `|`, or `?`.
- The target can’t be `admin`, `config`, `local`, or `percona_clustersync_mongodb`, in any letter case.
- Two source databases can’t map to the same target. PCSM ignores letter case when it compares targets.
- The namespace filter must select at least part of every source database you map.

Some entries look odd but are accepted:

- Mapping a database to itself changes nothing.
- If the same source database appears more than once, the last entry wins.
- Mappings don’t chain. With `dbA=dbB` and `dbB=dbC`, PCSM writes `dbA` to `dbB` and `dbB` to `dbC`.

In the request body, `namespaceMapping` must be a JSON object with string values. Leave the field out or send `{}` to run without a mapping. For anything else, such as `null` or a non-string value, PCSM returns HTTP `400` with the reason in the response.

## Mapping failures and recovery

Two problems can pass the start checks and fail the run later.

**Mapping collision.** Two source databases in the same run end up on the same target database. This happens when you map `dbA=dbB` and the run also replicates a source database named `dbB` that you didn’t map. The run fails before the second database writes anything to the target. Dropping the target database doesn’t fix it. Separate the two databases instead: map the second one as well, for example `dbA=dbB,dbB=dbC`, or exclude it with the namespace filter.

**Target namespace too long.** A longer database name makes the full `database.collection` name longer on the target than on the source. MongoDB allows up to 255 bytes, or 235 bytes for a sharded collection on a sharded target. Whether a name fits depends on the collection name too, so PCSM can’t catch this at start. The run fails before it sends the command with the oversized name, and the error contains `invalid namespace mapping`.

What you do next depends on when the run failed:

| When the run fails                                                                     | What to do                                                                                                                                                                                                                                                                                                                                                                                                    |
| -------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Before the initial clone copies data                                                   | `/start` still returns `{"ok": true}`, so check `GET /status` for the failure. Fix the mapping or the namespace filter and start the run again.                                                                                                                                                                                                                                                               |
| After some data was copied, with `initialSync.cloneCompleted` still `false`            | Sharding a source collection during the clone can reduce the target namespace length limit from 255 to 235 bytes. Correct the mapping or filter, clean up the partial copy and start a new run.                                                                                                                                                                                                               |
| During change replication, including catch-up (`initialSync.cloneCompleted` is `true`) | `pcsm resume --from-failure` replays the same event and fails again. Stop every PCSM instance and [reset the stored state](https://docs.percona.com/percona-clustersync-for-mongodb/1.3.0/high-availability.md#reset-ha-state). Clean up the data the failed run left on the target, including the old copy if you change the mapping. Restart PCSM and start a new run with the corrected mapping or filter. |

## Next steps

- [Use Percona ClusterSync for MongoDB](https://docs.percona.com/percona-clustersync-for-mongodb/1.3.0/install/usage.md)
- [PCSM HTTP API](https://docs.percona.com/percona-clustersync-for-mongodb/1.3.0/api.md)
