"""Capability profiles on one executable and reproducible release metadata."""
from dataclasses import dataclass

V1,V2,V3,V4,V5 = ("V1.0 Basic","V2.0 Advanced","V3.0 Ultra Advanced","V4.0 Pro Max","V5.0 Ultra Pro Max")
PROFILES = (V1,V2,V3,V4,V5)
EDITIONS = dict(zip(PROFILES, ("Basic", "Advanced", "Ultra", "Pro", "Pro Max")))
MODES = ("Research Mode","Industry Mode","Judge Mode")


@dataclass(frozen=True)
class Release:
    tag: str | None
    commit: str | None
    date: str | None
    tests: int | None
    features: str
    limitations: str


RELEASES = {
    V1:Release("v1.0.0","e37c3f5","2026-12-04",70,"Battery, ledger, industrial scenarios, reports",
               "Deterministic synthetic scenarios"),
    V2:Release("v2.0.0","9593d82","2026-12-04",92,"Degradation and economic dispatch",
               "Hypothetical aging; perfect foresight benchmark"),
    V3:Release("v3.0.0","d59d6c5","2026-12-04",111,"Uncertainty and causal rolling dispatch",
               "Synthetic forecasts; partial HT import tariff"),
    V4:Release("v4.0.0","6a1d7b4","2026-12-04",130,"Robust optimization, experimental ML and hybrid research",
               "Cell-domain evaluation; ML stays outside dispatch"),
    V5:Release("v5.0.0",None,"2026-12-04",144,"Engineering workstation, Experiment Studio and technical reports",
               "Competition research prototype; pack and utility validation pending"),
}

COMMON = ("Overview","Battery Laboratory","Time-Series Energy Simulation","Industrial Scenario Laboratory",
          "Comparative Analysis","Report Export","Competition Challenge",
          "Version History","Settings","Project","Data Center","Analysis","Results","Reports")
EXTENSIONS = (("Battery Degradation Laboratory","Economic Optimization Laboratory"),
              ("Uncertainty and Stress Testing","Adaptive Decision Laboratory"),
              ("Robust Optimization Laboratory","AI/ML Intelligence","Hybrid Model Laboratory"),
              ("Experiment Studio","Lab Report","Scientific Validation"))
DEMOS = {V1:"Synthetic 24-hour day",V2:"Normal",V3:"Limited import",V4:"Zero export",V5:"Reduced SOH"}
NAVIGATION = (
    ("Site & storage", ("Battery Laboratory", "Time-Series Energy Simulation",
                        "Industrial Scenario Laboratory", "Comparative Analysis", "Battery Degradation Laboratory")),
    ("Dispatch & risk", ("Economic Optimization Laboratory", "Uncertainty and Stress Testing",
                         "Adaptive Decision Laboratory", "Robust Optimization Laboratory")),
    ("Research", ("AI/ML Intelligence", "Hybrid Model Laboratory", "Scientific Validation")),
    ("Evidence & settings", ("Competition Challenge", "Report Export", "Version History", "Settings")),
)
DEMO_WORKSPACES = dict(zip(PROFILES, ("Time-Series Energy Simulation", "Economic Optimization Laboratory",
    "Adaptive Decision Laboratory", "Robust Optimization Laboratory", "Experiment Studio")))


def pages(profile):
    depth = PROFILES.index(profile)
    return (*COMMON, *(page for group in EXTENSIONS[:depth] for page in group))


def status(profile, v5_commit=None):
    if profile == V5 and not v5_commit:
        return "Under development"
    return "Released capability profile"
