> For the complete documentation index, see [llms.txt](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/llms.txt).

# Upgrade Percona ClusterSync for MongoDB

Upgrading Percona ClusterSync for MongoDB (PCSM) requires stopping every instance, resetting the stored replication state, and starting the upgraded instances. If synchronization was in progress, plan for a new run and a full initial clone.

## Before you start

1. Check your current PCSM version:

   ```bash
   $ pcsm version
   ```

1. Read the [release notes](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/release-notes.md) for the target version and any versions you skip.

1. Save the source and target connection settings, namespace filters, and other run options. You need these settings if you start a new run after the upgrade.

1. If you upgrade to version 1.2.0 or later and use `failDbs` (the default) or `dropDbs`, check that the target user can drop databases. See [Grant the `dropDatabase` privilege](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/install/authentication.md#grant-the-dropdatabase-privilege).

## Upgrade PCSM

To upgrade:

1. Stop all PCSM instances that use the target cluster, including standbys. For a systemd service, run the following command on each PCSM host:

   ```bash
   $ sudo systemctl stop pcsm
   ```

   For containers or manually started processes, stop every instance using your deployment’s process manager. Prevent automatic restarts until the reset completes.

1. Install the new PCSM version using your installation method: [packages](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/install/repos.md), [Docker](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/install/docker.md), [binary tarballs](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/install/tarball.md), or [source](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/install/source.md). Check that package installation has left all PCSM instances stopped.

   For Docker, pull the new image and keep the server containers stopped. In the next step, run the `reset` subcommand in a temporary container using the new image and your existing network and TLS settings.

1. Use the new PCSM version to [reset the stored state](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/pcsm-commands.md#reset) on the target cluster:

   ```bash
   $ pcsm reset --target "<target-mongodb-uri>"
   ```

   Replace `<target-mongodb-uri>` with your target connection string. Wait for the reset to succeed before starting any instance.

1. [Start the upgraded instances](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/install/start-pcsm.md) with the connection settings you saved. If the previous synchronization was finalized, leave PCSM idle until the next migration.

1. If synchronization was in progress, [start a new run](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/install/usage.md#start-the-replication) with the saved namespace filters and run options. In a high-availability deployment, send the command to the active instance.

   Check target data before starting a new run

   Resetting PCSM state leaves copied data on the target. In version 1.2.0 or later, the default resolution fails if a target database the run needs already exists. Use an empty target or choose a [collision resolution](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/install/usage.md#choose-a-collision-resolution) after reviewing what it can delete. `dropColls` can replace selected collections, and `dropDbs` can delete entire occupied databases. In versions 1.0.0 and 1.1.0, a new run drops and recreates selected target collections.

   To overwrite the selected collections in version 1.2.0 or later, add `--ns-collision-resolution=dropColls` to your saved `pcsm start` command. Keep the original namespace filters and other run options. Use this example only for an unfiltered run:

   ```bash
   $ pcsm start --ns-collision-resolution=dropColls
   ```

1. Check `pcsm status` on the active instance to confirm the clone started. The `pcsm start` command can return success before the clone checks for collisions.
