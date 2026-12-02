"""Deployment preflight checks; no Docker daemon required for these unit tests."""
import importlib.util
from pathlib import Path

import pytest

path = Path(__file__).resolve().parents[2] / "tools/start_dokploy_private.py"
spec = importlib.util.spec_from_file_location("start_dokploy_private", path)
preflight = importlib.util.module_from_spec(spec)
spec.loader.exec_module(preflight)


def test_rootless_cgroup_v2_required():
    valid = {"SecurityOptions": ["name=seccomp,profile=builtin", "name=rootless"],
             "CgroupVersion": "2", "CgroupDriver": "systemd"}
    preflight.validate_daemon(valid)
    for overrides in ({"SecurityOptions": ["name=seccomp,profile=builtin"]},
                      {"CgroupVersion": "1"}, {"CgroupDriver": "none"}):
        with pytest.raises(ValueError):
            preflight.validate_daemon({**valid, **overrides})


def test_worker_limits_required():
    valid = {"status": "ok", "cleanup_confirmed": True,
             "stdout": "134217728\n0\n50000 100000\n32\n"}
    preflight.validate_probe(valid)
    for overrides in ({"cleanup_confirmed": False}, {"status": "infrastructure_error"},
                      {"stdout": "max\n0\n50000 100000\n32\n"},
                      {"stdout": "134217728\nmax\n50000 100000\n32\n"},
                      {"stdout": "134217728\n0\nmax 100000\n32\n"},
                      {"stdout": "134217728\n0\n100000 100000\n32\n"},
                      {"stdout": "134217728\n0\n50000 100000\nmax\n"}):
        with pytest.raises(ValueError):
            preflight.validate_probe({**valid, **overrides})
