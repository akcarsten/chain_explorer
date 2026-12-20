# Chain Explorer

This repository contains two related but separate projects:

- **`chainexplorer`** is a Python library for retrieving Bitcoin blocks,
  transactions and address data from the blockchain.info JSON API, then
  decoding data embedded in transaction scripts.
- **`chainmessages`** is a static website about messages, files and images
  recorded in Bitcoin. It has its own data pipeline and uses the mempool.space
  API. It is not included in the published `chainexplorer` package.

## Install the Python library

The library supports Python 3.8 and newer. Install the published package:

```bash
python -m pip install chainexplorer
```

Or install this checkout:

```bash
git clone https://github.com/akcarsten/chain_explorer.git
cd chain_explorer
python -m pip install .
```

The package depends on `requests`. Its API calls require an internet connection
and use a 30-second per-request timeout. Request exceptions and JSON parsing
errors are not suppressed, and calls are not automatically retried.

## Quick example

```python
from chainexplorer import explorer

block = explorer.get_by_block(0)
input_scripts, output_scripts = explorer.collect_messages(block)

# The coinbase script includes non-text bytes as well as the headline.
print(explorer.decode_hex_message(input_scripts[0])[0])
```

Useful entry points include `get_latest_block`, `get_by_block`, `get_by_hash`,
`get_transaction`, `get_multi_address`, `decode_coinbase_script`,
`collect_uploaded_data`, and `download_data`. `chainexplorer.apertus` contains
helpers for retrieving and decoding files stored using the historical
Apertus/AtomSea format. These helpers depend on the formats understood by this
project; they are not general-purpose Bitcoin file recovery tools.

## Develop and test

The `chainmessages` site pipeline requires Python 3.9 or newer. From the
repository root, install the development and site extras:

```bash
python -m pip install -e ".[site,dev]"
```

Run the local tests and linter:

```bash
python -m pytest -m "not network"
python -m ruff check .
```

Tests marked `network` call the live blockchain.info API. Run them with
`python -m pytest -m network` when internet access is available; they can be
slower or fail if the service is unavailable. CI currently runs the offline
tests and Ruff on Python 3.13.

## Build the website

The website is maintained separately from the library. Its generated data and
build instructions are in [chainmessages/README.md](chainmessages/README.md).
The initial full-chain data download is large and can take days; the CSV and
generated site data are not included in the repository.

See [AGENTS.md](AGENTS.md) for the site's production, search, editorial and
legal operating context.
