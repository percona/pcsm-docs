# {{pcsm.full_name}} documentation

!!! note ""

    This is the documentation for the latest release, **{{pcsm.short}} {{release}}** ([Release Notes](release-notes/{{release}}.md)).


--8<-- "pcsm-description.md"

[Get started :material-arrow-right:](installation.md){.md-button}
[How {{pcsm.full_name}} works :material-arrow-right:](intro.md){.md-button}

## Features

* **Data clone**: Transfer existing data from a source MongoDB to a target MongoDB deployment.
* **Real-time replication**: {{pcsm.full_name}} uses MongoDB [change streams :octicons-link-external-16:](https://mongodb.com/docs/manual/changeStreams/) to track changes in your source cluster and replicate them to target in real time.
* **Namespace filtering**: Specify which databases and collections to include or exclude.
* **Automatic index management**: Ensure necessary indexes are created on the target.
* **HTTP API**: Start, finalize, pause, resume, and check replication status via HTTP endpoints.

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
