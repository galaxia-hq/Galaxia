"""`python -m galaxia_app.schema`: the definition (definition.py's `schema()`) as JSON on stdout, for what is generated
from it -- the panel kit's list of calls and its TypeScript declarations (frontend/scripts/gen-kit.mjs). Each call's
parameters keep the definition's order (`properties`, then `required`), which a panel's positional arguments follow."""

import json
import sys

from .definition import schema


def main() -> None:
    json.dump(schema(), sys.stdout, indent=1)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
