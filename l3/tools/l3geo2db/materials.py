"""Exact L3 detector elements, materials, and mixtures for LEPacy SQLite DB."""

from __future__ import annotations

from lepacy_db.database import LepacyDatabase
from lepacy_db.models import Element, Material, MaterialComponent


L3_ELEMENTS: tuple[Element, ...] = (
    Element(symbol="H", name="Hydrogen", z=1.0, a=1.00794),
    Element(symbol="Be", name="Beryllium", z=4.0, a=9.01218),
    Element(symbol="C", name="Carbon", z=6.0, a=12.0107),
    Element(symbol="N", name="Nitrogen", z=7.0, a=14.0067),
    Element(symbol="O", name="Oxygen", z=8.0, a=15.9994),
    Element(symbol="Al", name="Aluminum", z=13.0, a=26.98154),
    Element(symbol="Si", name="Silicon", z=14.0, a=28.0855),
    Element(symbol="Ar", name="Argon", z=18.0, a=39.948),
    Element(symbol="Cr", name="Chromium", z=24.0, a=51.9961),
    Element(symbol="Fe", name="Iron", z=26.0, a=55.845),
    Element(symbol="Ni", name="Nickel", z=28.0, a=58.6934),
    Element(symbol="Cu", name="Copper", z=29.0, a=63.546),
    Element(symbol="Zn", name="Zinc", z=30.0, a=65.38),
    Element(symbol="Ge", name="Germanium", z=32.0, a=72.64),
    Element(symbol="Pb", name="Lead", z=82.0, a=207.2),
    Element(symbol="Bi", name="Bismuth", z=83.0, a=208.9804),
    Element(symbol="U", name="Uranium", z=92.0, a=238.0289),
)


def build_l3_materials() -> list[Material]:
    """Return the full L3 material catalog with accurate densities & compositions."""
    return [
        Material(
            name="L3_Vacuum",
            density_g_cm3=1.0e-12,
            state="vacuum",
            z_eff=7.0,
            a_eff=14.01,
            is_mixture=True,
            components=[
                MaterialComponent("element", "N", 0.78, "mass"),
                MaterialComponent("element", "O", 0.22, "mass"),
            ],
            source={"ref": "L3 beam-pipe ultra-high vacuum"},
        ),
        Material(
            name="L3_Air",
            density_g_cm3=0.001205,
            state="gas",
            z_eff=7.265,
            a_eff=14.61,
            radlen_mm=304200.0,
            is_mixture=True,
            components=[
                MaterialComponent("element", "N", 0.7553, "mass"),
                MaterialComponent("element", "O", 0.2318, "mass"),
                MaterialComponent("element", "Ar", 0.0129, "mass"),
            ],
            source={"ref": "Cavern / detector hall air"},
        ),
        Material(
            name="L3_Beryllium",
            density_g_cm3=1.848,
            state="solid",
            z_eff=4.0,
            a_eff=9.01218,
            radlen_mm=352.8,
            is_mixture=False,
            components=[MaterialComponent("element", "Be", 1.0, "mass")],
            source={"ref": "NIM A 289 (1990) central beam pipe"},
        ),
        Material(
            name="L3_Silicon",
            density_g_cm3=2.329,
            state="solid",
            z_eff=14.0,
            a_eff=28.0855,
            radlen_mm=93.7,
            is_mixture=False,
            components=[MaterialComponent("element", "Si", 1.0, "mass")],
            source={"ref": "NIM A 351 (1994) SMD & NIM A 381 (1996) SLUM"},
        ),
        Material(
            name="L3_CarbonFiber",
            density_g_cm3=1.60,
            state="solid",
            z_eff=6.0,
            a_eff=12.011,
            radlen_mm=266.0,
            is_mixture=True,
            components=[
                MaterialComponent("element", "C", 0.90, "mass"),
                MaterialComponent("element", "H", 0.05, "mass"),
                MaterialComponent("element", "O", 0.05, "mass"),
            ],
            source={"ref": "SMD ladder backing, TEC inner wall, BGO alveoli"},
        ),
        Material(
            name="L3_Aluminum",
            density_g_cm3=2.70,
            state="solid",
            z_eff=13.0,
            a_eff=26.98154,
            radlen_mm=88.97,
            is_mixture=False,
            components=[MaterialComponent("element", "Al", 1.0, "mass")],
            source={"ref": "NIM A 289 (1990) TEC pressure vessel & 0.5 T solenoid coil"},
        ),
        Material(
            name="L3_StainlessSteel",
            density_g_cm3=7.93,
            state="solid",
            z_eff=25.8,
            a_eff=55.5,
            radlen_mm=17.6,
            is_mixture=True,
            components=[
                MaterialComponent("element", "Fe", 0.72, "mass"),
                MaterialComponent("element", "Cr", 0.18, "mass"),
                MaterialComponent("element", "Ni", 0.10, "mass"),
            ],
            source={"ref": "NIM A 289 (1990) 4.45 m Support Tube & forward beam pipe"},
        ),
        Material(
            name="L3_Iron",
            density_g_cm3=7.874,
            state="solid",
            z_eff=26.0,
            a_eff=55.845,
            radlen_mm=17.57,
            intlen_mm=167.7,
            is_mixture=False,
            components=[MaterialComponent("element", "Fe", 1.0, "mass")],
            source={"ref": "NIM A 289 (1990) 7,800 t octagonal magnet return yoke & doors"},
        ),
        Material(
            name="L3_Brass",
            density_g_cm3=8.50,
            state="solid",
            z_eff=29.3,
            a_eff=64.1,
            radlen_mm=14.9,
            intlen_mm=164.0,
            is_mixture=True,
            components=[
                MaterialComponent("element", "Cu", 0.70, "mass"),
                MaterialComponent("element", "Zn", 0.30, "mass"),
            ],
            source={"ref": "NIM A 289 (1990) HCAL PWC tubes & Muon Filter absorber plates"},
        ),
        Material(
            name="L3_DepletedUranium",
            density_g_cm3=18.95,
            state="solid",
            z_eff=92.0,
            a_eff=238.0289,
            radlen_mm=3.17,
            intlen_mm=110.3,
            is_mixture=False,
            components=[MaterialComponent("element", "U", 1.0, "mass")],
            source={"ref": "NIM A 289 (1990) HCAL 5 mm depleted uranium absorber plates"},
        ),
        Material(
            name="L3_BGO",
            density_g_cm3=7.13,
            state="solid",
            radlen_mm=11.18,
            intlen_mm=227.0,
            is_mixture=True,
            components=[
                # Bi4 Ge3 O12 by mass fractions: Bi=0.6710, Ge=0.1749, O=0.1541
                MaterialComponent("element", "Bi", 0.6710, "mass"),
                MaterialComponent("element", "Ge", 0.1749, "mass"),
                MaterialComponent("element", "O", 0.1541, "mass"),
            ],
            source={"ref": "NIM A 289 (1990) & NIM A 340 (1994) Bi4Ge3O12 crystals"},
        ),
        Material(
            name="L3_EGAP_PbScint",
            density_g_cm3=8.30,
            state="solid",
            radlen_mm=8.5,
            is_mixture=True,
            components=[
                # Lead-scintillating fiber ("spaghetti") calorimeter (~78% Pb / 22% Polystyrene by mass)
                MaterialComponent("element", "Pb", 0.780, "mass"),
                MaterialComponent("element", "C", 0.203, "mass"),
                MaterialComponent("element", "H", 0.017, "mass"),
            ],
            source={"ref": "NIM A 406 (1998) EGAP Pb/scintillating-fiber calorimeter"},
        ),
        Material(
            name="L3_Scintillator",
            density_g_cm3=1.032,
            state="solid",
            radlen_mm=425.4,
            is_mixture=True,
            components=[
                MaterialComponent("element", "C", 0.9226, "mass"),
                MaterialComponent("element", "H", 0.0774, "mass"),
            ],
            source={"ref": "NIM A 289 (1990) SCNT Bicron BC-412 plastic scintillator"},
        ),
        Material(
            name="L3_TEC_Gas",
            density_g_cm3=0.00222,
            state="gas",
            is_mixture=True,
            components=[
                # 80% CO2 / 20% i-C4H10 by volume at 1.2 bar -> mass: C=0.391, O=0.567, H=0.042
                MaterialComponent("element", "C", 0.391, "mass"),
                MaterialComponent("element", "O", 0.567, "mass"),
                MaterialComponent("element", "H", 0.042, "mass"),
            ],
            source={"ref": "NIM A 289 (1990) TEC 80% CO2 / 20% isobutane at 1.2 bar"},
        ),
        Material(
            name="L3_HCAL_Gas",
            density_g_cm3=0.00181,
            state="gas",
            is_mixture=True,
            components=[
                # 80% Ar / 20% CO2 -> mass: Ar=0.784, O=0.157, C=0.059
                MaterialComponent("element", "Ar", 0.784, "mass"),
                MaterialComponent("element", "O", 0.157, "mass"),
                MaterialComponent("element", "C", 0.059, "mass"),
            ],
            source={"ref": "NIM A 289 (1990) HCAL & MUFT PWC 80% Ar / 20% CO2"},
        ),
        Material(
            name="L3_Muon_Gas",
            density_g_cm3=0.00161,
            state="gas",
            is_mixture=True,
            components=[
                # 61.5% Ar / 38.5% C2H6 -> mass: Ar=0.680, C=0.256, H=0.064
                MaterialComponent("element", "Ar", 0.680, "mass"),
                MaterialComponent("element", "C", 0.256, "mass"),
                MaterialComponent("element", "H", 0.064, "mass"),
            ],
            source={"ref": "NIM A 289 (1990) MUB & MUF drift chambers 61.5% Ar / 38.5% C2H6"},
        ),
    ]


def populate_l3_materials(db: LepacyDatabase, epoch_id: int) -> None:
    """Insert all L3 elements and materials into ``db`` for ``epoch_id``."""
    for elem in L3_ELEMENTS:
        db.add_element(elem)
    for mat in build_l3_materials():
        db.add_material(epoch_id, mat)
