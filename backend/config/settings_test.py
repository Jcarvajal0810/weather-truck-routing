"""Tests run on the offline providers, whatever the developer has in .env."""

import os

os.environ.update(TRIPS_PROVIDER="demo", SSL_REDIRECT="false", DEBUG="false")

from .settings import *  # noqa: F403
