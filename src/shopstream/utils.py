SCHEMAS = ("bronze", "silver", "gold", "ops", "security")


def table_name(catalog: str, schema: str, table: str, schema_suffix: str = "") -> str:
    """Return the full three-level table name, rejecting unknown schemas."""
    if schema not in SCHEMAS:
        raise ValueError(f"unknown schema {schema!r}, pick one of {SCHEMAS}")
    return f"{catalog}.{schema}{schema_suffix}.{table}"
