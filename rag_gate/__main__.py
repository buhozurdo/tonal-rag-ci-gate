"""Lets ``python -m rag_gate`` work without the installed ``rag-gate`` command."""

import sys

from rag_gate.cli import main

sys.exit(main())
