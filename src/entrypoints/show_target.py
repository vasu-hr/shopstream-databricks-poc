"""Entry point: print which catalog and schemas this deployment targets."""

import argparse
from importlib.metadata import version

from shopstream.utils import table_name

parser = argparse.ArgumentParser()
parser.add_argument("--catalog", required=True)
parser.add_argument("--schema-suffix", default="")
args = parser.parse_args()

print(f"shopstream version: {version('shopstream')}")
print(f"target catalog: {args.catalog}")
print(f"example table: {table_name(args.catalog, 'bronze', 'orders', args.schema_suffix)}")
