# ZENNOFAB Software Bill of Materials & License Inventory

Captured directly from runtime `importlib.metadata` and `frontend/package.json` (`python 3.14.7`, `zenno/completeness.py`). Live SBOM & Readiness data are also served offline at `GET /api/v10/sbom`.

> **Brand & Trademark Disclosure**: The ZENNOFAB octagonal/chevron geometric emblem and vector wordmark (`ZennoLogo.tsx`) are original SVG compositions created for this repository. Formal trademark clearance has **not** been conducted and must precede any commercial registration.

## 1. Core Python Dependencies (Runtime Inspected)

| Package | Version | Reported Distribution License Metadata |
|---|---|---|
| `fastapi` | `0.141.1` | MIT (per package distribution metadata) |
| `uvicorn` | `0.52.4` | BSD-3-Clause (per package distribution metadata) |
| `pydantic` | `2.13.5` | MIT (per package distribution metadata) |
| `SQLAlchemy` | `2.0.52` | `MIT` |
| `numpy` | `2.5.2` | BSD-3-Clause (per package distribution metadata) |
| `scipy` | `1.18.1` | `Copyright (c) 2001-2002 Enthought, Inc. 2003, SciPy Developers.` (BSD-3-Clause) |
| `scikit-learn` | `1.9.0` | BSD-3-Clause (per package distribution metadata) |
| `pandas` | `3.0.5` | `BSD 3-Clause License` |
| `pyarrow` | `25.0.1` | Apache-2.0 (per package distribution metadata) |
| `openpyxl` | `3.1.5` | `MIT` |
| `reportlab` | `4.4.10` | `BSD license` |
| `python-docx` | `1.2.0` | `MIT` |
| `python-pptx` | `1.0.2` | `MIT` |
| `pillow` | `11.3.0` | HPND / MIT-CMU (per package distribution metadata) |

*(No copyleft GPL dependencies or commercial solver licenses required in default runtime.)*

## 2. Frontend Dependencies (`frontend/package.json`)

### Production Dependencies
- `@fontsource/jetbrains-mono` (`^5.3.0`)
- `@fontsource/manrope` (`^5.3.0`)
- `@fontsource/space-grotesk` (`^5.3.0`)
- `@react-three/drei` (`^10.7.9`)
- `@react-three/fiber` (`^9.8.2`)
- `@types/three` (`^0.187.0`)
- `@xyflow/react` (`^13.0.3`)
- `framer-motion` (`^14.14.0`)
- `katex` (`^0.19.1`)
- `lucide-react` (`^1.87.0`)
- `plotly.js-dist-min` (`^4.3.1`)
- `react` (`^19.3.1`)
- `react-dom` (`^19.3.1`)
- `three` (`^0.187.0`)
- `zustand` (`^5.1.0`)

### Build / Dev Dependencies
- `@tailwindcss/vite` (`^4.3.5`)
- `@types/katex` (`^0.16.8`)
- `@types/react` (`^19.3.3`)
- `@types/react-dom` (`^19.3.0`)
- `@vitejs/plugin-react` (`^6.3.1`)
- `tailwindcss` (`^4.3.5`)
- `typescript` (`^5.8.3`)
