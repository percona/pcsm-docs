# Build from source code

## Before you start

Check the [system requirements](../system-requirements.md)  and [known limitations](../limitations.md).

## Prerequisites

To build {{pcsm.full_name}} from source, you need the following:

- Go 1.27 or later. [Install and set up Go tools :octicons-link-external-16:](https://golang.org/doc/install)
- make
- git

## Build steps

Here's how to build {{pcsm.full_name}}:
{.power-number}

1. Clone the repository and change directory to `pcsm`:

    ```{.bash data-prompt="$"}
    $ git clone https://github.com/percona/percona-clustersync-mongodb.git pcsm
    $ cd pcsm
    ```

2. From the cloned repository, choose a build method:

    * **Makefile:** `make build` writes `pcsm` to the repository's `bin` directory.

        ```bash
        make build
        export PATH="$PWD/bin:$PATH"
        pcsm version
        ```

    * **Go:** Use `-o` to write the executable to `$HOME/.local/bin/pcsm`. You can omit `-buildvcs=false` when Git metadata is available for version stamps.

        ```bash
        mkdir -p "$HOME/.local/bin"
        go build -buildvcs=false -o "$HOME/.local/bin/pcsm" .
        export PATH="$HOME/.local/bin:$PATH"
        pcsm version
        ```

## Next steps

[Configure authentication :material-arrow-right:](authentication.md){.md-button}