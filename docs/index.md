# {{pcsm.full_name}} documentation

!!! note ""

    This is the documentation for the latest release, **{{pcsm.short}} {{release}}** ([Release Notes](https://docs.percona.com/percona-clustersync-for-mongodb/release-notes/{{release}}.md)).


--8<-- "pcsm-description.md"

[Get started :material-arrow-right:](https://docs.percona.com/percona-clustersync-for-mongodb/installation.md){.md-button}
[How {{pcsm.full_name}} works :material-arrow-right:](https://docs.percona.com/percona-clustersync-for-mongodb/intro.md){.md-button}

## Features

* **Data clone**: Copy existing data from a source MongoDB deployment to a target deployment.
* **Real-time replication**: After the initial clone, {{pcsm.short}} uses MongoDB [change streams :octicons-link-external-16:](https://mongodb.com/docs/manual/changeStreams/) to track changes on the source and apply them to the target in real time.
* **Namespace filtering**: Choose which databases and collections to include or exclude.
* **Automatic index management**: {{pcsm.short}} creates indexes on the target and restores their unique, hidden, and TTL settings during finalization. See [Index handling](https://docs.percona.com/percona-clustersync-for-mongodb/intro.md#index-handling).
* **Sharded cluster support**: Replicate from a sharded cluster to another sharded cluster or to a replica set. See [Sharding support](https://docs.percona.com/percona-clustersync-for-mongodb/sharding.md).
* **Cross-version replication**: Replicate between deployments running the same supported MongoDB major version or along selected upgrade paths, such as 6.0 to 8.0. See [Cross-version replication](https://docs.percona.com/percona-clustersync-for-mongodb/version-compatibility.md).
* **Multiple targets**: Run several {{pcsm.short}} instances against one source to replicate different namespaces to different target clusters. See [Replicate from one source to multiple targets](https://docs.percona.com/percona-clustersync-for-mongodb/multiple-targets.md).
* **High availability**: Run two or more {{pcsm.short}} instances for the same source and target. If the active instance fails during replication after the initial clone, a standby takes over and resumes from the last checkpoint. See [High availability](https://docs.percona.com/percona-clustersync-for-mongodb/high-availability.md).
* **Replication control**: Use `pcsm` commands or the [HTTP API](https://docs.percona.com/percona-clustersync-for-mongodb/api.md) to start, pause, resume, and finalize replication, and to check its status.
* **Monitoring**: {{pcsm.short}} exposes Prometheus metrics that you can view in [Percona Monitoring and Management](https://docs.percona.com/percona-monitoring-and-management/3/index.html) or any Prometheus-compatible tool.

## Why you need PCSM

Use {{pcsm.full_name}} for these tasks:

* **Data migration**:

    Clone and synchronize data from MongoDB Atlas, MongoDB Enterprise Advanced, or MongoDB Community to Percona Server for MongoDB, including migrations from the cloud to on-premises infrastructure. See [supported MongoDB deployments](deployment.md).

* **Major version upgrades**:

    Replicate data to a cluster running a [supported newer MongoDB major version](version-compatibility.md#version-compatibility-matrix), such as from 6.0 to 8.0, and switch over when you're ready.

* **Topology changes**:

    Move data from a sharded cluster to a replica set or to a sharded cluster with a different number of shards.

* **Data splitting**:

    Replicate different databases or collections from one source cluster to [separate target clusters](multiple-targets.md).

* **Global data distribution**:

    Replicate data to target clusters in other regions so users can access a copy closer to them.

* **Testing and development**:

    Keep a test or development cluster in sync with production so you can test and debug against current data without modifying production data.

* **Hybrid cloud deployments**:

    Replicate data from an on-premises source to a cloud target, or from a cloud source to an on-premises target. In either case, the target runs Percona Server for MongoDB.
