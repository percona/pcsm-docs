# Upgrade Percona ClusterSync for MongoDB

Upgrading Percona ClusterSync for MongoDB (PCSM) requires stopping every instance, resetting the stored replication state, and starting the upgraded instances. If synchronization was in progress, plan for a new run and a full initial clone.

## Before you start

1. Check your current PCSM version:

    ```{.bash data-prompt="$"}
    $ pcsm version
    ```

2. Read the [release notes](release-notes.md) for the target version and any versions you skip.
3. Save the source and target connection settings, namespace filters, and other run options. You need these settings if you start a new run after the upgrade.
4. If you upgrade to version 1.2.0 or later and use `failDbs` (the default) or `dropDbs`, check that the target user can drop databases. See [Grant the `dropDatabase` privilege](install/authentication.md#grant-the-dropdatabase-privilege).

<a id="upgrade-from-pcsm-earlier-than-100"></a>
<a id="upgrade-from-pcsm-100-or-later"></a>

## Upgrade PCSM

To upgrade:
{.power-number}

1. Stop all PCSM instances that use the target cluster, including standbys. For a systemd service, run the following command on each PCSM host:

    ```{.bash data-prompt="$"}
    $ sudo systemctl stop pcsm
    ```

    For containers or manually started processes, stop every instance using your deployment's process manager. Prevent automatic restarts until the reset completes.

2. Install the new PCSM version using your installation method: [packages](install/repos.md), [Docker](install/docker.md), [binary tarballs](install/tarball.md), or [source](install/source.md). Check that package installation has left all PCSM instances stopped.

    For Docker, pull the new image and keep the server containers stopped. In the next step, run the `reset` subcommand in a temporary container using the new image and your existing network and TLS settings.

3. Use the new PCSM version to [reset the stored state](pcsm-commands.md#reset) on the target cluster:

    ```{.bash data-prompt="$"}
    $ pcsm reset --target "<target-mongodb-uri>"
    ```

    Replace `<target-mongodb-uri>` with your target connection string. Wait for the reset to succeed before starting any instance.

4. [Start the upgraded instances](install/start-pcsm.md) with the connection settings you saved. If the previous synchronization was finalized, leave PCSM idle until the next migration.
5. If synchronization was in progress, [start a new run](install/usage.md#start-the-replication) with the saved namespace filters and run options. In a high-availability deployment, send the command to the active instance.

    !!! warning "Check target data before starting a new run"

        Resetting PCSM state leaves copied data on the target. In version 1.2.0 or later, the default resolution fails if a target database the run needs already exists. Use an empty target or choose a [collision resolution](install/usage.md#choose-a-collision-resolution) after reviewing what it can delete. `dropColls` can replace selected collections, and `dropDbs` can delete entire occupied databases. In versions 1.0.0 and 1.1.0, a new run drops and recreates selected target collections.

    To overwrite the selected collections in version 1.2.0 or later, add `--ns-collision-resolution=dropColls` to your saved `pcsm start` command. Keep the original namespace filters and other run options. Use this example only for an unfiltered run:

    ```{.bash data-prompt="$"}
    $ pcsm start --ns-collision-resolution=dropColls
    ```

6. Check `pcsm status` on the active instance to confirm the clone started. The `pcsm start` command can return success before the clone checks for collisions.
