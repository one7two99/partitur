from __future__ import annotations

from pathlib import Path

import pytest

from partitur.engine.model import LayoutModel, build_model
from partitur.engine.profiles import HostProfile, load_host, load_keyboard
from partitur.engine.vil import VialFile, load_vil

FIXTURES = Path(__file__).parent / "fixtures"
VIL = FIXTURES / "cadence_v1_12_3.vil"


@pytest.fixture(scope="session")
def vil() -> VialFile:
    return load_vil(VIL)


@pytest.fixture(scope="session")
def us_intl() -> HostProfile:
    return load_host("us-intl")


@pytest.fixture(scope="session")
def model(vil: VialFile, us_intl: HostProfile) -> LayoutModel:
    return build_model(vil, us_intl, load_keyboard())
