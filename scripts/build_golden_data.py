"""Build the curated golden EIC dataset.

This is the demo "gold corpus". It is modeled closely on the *real* public EIC
requirements database (eic.jlab.org/Requirements): the same flow-down from
physics mission goals -> global requirements (G-GBL-*) -> subsystem
functional/performance requirements (F-*, P-ESR-MAG-TD:*), the same WBS codes,
statuses, document references, and TBD flags.

Crucially it reproduces the *real, visible defects* in that database so the
analyzer has something to catch:
  - duplicated entries (P-ESR-MAG-TD:273 appears twice)
  - unfilled template rows ("... constrain the external fringe field Y (Yes or No)")
  - typos that break trace links ("crequirment")
  - vague, unverifiable language ("very low level", "wherever possible", "adequate")
  - requirements with no verification evidence (dangling)
  - an orphan requirement with no parent, and a mission goal with no children
  - silent dependencies on the unpinned "Master Parameter Table" (unsafe assumptions)
  - a broken parent reference (typo'd ID that does not resolve)

Run:  python -m scripts.build_golden_data
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.schema import CanonicalRecord
from src import ingest


def mg(id, text, wbs=""):
    return CanonicalRecord(id=id, type_prefix="MG", text=text, wbs=wbs,
                           status="Baseline", source="NAS Report / EIC Yellow Report")


# --------------------------------------------------------------------------- #
# Mission goals (physics-level, from the NAS report / Yellow Report)
# --------------------------------------------------------------------------- #
MISSION_GOALS = [
    mg("MG-POL",
       "The EIC shall provide highly polarized electron and hadron beams with "
       "polarization of at least 70% to enable spin-structure measurements.",
       wbs="6"),
    mg("MG-LUMI",
       "The EIC shall provide high luminosity in the range 1e33 to 1e34 "
       "cm^-2 s^-1 to enable precision measurements.",
       wbs="6"),
    mg("MG-ECM",
       "The EIC shall provide a variable center-of-mass energy in the range "
       "20 to 140 GeV for electron-proton collisions.",
       wbs="6"),
    mg("MG-ACCEPT",
       "The EIC shall provide large-acceptance detection including far-forward "
       "and far-backward particle detection integrated with the interaction region.",
       wbs="6"),
    # Deliberately CHILDLESS — no requirement implements it (a real flow-down gap).
    mg("MG-RAD",
       "The EIC shall keep the radiation dose to detector electronics within "
       "qualified tolerances over the facility lifetime.",
       wbs="6"),
]


def req(id, text, **kw):
    pref = id.split("-", 1)[0].upper()
    pref = pref if pref in ("G", "F", "P", "V", "IF") else pref[:1]
    return CanonicalRecord(id=id, type_prefix=pref, text=text,
                           source="EIC Requirements DB (golden)", **kw)


# --------------------------------------------------------------------------- #
# Requirements, interfaces, and verification artifacts
# --------------------------------------------------------------------------- #
REQUIREMENTS = [
    # ---- Global (G-GBL-*) ------------------------------------------------- #
    req("G-GBL-BEAMPOL.04",
        "The injector and storage rings shall deliver sufficiently high beam "
        "polarization to the experiments.",
        wbs="6.01", status="In Process", parent_hint="MG-POL",
        doc_refs=["EIC-SEG-RSI-005"]),
    req("G-GBL-LUMI.01",
        "The collider shall provide a peak luminosity in the range 1e33 to 1e34 "
        "cm^-2 s^-1.",
        wbs="6.02", status="Approved", parent_hint="MG-LUMI",
        doc_refs=["EIC-SEG-RSI-005"]),
    req("G-GBL-ECM.01",
        "The facility shall provide a center-of-mass energy range as specified "
        "in the Master Parameter Table.",
        wbs="6.02", status="In Process", parent_hint="MG-ECM",
        doc_refs=["Master Parameter Table"]),
    req("G-GBL-BACKGRDS.01",
        "Detector backgrounds shall be kept to a very low level at the "
        "interaction region.",
        wbs="6.03", status="In Process", parent_hint="MG-ACCEPT"),
    req("G-GBL-IR.01",
        "The far-forward and far-backward detectors must be integrated with the "
        "accelerator components of the interaction region.",
        wbs="6.03", status="In Process", parent_hint="MG-ACCEPT"),
    # Orphan globals: design constraints not tied to any stated mission goal.
    req("G-GBL-TECH.01",
        "The design shall use existing and proven technology wherever possible "
        "to minimize cost and schedule risk.",
        wbs="6.00", status="Approved", parent_hint=""),
    req("G-GBL-RELIAB.01",
        "The facility shall achieve an operational reliability of at least 80%.",
        wbs="6.00", status="In Process", parent_hint=""),

    # ---- Functional (F-*) ------------------------------------------------- #
    req("F-EIS-GUN.01",
        "The polarized electron source shall use a laser-driven photocathode "
        "gun to generate spin-polarized electron bunches.",
        wbs="6.01.02", status="Approved", parent_hint="G-GBL-BEAMPOL.04"),
    req("F-ESR-MAG.05",
        "The electron storage ring magnets shall constrain the external fringe "
        "field at the interaction region.",
        wbs="6.04.03", status="In Process", parent_hint="G-GBL-IR.01"),

    # ---- Performance (P-*) ------------------------------------------------ #
    req("P-ESR-MAG-TD:273.01.01",
        "The magnet external fringe field shall not exceed 10 Gauss at a radial "
        "distance greater than 900 mm from the beam axis.",
        wbs="6.04.03", status="In Process", parent_hint="F-ESR-MAG.05",
        doc_refs=["EIC-SEG-RSI-012"]),
    # DUPLICATE of 273.01.01 (same statement, different row) — a real DB defect.
    req("P-ESR-MAG-TD:273.01.02",
        "The magnet external fringe field shall not exceed 10 Gauss at a radial "
        "distance greater than 900 mm from the beam axis.",
        wbs="6.04.03", status="In Process", parent_hint="F-ESR-MAG.05"),
    # UNFILLED TEMPLATE row — placeholder never completed.
    req("P-ESR-MAG-TD:288.01.01",
        "The magnet shall be designed to specifically constrain the external "
        "fringe field Y (Yes or No).",
        wbs="6.04.03", status="In Process", parent_hint="F-ESR-MAG.05", tbd=True),
    # TYPO in the statement ("crequirment") + vague "stated tolerance".
    req("P-ESR-MAG-TD:300.01.01",
        "The crequirment for the interaction-region quadrupole gradient shall "
        "be met to within the stated tolerance.",
        wbs="6.04.03", status="Draft", parent_hint="F-ESR-MAG.05"),
    # Vague / unverifiable performance spec.
    req("P-ESR-VAC-TD:101.01.01",
        "The storage-ring vacuum system shall maintain a pressure low enough to "
        "keep beam-gas backgrounds acceptable.",
        wbs="6.04.05", status="In Process", parent_hint="G-GBL-BACKGRDS.01"),
    # BROKEN trace link: parent_hint 'G-GBL-ECMM.01' does not resolve (typo'd ID).
    # Also a silent dependency on the unpinned Master Parameter Table.
    req("P-ESR-RF-TD:210.01.01",
        "The RF system shall provide adequate accelerating voltage as specified "
        "in the Master Parameter Table.",
        wbs="6.04.07", status="Draft", parent_hint="G-GBL-ECMM.01",
        doc_refs=["Master Parameter Table"]),
    # Mission-critical hadron polarization branch with NO verification (dangling).
    req("P-HSR-POL-TD:045.01.01",
        "The hadron storage ring shall preserve hadron beam polarization above "
        "the 70% threshold using Siberian snakes.",
        wbs="6.05.02", status="In Process", parent_hint="G-GBL-BEAMPOL.04"),
    # ORPHAN performance requirement: no parent (no path up to any mission goal).
    req("P-ESR-DIAG-TD:500.01.01",
        "Beam-position monitors shall provide turn-by-turn position data with "
        "micron-level resolution.",
        wbs="6.04.09", status="In Process", parent_hint=""),

    # ---- Interface (IF-*) ------------------------------------------------- #
    req("IF-IR-MDI.01",
        "The machine-detector interface at the interaction region shall define "
        "the mechanical envelope, vacuum, backgrounds, and beam-protection "
        "boundaries shared between the accelerator and the detector.",
        wbs="6.03.01", status="In Process", parent_hint="G-GBL-IR.01"),

    # ---- Verification artifacts (V-*) ------------------------------------- #
    req("V-MOTT-001",
        "Mott polarimeter measurement of the electron-beam polarization at the "
        "injector (Test).",
        wbs="6.01.09", status="Planned", parent_hint="F-EIS-GUN.01"),
    req("V-FRINGE-001",
        "Hall-probe field map of the interaction-region magnet to confirm the "
        "fringe-field limit (Test).",
        wbs="6.04.03", status="Planned", parent_hint="P-ESR-MAG-TD:273.01.01"),
    req("V-LUMI-001",
        "Luminosity-monitor and zero-degree-calorimeter analysis to confirm the "
        "delivered luminosity (Analysis).",
        wbs="6.02.09", status="Planned", parent_hint="G-GBL-LUMI.01"),
]


def main() -> None:
    goals = ingest.normalize_records(MISSION_GOALS)
    reqs = ingest.normalize_records(REQUIREMENTS)
    ingest.save_mission_goals(goals)
    ingest.save_requirements(reqs)
    print(f"Wrote {len(goals)} mission goals -> {ingest.config.MISSION_GOALS_JSON}")
    print(f"Wrote {len(reqs)} requirements -> {ingest.config.REQUIREMENTS_JSON}")
    flagged = sum(1 for r in reqs if r.data_quality_flags)
    print(f"  ({flagged} requirements carry data-quality flags)")


if __name__ == "__main__":
    main()
