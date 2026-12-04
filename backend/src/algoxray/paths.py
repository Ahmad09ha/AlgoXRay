import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
WEB = ROOT / "web"


def data_root():
    """Where published packages and their preparation evidence live.

    ALGOXRAY_DATA_ROOT keeps them outside the code folder, so switching a branch
    or a working copy does not hide published problems (AX-R3-005).
    """
    return Path(os.getenv("ALGOXRAY_DATA_ROOT") or ROOT / "results")


def package_store():
    return Path(os.getenv("ALGOXRAY_V4_PACKAGE_STORE") or data_root() / "v4-packages")


def preparation_store():
    """One location for the server, revalidation and legacy replay certificates."""
    value = os.getenv("ALGOXRAY_V4_PREPARATION_STORE")
    if value:
        return Path(value)
    packages = package_store()
    return packages.parent / (packages.name + "-preparation")


def repair_store():
    value = os.getenv("ALGOXRAY_V4_REPAIR_STORE")
    if value:
        return Path(value)
    packages = package_store()
    return packages.parent / (packages.name + "-repairs")
