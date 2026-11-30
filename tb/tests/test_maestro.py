# ==============================================================================
# tests/test_maestro.py
# ------------------------------------------------------------------------------
# Tests of the reader of the master workbook: Cuentas gives the CCAA and the
# excluded accounts, Categorias the general rows (no asset) and the asset
# exceptions, and every problem of those sheets is reported at once.
#
# Copyright Oimbra Technology 2026
# ==============================================================================

# Standard libraries
from io import BytesIO

# Third-party libraries
import openpyxl
import pytest

# Application libraries
from library.business.config import AnnualAccounts, Combination
from library.business.errors import ReadError
from library.business.maestro import building_rule, read_maestro
from tests.settings import BUILDINGS


# Master workbook in memory with the given Cuentas and Categorias rows and minimal other sheets
def maestro(cuentas: list[list], categorias: list[list]) -> BytesIO:
    sheets = {
        'Cuentas': [['cuenta', 'ccaa1', 'ccaa2', 'excluida', 'descripcion', 'motivo'], *cuentas],
        'Equivalencias': [['centro_beneficio', 'asset', 'motivo'], ['CTS01', 'Manco', 'Sociedad']],
        'Categorias': [['cuenta', 'servicio', 'asset', 'categoria', 'descripcion', 'motivo'], *categorias],
    }
    book = openpyxl.Workbook()
    book.remove(book.active)
    for name, rows in sheets.items():
        sheet = book.create_sheet(name)
        for row in rows:
            sheet.append(row)
    stream = BytesIO()
    book.save(stream)
    stream.seek(0)
    return stream


# Cuentas: CCAA per account, excluded accounts apart; Categorias: general rows with an empty asset, plus exceptions
def test_accounts_and_categories_are_read():
    source = maestro(
        cuentas=[
            ['705000', 'PL', 'Revenue', None, 'PRESTACIONES', None],
            ['570000', None, None, 'Sí', 'CAJA', 'Neta 0'],
        ],
        categorias=[
            ['705000', 'S_70504', None, 'Checkout Cleaning', 'LIMPIEZA', None],
            ['705000', 'S_70504', 'BAI0033', 'Cleaning building', None, 'Excepción'],
        ],
    )

    config = read_maestro(source, 'CTS00', BUILDINGS)

    assert config.cuentas == {'705000': AnnualAccounts('PL', 'Revenue')}
    assert config.excluidas == ['570000']
    assert config.categorias == {
        Combination('705000', 'S_70504', ''): 'Checkout Cleaning',
        Combination('705000', 'S_70504', 'BAI0033'): 'Cleaning building',
    }


# Every problem of Cuentas and Categorias at once: missing CCAA, unknown excluida value, repeated rows
def test_account_and_category_errors_are_all_reported():
    source = maestro(
        cuentas=[
            ['705000', 'PL', None, None, None, None],
            ['629000', 'PL', 'External Services', 'quizá', None, None],
            ['629000', 'PL', 'External Services', None, None, None],
        ],
        categorias=[
            ['705000', 'S_70504', None, 'Checkout Cleaning', None, None],
            ['705000', 'S_70504', None, 'Cleaning', None, None],
            ['705000', 'S_70505', None, None, None, None],
        ],
    )

    with pytest.raises(ReadError) as raised:
        read_maestro(source, 'CTS00', BUILDINGS)

    assert raised.value.errors == [
        'Cuentas: la cuenta 629000 está repetida. Deja una sola fila.',
        'Cuentas: excluida de la cuenta 629000 debe ser "sí" o estar vacía, no "quizá".',
        'Cuentas: a la cuenta 705000 le falta ccaa1 o ccaa2. Complétala o márcala como excluida.',
        'Categorias: fila incompleta (cuenta 705000, servicio S_70505, categoria (vacío)).',
        'Categorias: 705000 S_70504 tiene repetida la fila general (sin asset). Deja una sola fila.',
    ]


# The building rule of the company comes from BUILDINGS of the settings and goes into the configuration
def test_building_rule_goes_into_the_configuration():
    config = read_maestro(maestro(cuentas=[], categorias=[]), 'CTS00', BUILDINGS)

    assert config.edificio.pattern.match('CTSBCNBAI0033_04.01')['numero'] == '0033'
    assert config.edificio.digits == 4


# A company without its entry in BUILDINGS is an error, reported with those of the workbook
def test_company_without_building_rule_is_error():
    with pytest.raises(ReadError) as raised:
        read_maestro(maestro(cuentas=[['705000', 'PL', None, None, None, None]], categorias=[]), 'CTS00', {})

    assert raised.value.errors == [
        'Falta el patrón de edificio de CTS00: añádelo a BUILDINGS de back/tb/.settings.toml.',
        'Cuentas: a la cuenta 705000 le falta ccaa1 o ccaa2. Complétala o márcala como excluida.',
    ]


# A pattern that does not compile or lacks a group, and digits that are not a positive whole number, are errors
@pytest.mark.parametrize(
    ('entry', 'error'),
    [
        ({'pattern': '^CTS(', 'digits': 4}, 'no es una expresión regular válida'),
        ({'pattern': '^CTS(?P<edificio>[A-Z]{3})$', 'digits': 4}, 'debe tener los grupos edificio y numero'),
        ({'pattern': r'^(?P<edificio>[A-Z]{3})(?P<numero>\d+)$', 'digits': '4'}, 'número entero positivo'),
        ({'pattern': r'^(?P<edificio>[A-Z]{3})(?P<numero>\d+)$', 'digits': 0}, 'número entero positivo'),
    ],
)
def test_wrong_building_rule_is_error(entry: dict, error: str):
    rule, errors = building_rule({'CTS00': entry}, 'CTS00')

    assert rule is None
    assert len(errors) == 1
    assert error in errors[0]
