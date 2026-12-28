# Run {{pcsm.full_name}} in Docker

You can run {{pcsm.full_name}} as a Docker container. This is useful for such use cases:

* you want to try out {{pcsm.full_name}} quickly without complex setup
* your MongoDB clusters also run in Docker 
* you want to isolate {{pcsm.full_name}} in a containerized environment.

Docker images of {{pcsm.full_name}} are hosted publicly on [Docker Hub :octicons-link-external-16:](https://hub.docker.com/r/percona/percona-clustersync-mongodb).

For more information about using Docker, see the [Docker Docs :octicons-link-external-16:](https://docs.docker.com/).

Make sure that you are using the latest version of Docker. The ones provided via apt and yum may be outdated and cause errors.

By default, Docker will pull the image from Docker Hub if it is not available locally.

## Prerequisites

1. You need to either deploy MongoDB or Percona Server for MongoDB as your source and target clusters or use existing deployments. Both clusters can run in Docker containers, on virtual machines, or in cloud environments. 

2. The {{pcsm.short}} container must be able to reach all nodes in both source and target MongoDB clusters over the network. This includes:

    * All replica set members that can become primary
    * The `mongos` nodes in source and target clusters 

3. Create users in both source and target clusters with appropriate permissions for authentication. 

    For example, to create a user for {{pcsm.short}} in Percona Server for MongoDB running in Docker, use the following command, replacing `psmdb` with your container name, `source` with the username and `mys3cretpAss` with the password:

    ```bash
    docker exec -it psmdb mongosh --eval '
    db.getSiblingDB("admin").createUser({
      user: "source",
      pwd: "mys3cretpAss",
      roles: ["backup", "clusterMonitor", "readAnyDatabase"]
    });'
    ```

    See [Configure authentication](authentication.md) for details.

4. Your source cluster has some data to verify the replication.

## Deploy source and target clusters

In this example configuration we spin up single-node replica sets in Docker containers named `psmdb-source` and `psmdb-target`, respectively.

In production, use the minimum recommended [three member replica sets](https://www.mongodb.com/docs/manual/core/replica-set-architecture-three-members/).

Skip this section if you already have source and target clusters.

The sample containers start without access control. Use deployments with authorization enabled to verify the source and target permissions.

1. Create a Docker network:

    ```{.bash data-prompt="$"}
    $ docker network create mymongo
    ```

2. Start Percona Server for MongoDB containers

    * Start the container for the source replica set:

       ```bash
       docker run -d \
         --name psmdb-source \
         --net mymongo \
         -p 27017:27017 \
         percona/percona-server-mongodb:8.0 \
         mongod --replSet rs1 --bind_ip_all
       ```

    * Start the container for the target replica set and map a different port:

       ```bash
       docker run -d \
         --name psmdb-target \
         --net mymongo \
         -p 27018:27017 \
         percona/percona-server-mongodb:8.0 \
         mongod --replSet rs2 --bind_ip_all
       ```    

2. Initialize replica sets:

    For the source:

    ```bash
    docker exec -it psmdb-source mongosh --eval 'rs.initiate({
      _id: "rs1",
      members: [{ _id: 0, host: "psmdb-source:27017" }]
    })'
    ```

    For the target:

    ```bash
    docker exec -it psmdb-target mongosh --eval 'rs.initiate({
      _id: "rs2",
      members: [{ _id: 0, host: "psmdb-target:27017" }]
    })'
    ```

3. Verify that your replica sets are initialized and running:

    ```{.bash data-prompt="$"}
    docker exec -it psmdb-source mongosh --eval 'rs.status()'
    docker exec -it psmdb-target mongosh --eval 'rs.status()'
    ```

4. Create a user for {{pcsm.full_name}} on the source:

    ```bash
    docker exec -it psmdb-source mongosh --eval '
    db.getSiblingDB("admin").createUser({
      user: "source",
      pwd: "mys3cretpAss",
      roles: ["backup", "clusterMonitor", "readAnyDatabase"]
    });'
    ```

5. Open `mongosh` in the target container:

    ```bash
    docker exec -it psmdb-target mongosh
    ```

    If the target enforces authorization, authenticate with an account that can manage users and roles.

    If the `target` user does not exist, create the user in `mongosh`:

    ```javascript
    const admin = db.getSiblingDB("admin")
    admin.createUser({
      user: "target",
      pwd: passwordPrompt(),
      roles: ["restore", "clusterMonitor", "clusterManager", "readWriteAnyDatabase"]
    })
    ```

    If the `target` user exists, update its roles instead. Use the password for that account in the target URI.

## Start {{pcsm.full_name}} 

For `failDbs` (the default) and `dropDbs`, follow [Grant the `dropDatabase` privilege](authentication.md#grant-the-dropdatabase-privilege) before you start the container. Grant `dropDatabase` only on target databases the migration may drop. The linked example grants the action on all application databases. The `failColls` and `dropColls` modes don't require this extra grant.

Start the {{pcsm.short}} container with connection strings from environment variables or command-line flags:

=== "Environment variables"

    Use the `PCSM_SOURCE_URI` and `PCSM_TARGET_URI` environment variables:

    ```{.bash data-prompt="$"}
    $ docker run --name pcsm1 --network mymongo -d \
        -e PCSM_SOURCE_URI="mongodb://<source-user>:<source-password>@psmdb-source:27017" \
        -e PCSM_TARGET_URI="mongodb://<target-user>:<target-password>@psmdb-target:27017" \
        percona/percona-clustersync-mongodb:latest
    ```

    Replace `<source-user>:<source-password>` and `<target-user>:<target-password>` with the credentials of the users you created for `pcsm` process in the source and target clusters.

=== "Command-line flags"

    Pass the `--source` and `--target` flags directly:

    ```{.bash data-prompt="$"}
    $ docker run --name pcsm1 --network mymongo -d \
        percona/percona-clustersync-mongodb:latest \
        --source "mongodb://<source-user>:<source-password>@psmdb-source:27017" \
        --target "mongodb://<target-user>:<target-password>@psmdb-target:27017"
    ```

    Replace `<source-user>:<source-password>` and `<target-user>:<target-password>` with the credentials of the users you created for `pcsm` process in the source and target clusters.

??? tip "Additional options"

    You can combine environment variables with command-line flags. Replace `<source-password>` and `<target-password>` with the passwords for the `source` and `target` users. [Percent-encode special characters](authentication.md#passwords-with-special-characters) in both passwords before substitution. `psmdb-source` and `psmdb-target` are the container names on the `mymongo` Docker network:

    ```{.bash data-prompt="$"}
    $ docker run --name pcsm1 --network mymongo -d \
        -e PCSM_SOURCE_URI="mongodb://source:<source-password>@psmdb-source:27017/?authSource=admin" \
        -e PCSM_TARGET_URI="mongodb://target:<target-password>@psmdb-target:27017/?authSource=admin" \
        -e PCSM_LISTEN_HOST=0.0.0.0 \
        -p 127.0.0.1:2242:2242 \
        percona/percona-clustersync-mongodb:latest \
        --port 2242 \
        --log-level debug
    ```

    See [startup configuration](parameters.md) for all available options.

2. Check the initial status of {{pcsm.short}}:

    ```{.bash data-prompt="$"}
    $ docker exec -it pcsm1 pcsm status
    ```

    The status should be `idle`, indicating {{pcsm.short}} is ready to accept requests.


## Run {{pcsm.short}}

1. Start the replication process:

    ```bash
    docker exec -it pcsm1 pcsm start
    ```

2. Monitor replication by checking the status:

    ```bash
    docker exec -it pcsm1 pcsm status
    ```

3. View logs to monitor activity:

    ```{.bash data-prompt="$"}
    $ docker logs -f pcsm1
    ```

4. Finalize the replication when you no longer need it:

    ```bash
    docker exec -it pcsm1 pcsm finalize
    ```

    Run `docker exec -it pcsm1 pcsm status` to confirm that `state` reaches `finalized`. Verify that the target contains the expected documents.

    !!! note
        This is a one-time operation. You cannot restart the replication after you finalized it. If you run the `start` command, {{pcsm.short}} starts the replication anew, with the initial sync. Starting with version 1.2.0, this new run fails by default because the target databases already exist. See [Choose a collision resolution](usage.md#choose-a-collision-resolution). 

## Next steps

[Use {{pcsm.full_name}} :material-arrow-right:](usage.md){.md-button}
