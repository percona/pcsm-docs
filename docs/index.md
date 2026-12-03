# {{pcsm.full_name}} documentation

!!! note ""

    This is the documentation for the latest release, **{{pcsm.short}} {{release}}** ([Release Notes](https://docs.percona.com/percona-clustersync-for-mongodb/release-notes/{{release}}.html)).


--8<-- "pcsm-description.md"

[Get started :material-arrow-right:](https://docs.percona.com/percona-clustersync-for-mongodb/installation.html){.md-button}
[How {{pcsm.full_name}} works :material-arrow-right:](https://docs.percona.com/percona-clustersync-for-mongodb/intro.html){.md-button}

## Features

* **Data clone**: Copy existing data from a source MongoDB deployment to a target deployment.
* **Real-time replication**: After the initial clone, {{pcsm.short}} uses MongoDB [change streams :octicons-link-external-16:](https://mongodb.com/docs/manual/changeStreams/) to track changes on the source and apply them to the target in real time.
* **Namespace filtering**: Choose which databases and collections to include or exclude.
* **Automatic index management**: {{pcsm.short}} creates indexes on the target and restores their unique, hidden, and TTL settings during finalization. See [Index handling](https://docs.percona.com/percona-clustersync-for-mongodb/intro.html#index-handling).
* **Sharded cluster support**: Replicate from a sharded cluster to another sharded cluster or to a replica set. See [Sharding support](https://docs.percona.com/percona-clustersync-for-mongodb/sharding.html).
* **Cross-version replication**: Replicate between deployments running the same supported MongoDB major version or along selected upgrade paths, such as 6.0 to 8.0. See [Cross-version replication](https://docs.percona.com/percona-clustersync-for-mongodb/version-compatibility.html).
* **Multiple targets**: Run several {{pcsm.short}} instances against one source to replicate different namespaces to different target clusters. See [Replicate from one source to multiple targets](https://docs.percona.com/percona-clustersync-for-mongodb/multiple-targets.html).
* **High availability**: Run two or more {{pcsm.short}} instances for the same source and target. If the active instance fails during replication after the initial clone, a standby takes over and resumes from the last checkpoint. See [High availability](https://docs.percona.com/percona-clustersync-for-mongodb/high-availability.html).
* **Replication control**: Use `pcsm` commands or the [HTTP API](https://docs.percona.com/percona-clustersync-for-mongodb/api.html) to start, pause, resume, and finalize replication, and to check its status.
* **Monitoring**: {{pcsm.short}} exposes Prometheus metrics that you can view in [Percona Monitoring and Management](https://docs.percona.com/percona-clustersync-for-mongodb/pmm-setup.html) or any Prometheus-compatible tool.

## Why you need PCSM

Benefit from {{pcsm.full_name}} in the following use cases:

* **Data migration**:

    {{pcsm.short}} simplifies the process of migrating data between clusters, moving to a different vendor, or transitioning from cloud to on-premises.

* **Global data distribution**:

    Synchronize data across geographically distributed clusters to improve data access speed and reduce latency for users in different regions.

* **Testing and development**:

    Keep a test or development cluster in sync with the production cluster to ensure accurate testing and debugging without affecting live data.

* **Hybrid cloud deployments**:

    Synchronize data between on-premises clusters and cloud clusters, enabling hybrid cloud strategies.
