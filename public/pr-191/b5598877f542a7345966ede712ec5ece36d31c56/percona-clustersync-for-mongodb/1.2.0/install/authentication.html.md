> For the complete documentation index, see [llms.txt](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/llms.txt).

# Configure authentication in MongoDB

Percona ClusterSync for MongoDB uses the authentication and authorization subsystem of MongoDB. This means that to authenticate Percona ClusterSync for MongoDB, you need to:

- [Create users in source and target cluster](#create-users)
- [Set a valid MongoDB connection string URI for source and target cluster](#set-mongodb-connection-string-uri)

## Create users

You need to create users in both source and target clusters. You will use these user credentials to create the MongoDB connection string URI.

1. Connect to the **source** cluster and run the following command:

   Note

   When the source is MongoDB Atlas, configure the database user using the Atlas UI, Atlas CLI, or Atlas Administration API.

   ```javascript
   db.getSiblingDB('admin').createUser({
     user: 'source',
     pwd: 'mys3cretpAss',
     roles: ['backup', 'clusterMonitor', 'readAnyDatabase'],
   });
   ```

1. Connect to the **target** cluster and run the following command:

   ```javascript
   db.getSiblingDB('admin').createUser({
      user: 'target',
      pwd: 'tops3cr3t',
      roles: ['restore', 'clusterMonitor', 'clusterManager', 'readWriteAnyDatabase'],
     });
   ```

   Starting with version 1.2.0, the target user also needs the `dropDatabase` privilege for the default collision resolution. See [Grant the `dropDatabase` privilege](#grant-the-dropdatabase-privilege).

## Grant the `dropDatabase` privilege

Version added: 1.2.0

With the `failDbs` (default) and `dropDbs` [collision resolutions](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/install/usage.md#choose-a-collision-resolution), PCSM sends [`dropDatabase`](https://www.mongodb.com/docs/manual/reference/command/dropDatabase/) commands to the target. Both do so when a database is dropped on the source, and `dropDbs` also does so to remove an occupied target database.

For collision checks and database drops, the target user needs these MongoDB actions:

- `listDatabases` and `listCollections` to check the target for collisions. The roles in the target user example already grant these actions. With custom roles, the run fails with `Unauthorized` if the target user lacks either action.
- `dropDatabase` on the target application databases that PCSM can drop with `failDbs` or `dropDbs`. The roles in the target user example don’t grant this action.

To grant `dropDatabase`, create a [custom role](https://www.mongodb.com/docs/manual/core/security-user-defined-roles/) and grant it to the target user:

```javascript
db.getSiblingDB('admin').createRole({
  role: 'pcsmDropDatabase',
  privileges: [{ resource: { db: '', collection: '' }, actions: ['dropDatabase'] }],
  roles: [],
});
db.getSiblingDB('admin').grantRolesToUser('target', ['pcsmDropDatabase']);
```

The empty `db` value grants the action on all application databases. This also covers a database that is created on the source after the run starts.

`failColls` and `dropColls` don’t require the `dropDatabase` action.

Note

PCSM doesn’t check for this privilege at start. Without it, the run fails with `Unauthorized` when it sends its first `dropDatabase`, which can be long after the start. See [Recover from a namespace collision](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/troubleshooting.md#recover-from-a-namespace-collision) for the fix.

## Privileges for Feature Compatibility Version (FCV) validation

Version added: 1.2.0

PCSM reads the FCV of the source and target clusters when it starts. The roles in the examples above already allow this. If you use custom roles, grant the following:

- **Replica sets:** the `getParameter` action on the cluster.
- **Sharded clusters:** the `find` action on the `admin.system.version` collection.

Without these privileges, PCSM cannot start and reports an authorization error.

## Set MongoDB connection string URI

Percona ClusterSync for MongoDB authenticates in source and target clusters using the MongoDB Connection string URI. It has the following format:

```text
mongodb://user:pwd@host1:port1,host2:port2,host3:port3/[authdb]?[options]
```

To connect PCSM to source and target MongoDB clusters, specify the MongoDB Connection string URI for the `PCSM_SOURCE_URI` and `PCSM_TARGET_URI` environment variables in its environment file.

When you [install PCSM from repositories](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/install/repos.md), the environment file is created for you. You can find it at the following path:

- for Debian and Ubuntu: `/etc/default/pcsm`
- for RHEL and derivatives: `/etc/sysconfig/pcsm`

### Example environment file

**Replica sets**

List all replica set members of the source and target clusters in the respective MongoDB connection string URIs to ensure PCSM can reach each of them:

```text
PCSM_SOURCE_URI="mongodb://source:mys3cretpAssword@mysource1:27017,mysource2:27017,mysource3:27017/"
PCSM_TARGET_URI="mongodb://target:tops3cr3t@mytarget1:27017,mytarget2:27017,mytarget3:27017/"
```

**Sharded clusters**

PCSM communicates with the clusters via `mongos`. Therefore, specify the hostname and port of the `mongos` instances of the source and target clusters in the respective MongoDB connection string URIs.

```text
PCSM_SOURCE_URI="mongodb://source-user:password@mongos-source1:27017/admin"
PCSM_TARGET_URI="mongodb://target-user:password@mongos-target1:27017/admin"
```

### Passwords with special characters

If the password includes special characters like `#`, `@`, `/` and so on, you must convert these characters using the [percent-encoding mechanism](https://datatracker.ietf.org/doc/html/rfc3986#section-2.1) when passing them to Percona ClusterSync for MongoDB. For example, the password `secret#pwd` should be passed as `secret%23pwd`.

### MongoDB connection string options

You can pass additional connection options to the MongoDB connection string. The string of options begins with the question mark (`?`).

Percona ClusterSync for MongoDB accepts the following authentication and TLS-related options:

| Option                          | Description                                                                                                                                                                  |
| ------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `appName`                       | Specifies the name of the application that is connecting to MongoDB. This name appears in the MongoDB logs and can be useful for identifying the source of connections.      |
| `replicaSet`                    | Specifies the name of the replica set if a `mongod` is a member of it.                                                                                                       |
| `authSource`                    | Specifies the database that contains the user’s credentials. Defaults to the database specified in the connection string. If not specified, defaults to the `admin` database |
| `authMechanism`                 | Specifies the authentication mechanism to use. Common values include: SCRAM-SHA-1, SCRAM-SHA-256, MONGODB-X509, GSSAPI, PLAIN, and MONGODB-AWS.                              |
| `authMechanismProperties`       | Specifies additional properties for the authentication mechanism. Format is `key=value` pairs separated by commas.                                                           |
| `gssapiServiceName`             | Specifies the service name to use for GSSAPI authentication. Defaults to “mongodb”.                                                                                          |
| `tls`                           | Enables TLS/SSL for the connection. Use this option instead of the deprecated `ssl` option.                                                                                  |
| `ssl`                           | (Deprecated) Enables SSL for the connection. Use `tls` instead.                                                                                                              |
| `tlsCertificateKeyFile`         | Specifies the path to the client certificate and private key file for TLS/SSL connections.                                                                                   |
| `tlsCertificateKeyFilePassword` | Specifies the password for the client certificate key file if it is encrypted.                                                                                               |
| `tlsCAFile`                     | Specifies the path to the CA certificate file for TLS/SSL connections.                                                                                                       |
| `tlsAllowInvalidCertificates`   | Allows connections to servers with invalid certificates. Not recommended for production use.                                                                                 |
| `tlsAllowInvalidHostnames`      | Allows connections to servers with invalid hostnames. Not recommended for production use.                                                                                    |
| `tlsInsecure`                   | Disables certificate validation. Not recommended for production use.                                                                                                         |

## Next steps

[Start PCSM](https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/install/start-pcsm.md)
