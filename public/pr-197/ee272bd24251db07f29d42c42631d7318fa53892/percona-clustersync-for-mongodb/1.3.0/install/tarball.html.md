> For the complete documentation index, see [llms.txt](https://docs.percona.com/percona-clustersync-for-mongodb/1.3.0/llms.txt).

# Download Percona ClusterSync for MongoDB from Percona website

You can download Percona ClusterSync for MongoDB from [Percona website](https://www.percona.com/downloads/percona-clustersync-mongodb/) and install it:

- [From binary tarballs](#install-from-binary-tarballs). Tarballs only for x86_64 architecture are available.
- Manually, from the installation packages using `dpkg` (Debian and Ubuntu) or `rpm` (Red Hat Enterprise Linux and derivative). However, you must make sure that all dependencies are satisfied.

## Before you start

Check the [system requirements](https://docs.percona.com/percona-clustersync-for-mongodb/1.3.0/system-requirements.md) and [supported MongoDB versions](https://docs.percona.com/percona-clustersync-for-mongodb/1.3.0/deployment.md).

## Install from binary tarballs

Find the link to the binary tarballs under the **Generic Linux** menu item on [Percona website](https://www.percona.com/downloads/percona-clustersync-mongodb/) .

1. Fetch the binary tarball. Replace the version in the URL with your required version.

   ```bash
   wget https://downloads.percona.com/downloads/percona-clustersync-mongodb/percona-clustersync-mongodb-1.3.0/binary/tarball/percona-clustersync-mongodb-1.3.0-x86_64.tar.gz
   ```

1. Extract the tarball

   ```bash
   tar -xf percona-clustersync-mongodb-1.3.0-x86_64.tar.gz
   ```

1. Export the location of the binaries to the `PATH` variable

   For example, if you’ve extracted the tarball to your `home` directory, the command would be the following:

   ```bash
   export PATH=~/percona-clustersync-mongodb-1.3.0/:$PATH
   ```

## Next steps

[Configure authentication](https://docs.percona.com/percona-clustersync-for-mongodb/1.3.0/install/authentication.md)
