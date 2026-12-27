# CARNE

**CARNE** is a Python package for studying the expected sensitivity to the **Diffuse Supernova Neutrino Background (DSNB)** using water Cherenkov (WC) and liquid scintillator (LS) detector configurations.

> **Status: beta (`0.1.0b1`).** The analysis workflow has undergone basic Asimov and toy Monte Carlo checks. Detailed statistical validation, systematic-uncertainty studies, and input-model verification are ongoing. Do not interpret example sensitivities as official experimental projections.

## Features

- Predict signal and background spectra for configurable WC and LS detector exposures.
- Read DSNB flux, inverse beta decay (IBD) cross-section, efficiency, and background templates from input files.
- Perform Poisson likelihood scans in a common DSNB signal-strength parameter, `mu`.
- Fit WC and LS individually or combine their likelihoods.
- Optionally profile detector-specific background normalizations (`beta_WC`, `beta_LS`) with Gaussian constraints.
- Generate pseudo-experiments (toy Monte Carlo) and perform basic Asimov sensitivity studies.

## Requirements and installation

- Python **3.10 or newer**.
- NumPy for the core package; Matplotlib and JupyterLab for the examples.

Clone the repository and install from its root directory:

```bash
git clone https://github.com/<OWNER>/<REPOSITORY>.git
cd <REPOSITORY>
python -m venv .venv
source .venv/bin/activate  # macOS/Linux
python -m pip install --upgrade pip
python -m pip install -e ".[notebook]"
```

> Replace `<OWNER>` and `<REPOSITORY>` with the actual GitHub account and repository name. The `notebook` extra assumes it is defined in `pyproject.toml`.

## Quick start

Launch JupyterLab from the repository root:

```bash
jupyter lab
```

Open **`examples/run_carne.ipynb`**, edit the detector configuration, and run all cells. The notebook reads input files from the repository's `data/` directory. Make sure the notebook is updated for the current combined-fit API before tagging a release.

A minimal Python example (using the repository input templates) is:

```python
from pathlib import Path
from carne import (
    CarneConfig, InputFilesConfig, WCConfig, LSConfig,
    ScanConfig, run,
)

root = Path.cwd()  # run this example from the repository root
inputs = InputFilesConfig(
    dsnb_flux=root / "data/dsnb_flux_horiuchi2009.dat",
    ibd_xsec=root / "data/ibd_xsec_strumia2003.dat",
    wc_signal_efficiency=root / "data/sig_eff_sk4_fv_2970day.dat",
    ls_signal_efficiency=root / "data/sig_eff_juno_fv1_10year.dat",
    wc_background=root / "data/bkg_event_sk4_fv_2970day.dat",
    ls_background=root / "data/bkg_event_juno_fv1_10year.dat",
)

config = CarneConfig(
    input_files=inputs,
    wc=WCConfig(enabled=True, detector_mass_kton=187.0, exposure_years=10.0),
    ls=LSConfig(enabled=True, detector_mass_kton=20.0, exposure_years=10.0),
    scan=ScanConfig(enabled=True, scan_background=True),
)
result = run(config)
print("Combined best-fit mu:", result.combined_scan.best_fit_signal_strength)
print("Combined best-fit beta_WC:", result.combined_scan.best_fit_background_strength_wc)
print("Combined best-fit beta_LS:", result.combined_scan.best_fit_background_strength_ls)
```

The background-normalization parameters are only fitted when `scan_background=True`; otherwise they are fixed to unity. If you wish to apply detector-specific Gaussian constraints, set `wc_background_norm_uncertainty` and `ls_background_norm_uncertainty` in `ScanConfig` (provided by the beta API).

## Repository layout

```text
src/carne/                Python package
 data/                    Input flux, cross section, efficiency and background tables
examples/run_carne.ipynb  Minimal usage example
validation/               WC, LS and combined fit validation notebooks
tests/                    Automated tests
```

## Statistical approach

CARNE uses binned Poisson likelihoods for expected event counts. A shared signal strength `mu` scales the DSNB signal. Optional WC and LS background scale factors are profiled independently. The reported `sqrt(q0)` from Asimov data is an asymptotic discovery-significance approximation and is **not** a substitute for calibration using pseudo-experiments or dedicated coverage studies.

## Input data and attribution

The included tables represent specific flux, cross-section, efficiency and background assumptions. **Before public release, verify the provenance, units, bibliographic references and redistribution permissions for every file in `data/`.** In particular, document which files are adapted from published works and which are experiment-specific inputs.

- DSNB flux: `data/dsnb_flux_horiuchi2009.dat` — **[ADD full reference, source and license]**
- IBD cross section: `data/ibd_xsec_strumia2003.dat` — **[ADD full reference, source and license]**
- WC signal efficiency: `data/sig_eff_sk4_fv_2970day.dat` — **[ADD source and permissions]**
- LS signal efficiency: `data/sig_eff_juno_fv1_10year.dat` — **[ADD source and permissions]**
- WC background: `data/bkg_event_sk4_fv_2970day.dat` — **[ADD source and permissions]**
- LS background: `data/bkg_event_juno_fv1_10year.dat` — **[ADD source and permissions]**

## Validation and limitations

Validation notebooks are provided in `validation/`:

- `validate_wc.ipynb`
- `validate_ls.ipynb`
- `validate_combined.ipynb`

Current limitations include simplified overall background-normalization nuisance parameters and statistical validation that is still in progress. Shared/correlated nuisance parameters between detectors are not modeled in the present combined fitting approach.

## License

**[VERIFY BEFORE PUBLICATION]** This repository includes a `LICENSE` file. State the *exact* software license name here only after checking the actual contents of that file. Licensing of bundled input data may differ from the license for the Python source code; see **Input data and attribution** above.

## Citation

**[TO ADD]** Please cite the CARNE repository and the underlying DSNB flux, IBD cross-section, and detector-input references. Add a DOI or `CITATION.cff` when available.

## Changelog

See [CHANGELOG.md](CHANGELOG.md) for release history.
