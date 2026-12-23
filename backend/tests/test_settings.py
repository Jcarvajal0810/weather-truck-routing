import os
import subprocess
import sys

CHECK = "import config.settings as s; print('.vercel.app' in s.ALLOWED_HOSTS)"


def run(**env):
    base = {k: v for k, v in os.environ.items() if k not in {"VERCEL", "TOMTOM_API_KEY"}}
    return subprocess.run(  # noqa: S603
        [sys.executable, "-c", CHECK], env=base | env, capture_output=True, text=True, check=False
    )


def test_vercel_hosts_are_trusted_only_on_vercel():
    assert run(TRIPS_PROVIDER="demo", VERCEL="1").stdout.strip() == "True"
    assert run(TRIPS_PROVIDER="demo", VERCEL="").stdout.strip() == "False"


def test_live_mode_does_not_start_without_a_key():
    result = run(TRIPS_PROVIDER="live", TOMTOM_API_KEY="")
    assert "TOMTOM_API_KEY is missing" in result.stderr
