"""Offline p3-fes importer; no other edition writes."""
try:
    from .import_p3_legacy import main
except ImportError:
    from import_p3_legacy import main

if __name__ == "__main__":
    main('p3-fes')
