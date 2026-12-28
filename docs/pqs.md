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

Use `representativeQuery` if the exported entry includes it. Otherwise, use the exported `queryShapeHash`. The target does not need an existing setting for that hash.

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

Replace the example values with the full hash and settings from your export. Pass the hash as a string. Include the exported settings, such as index hints. A comment alone cannot create a query setting.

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

**Verify the imported settings**

After either command, check for `ok: 1` in the response. List the settings on the target before cutover:

```javascript
db.aggregate([{ $querySettings: {} }]).toArray()
```

Compare the hash and settings with your export. In this example, the matching entry should list `category_index` under `allowedIndexes`.
