# ==============================================================================
# library/business/config.py
# ------------------------------------------------------------------------------
# Configuration of one company, as read from its master workbook
# (maestro_tb_<empresa>.xlsx) plus its building rule (BUILDINGS in
# .settings.toml). The transformation only sees this object, never the
# workbook or the settings, so the configuration can come from disk or from
# Airflows.
#
# Copyright Oimbra Technology 2026
# ==============================================================================

# Standard libraries
import re
from dataclasses import dataclass
from typing import NamedTuple


# How the profit centre of a building or flat gives its asset: the pattern has the groups edificio and numero, and the
# asset is edificio + numero padded to digits
class BuildingRule(NamedTuple):
    pattern: re.Pattern
    digits: int


# Category and annual-accounts grouping that a TB row carries
class Category(NamedTuple):
    categoria: str
    ccaa1: str
    ccaa2: str


# Annual-accounts grouping of an account (Cuentas)
class AnnualAccounts(NamedTuple):
    ccaa1: str
    ccaa2: str


# Account + service + asset: the part of TB!K that decides the category. In Categorias, an empty asset is the
# general row of the account + service
class Combination(NamedTuple):
    cuenta: str
    servicio: str
    asset: str

    # As it appears at the start of TB!K and in messages: cuenta servicio asset
    def __str__(self) -> str:
        return f'{self.cuenta} {self.servicio} {self.asset}'


# Tables of the master workbook that the transformation uses
@dataclass(frozen=True)
class Config:
    empresa: str
    edificio: BuildingRule
    excluidas: list[str]
    cuentas: dict[str, AnnualAccounts]
    equivalencias: dict[str, str]
    categorias: dict[Combination, str]
