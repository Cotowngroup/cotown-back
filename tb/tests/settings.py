# ==============================================================================
# tests/settings.py
# ------------------------------------------------------------------------------
# Building rules of the companies (BUILDINGS), read from the real
# .settings.toml, so the tests use the rules of production.
#
# Copyright Oimbra Technology 2026
# ==============================================================================

# Standard libraries
import tomllib
from pathlib import Path

# Application libraries
from library.business.maestro import building_rule

# BUILDINGS of .settings.toml
with (Path(__file__).resolve().parents[1] / '.settings.toml').open('rb') as file:
    BUILDINGS = tomllib.load(file)['default']['BUILDINGS']

# Building rule of CTS00
CTS00_RULE, _ = building_rule(BUILDINGS, 'CTS00')
