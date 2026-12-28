# Software Bill of Materials

A Software Bill of Materials (SBOM) is a machine-readable inventory of the components and dependencies included in a software release. It helps you understand what is included in a build and assess potential security or compliance risks.

Starting with version 0.9.0, every Percona ClusterSync for MongoDB (PCSM) release includes a [CycloneDX 1.6 :octicons-link-external-16:](https://cyclonedx.org/specification/overview/){:target="_blank"} SBOM in JSON format.

## Why it matters

An SBOM helps you:

- Identify the components and dependencies included in a PCSM release.
- Assess known vulnerabilities using SBOM-compatible security scanners.
- Support security reviews, compliance processes, and software supply chain requirements.
- Verify the contents of deployed software artifacts.

## Where to find the SBOM

| Distribution method | SBOM location |
|---|---|
| Binary tarball | `percona-clustersync-mongodb-{{release}}/percona-clustersync-mongodb-{{release}}.cdx.json` inside the archive |
| RPM package | `/usr/share/doc/percona-clustersync-mongodb/percona-clustersync-mongodb-{{release}}.cdx.json` |
| DEB package | `/usr/share/doc/percona-clustersync-mongodb/percona-clustersync-mongodb-{{release}}.cdx.json` |
| Docker image | Embedded in the image and available as an attached OCI artifact. See [Docker images](#docker-images). |

## Verifying and scanning the SBOM

The examples below use [Trivy :octicons-link-external-16:](https://trivy.dev/){:target="_blank"}. You can also use other CycloneDX-compatible scanners, such as [Grype :octicons-link-external-16:](https://github.com/anchore/grype){:target="_blank"} or Snyk.

### Binary tarball

```bash
# Confirm the SBOM is bundled
tar tzf percona-clustersync-mongodb-{{release}}-x86_64.tar.gz | grep cdx.json

# Extract and scan
tar xzf percona-clustersync-mongodb-{{release}}-x86_64.tar.gz \
    -C /tmp percona-clustersync-mongodb-{{release}}/percona-clustersync-mongodb-{{release}}.cdx.json
trivy sbom --severity HIGH,CRITICAL --ignore-unfixed \
    /tmp/percona-clustersync-mongodb-{{release}}/percona-clustersync-mongodb-{{release}}.cdx.json
```

### RPM package

```bash
# Confirm the package installs the SBOM
rpm -ql percona-clustersync-mongodb | grep cdx.json

# Scan it (replace 9.x with your RHEL/OL version)
trivy sbom --severity HIGH,CRITICAL --ignore-unfixed --distro redhat/9.x \
    /usr/share/doc/percona-clustersync-mongodb/percona-clustersync-mongodb-{{release}}.cdx.json
```

### DEB package

```bash
# Confirm the package installs the SBOM
dpkg -L percona-clustersync-mongodb | grep cdx.json

# Scan it
trivy sbom --severity HIGH,CRITICAL --ignore-unfixed \
    /usr/share/doc/percona-clustersync-mongodb/percona-clustersync-mongodb-{{release}}.cdx.json
```

### Docker images

Each PCSM Docker image (Docker Hub `percona/percona-clustersync-mongodb` and PerconaLab `perconalab/percona-clustersync-mongodb`) ships with **two** CycloneDX 1.6 SBOMs that describe overlapping scopes:

| SBOM | Scope | How to access |
|---|---|---|
| **Embedded** | PCSM binary and Go modules only | Inside the image filesystem |
| **OCI-attached** | Full image: PCSM and UBI9 base OS packages | Registry-side, via the OCI Referrers API |


#### Scan via OCI Referrers API (recommended)

`trivy image --sbom-sources oci` fetches the attached SBOM via the OCI Referrers API and scans it, without pulling the image:

```bash
trivy image --severity HIGH,CRITICAL --ignore-unfixed --sbom-sources oci \
    docker.io/percona/percona-clustersync-mongodb:{{release}}
```

#### Scan the embedded SBOM

To scan the embedded SBOM from inside the container image:

```bash
docker run --rm --entrypoint cat \
    docker.io/percona/percona-clustersync-mongodb:{{release}} \
    /usr/share/doc/percona-clustersync-mongodb/percona-clustersync-mongodb-{{release}}.cdx.json \
    | trivy sbom --severity HIGH,CRITICAL --ignore-unfixed -
```

#### Advanced: Inspect OCI-attached SBOMs with ORAS

You can use the [ORAS CLI :octicons-link-external-16:](https://oras.land/){:target="_blank"} to discover and download OCI-attached SBOMs.


```bash
# Use the per-architecture tag to resolve directly to the image manifest
oras discover --format tree \
    docker.io/percona/percona-clustersync-mongodb:{{release}}-amd64
```

Set `REFERRER_DIGEST` in your shell to the complete SBOM artifact digest from the discovery output. Include the `sha256:` prefix. Pull the artifact:

```bash
oras pull "docker.io/percona/percona-clustersync-mongodb@$REFERRER_DIGEST"
```