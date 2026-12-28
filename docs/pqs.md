# Migrate Persistent Query Settings

Percona ClusterSync for MongoDB doesn't automatically migrate [Persistent Query 
Settings (PQS)](reference/glossary.md#persistent-query-settings). If you have Persistent Query 
Settings defined on your source cluster, you must manually migrate them from the source to the target cluster after the replication is complete and you have [finalized](install/usage.md#finalize-the-replication) it. With this post-migration step you ensure consistent query performance.

!!! note "For source and target clusters of version 8.0 and above"

    The procedure in this document applies only to source and target clusters running MongoDB version 8.0 and above, as persistent query settings were introduced starting with MongoDB 8.0.

Use the following procedure to manually migrate your [Persistent Query Settings](reference/glossary.md#persistent-query-settings) to the destination cluster:

You'll need to:

1. [Export Persistent Query Settings from the source cluster](#export-persistent-query-settings-from-the-source-cluster)
2. [Import Persistent Query Settings to the destination cluster](#import-persistent-query-settings-to-the-destination-cluster)

## Export Persistent Query Settings from the source cluster

1. Connect to the source cluster with `mongosh`. Print all entries from `$querySettings` as an Extended JSON array:

    ```javascript
    print(EJSON.stringify(db.aggregate([{ $querySettings: {} }]).toArray(), null, 2))
    ```

2. Copy the output array. You will use this data in the next step. If an array is empty, it means that you have not defined any query settings.

    The output will look similar to this structure:

    ```json
    [
      {
        "queryShapeHash": "7EF99ED4856D6DDF6224F8A728E553ECF016C9D1520BF921277A5D2B6618D125",
        "representativeQuery": {
          "find": "products",
          "filter": { "category": "example" },
          "$db": "inventoryDB"
        },
        "settings": {
          "indexHints": [
            {
              "ns": { "db": "inventoryDB", "coll": "products" },
              "allowedIndexes": ["category_index"]
            }
          ]
        }
      }
    ]
    ```

## Import Persistent Query Settings to the destination cluster

For each query setting object you exported from the source, run a command on the destination cluster to apply it. Percona Server for MongoDB uses the `setQuerySettings` command for this purpose.

Connect to the target cluster with `mongosh`. If a setting references an index, confirm that the index exists in the target namespace.

Use `representativeQuery` to identify the query when the export entry includes that field. If the entry lacks `representativeQuery`, check whether the target lists the exported hash. Use the hash example for a matching target entry.

**Example using `representativeQuery`:**

Use the representative query from the export example:

```javascript
db.adminCommand({
  setQuerySettings: {
    find: "products",
    filter: { category: "example" }, 
    $db: "inventoryDB"
  },
  settings: {
    indexHints: {
      ns: { db: "inventoryDB", coll: "products" },
      allowedIndexes: [ "category_index" ]
    }
  }
})
```

**Example using `queryShapeHash`:**

List the query settings on the target to check for the exported hash:

```javascript
db.aggregate([{ $querySettings: {} }]).toArray()
```

For a matching entry, pass the full exported hash as a string. Don't wrap the hash in an object. Substitute the hash, namespace, and settings from your export. Reuse the exported settings instead of a comment-only settings object:

```javascript
const entry = {
  queryShapeHash: "7EF99ED4856D6DDF6224F8A728E553ECF016C9D1520BF921277A5D2B6618D125",
  settings: {
    indexHints: [{
      ns: { db: "inventoryDB", coll: "products" },
      allowedIndexes: ["category_index"]
    }]
  }
}
db.adminCommand({
  setQuerySettings: entry.queryShapeHash,
  settings: entry.settings
})
```

Check for `ok: 1` in the command response. List the target query settings again before cutover. In this example, verify the hash and the `category_index` hint.
