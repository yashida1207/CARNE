# src/carne/carne.py

from __future__ import annotations

from dataclasses import dataclass, field, replace
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from typing import ClassVar

from .utils import (
    LS_PROTONS_PER_KTON,
    SECONDS_PER_YEAR,
    WC_PROTONS_PER_KTON,
    calculate_expected_events,
    load_bkg_ls,
    load_bkg_wc,
    load_dsnb_flux,
    load_ibd_xsec,
    load_sig_eff_ls,
    load_sig_eff_wc,
    normalize_discrete_pdf,
    resample_quantity_linear,
)


FloatArray = NDArray[np.float64]



# ============================================================
# Configuration classes
# ============================================================


@dataclass
class InputFilesConfig:
    """Paths and unit conventions for input data files."""

    dsnb_flux: str | Path
    ibd_xsec: str | Path

    wc_signal_efficiency: str | Path
    ls_signal_efficiency: str | Path

    wc_background: str | Path
    ls_background: str | Path

    # Set this to 1.0e-41 when the text file stores
    # cross sections in units of 10^-41 cm^2.
    ibd_xsec_scale: float = 1.0e-41

    def __post_init__(self) -> None:
        self.dsnb_flux = Path(self.dsnb_flux)
        self.ibd_xsec = Path(self.ibd_xsec)

        self.wc_signal_efficiency = Path(
            self.wc_signal_efficiency
        )
        self.ls_signal_efficiency = Path(
            self.ls_signal_efficiency
        )

        self.wc_background = Path(self.wc_background)
        self.ls_background = Path(self.ls_background)



@dataclass
class WCConfig:
    """Configuration for the water Cherenkov detector."""

    enabled: bool = True

    detector_mass_kton: float = 187.0 
    exposure_years: float = 7.0

    energy_min: float = 22.0 
    energy_max: float = 47.5 
    energy_step: float = 0.1

    # Offset between neutrino and reconstructed energies.
    energy_offset_mev: float = 1.3

    # Overall signal normalization.
    signal_scale: float = 1.0

    # Overall background normalization.
    background_scale: float = 1.0

    # each bkg, systematics, ...


    # Reference exposure of the WC background template.
    # These are internal constants, not user-configurable parameters.
    _BACKGROUND_REFERENCE_MASS_KTON: ClassVar[float] = 22.5
    _BACKGROUND_REFERENCE_EXPOSURE_YEARS: ClassVar[float] = 2970.0 / 365.25
    _BACKGROUND_REFERENCE_BIN_WIDTH_MEV: ClassVar[float] = 2.0



@dataclass
class LSConfig:
    """Configuration for the liquid scintillator detector."""

    enabled: bool = True

    detector_mass_kton: float = 14.7
    exposure_years: float = 10.0

    energy_min: float = 10.0
    energy_max: float = 30.0
    energy_step: float = 0.1

    # Offset between neutrino and reconstructed energies.
    energy_offset_mev: float = 1.3

    # Overall signal normalization.
    signal_scale: float = 1.0

    # Overall background normalization.
    background_scale: float = 1.0

    # Reference exposure of the LS background template.
    # These are internal constants, not user-configurable parameters.
    _BACKGROUND_REFERENCE_MASS_KTON: ClassVar[float] = 14.7
    _BACKGROUND_REFERENCE_EXPOSURE_YEARS: ClassVar[float] = 10.0



@dataclass
class ToyConfig:
    """Configuration for pseudo-experiment generation."""

    enabled: bool = False

    number_of_toys: int = 1
    random_seed: int | None = None

    fluctuate_event_count: bool = True



@dataclass
class ScanConfig:
    """Configuration for likelihood scans."""

    enabled: bool = False

    # Signal strength
    signal_strength_min: float = 0.0
    signal_strength_max: float = 3.0
    number_of_points: int = 301

    # Background strength
    scan_background: bool = False

    background_strength_min: float = 0.2
    background_strength_max: float = 1.8
    background_number_of_points: int = 161

    # Common background constraint for single-detector fits
    background_norm_uncertainty: float | None = None

    # Detector-specific constraints for combined fit
    wc_background_norm_uncertainty: float | None = None
    ls_background_norm_uncertainty: float | None = None



@dataclass
class CarneConfig:
    """Top-level CARNE configuration."""

    input_files: InputFilesConfig

    wc: WCConfig = field(default_factory=WCConfig)
    ls: LSConfig = field(default_factory=LSConfig)
    toy: ToyConfig = field(default_factory=ToyConfig)
    scan: ScanConfig = field(default_factory=ScanConfig)



# ============================================================
# Result classes
# ============================================================


@dataclass
class SpectrumComponent:
    """One signal or background spectrum."""

    spectrum: FloatArray
    expected_events: float
    pdf: FloatArray



@dataclass
class DetectorSpectra:
    """All spectra associated with one detector."""

    energy: FloatArray

    signal: SpectrumComponent

    backgrounds: dict[str, SpectrumComponent]
    total_background: SpectrumComponent

    total: SpectrumComponent



@dataclass
class ToyDataset:
    """One binned pseudo-experiment."""

    energy: FloatArray
    counts: FloatArray
 


@dataclass
class ScanResult1D:
    """Result of a one-dimensional likelihood scan."""

    signal_strength: FloatArray
    negative_log_likelihood: FloatArray

    best_fit_signal_strength: float
    minimum_negative_log_likelihood: float



@dataclass
class ScanResult2D:
    """Result of a two-dimensional likelihood scan."""

    signal_strength: FloatArray
    background_strength: FloatArray

    # Shape: (n_background, n_signal)
    negative_log_likelihood: FloatArray

    best_fit_signal_strength: float
    best_fit_background_strength: float

    minimum_negative_log_likelihood: float



@dataclass
class CombinedScanResult(ScanResult1D):
    """Result of a combined WC+LS profile likelihood scan."""

    best_fit_background_strength_wc: float = 1.0
    best_fit_background_strength_ls: float = 1.0

    # Profiled beta values at each signal-strength grid point.
    profiled_background_strength_wc: FloatArray | None = None
    profiled_background_strength_ls: FloatArray | None = None



@dataclass
class CarneResult:
    """Complete result returned by run()."""

    wc_spectra: DetectorSpectra | None
    ls_spectra: DetectorSpectra | None

    wc_toys: list[ToyDataset] | None = None
    ls_toys: list[ToyDataset] | None = None

    wc_scan: ScanResult1D | ScanResult2D | None = None
    ls_scan: ScanResult1D | ScanResult2D | None = None
    combined_scan: CombinedScanResult | None = None



# ============================================================
# Internal helpers
# ============================================================


def create_energy_grid(
    energy_min: float,
    energy_max: float,
    energy_step: float,
) -> FloatArray:
    """Create an energy grid including the upper endpoint."""
    if energy_step <= 0:
        raise ValueError(
            "energy_step must be positive."
        )

    if energy_max <= energy_min:
        raise ValueError(
            "energy_max must be larger than energy_min."
        )

    number_of_steps = int(
        np.round(
            (energy_max - energy_min) / energy_step
        )
    )

    energy = np.linspace(
        energy_min,
        energy_max,
        number_of_steps + 1,
        dtype=float,
    )

    return energy



def make_spectrum_component(
    spectrum: FloatArray,
    energy: FloatArray,
) -> SpectrumComponent:
    """Create a validated SpectrumComponent."""
    spectrum = np.asarray(spectrum, dtype=float)
    energy = np.asarray(energy, dtype=float)

    if spectrum.shape != energy.shape:
        raise ValueError(
            "spectrum and energy must have the same shape."
        )

    if not np.all(np.isfinite(spectrum)):
        raise ValueError(
            "spectrum contains non-finite values."
        )

    # Small negative numerical values may arise from
    # interpolation. Values significantly below zero are rejected.
    if np.any(spectrum < -1.0e-12):
        raise ValueError(
            "spectrum contains negative values."
        )

    spectrum = np.clip(
        spectrum,
        a_min=0.0,
        a_max=None,
    )

    expected_events = calculate_expected_events(
        spectrum,
        energy,
    )

    if expected_events > 0:
        pdf = normalize_discrete_pdf(spectrum)
    else:
        pdf = np.zeros_like(spectrum)
        pdf[-1] = np.nan

    return SpectrumComponent(
        spectrum=spectrum,
        expected_events=expected_events,
        pdf=pdf,
    )



def add_spectra(
    components: list[SpectrumComponent],
) -> FloatArray:
    """Add multiple spectrum arrays."""
    if not components:
        raise ValueError(
            "At least one spectrum component is required."
        )

    return np.sum(
        [
            component.spectrum
            for component in components
        ],
        axis=0,
    )



def prepare_nominal_inputs(
    input_config: InputFilesConfig,
) -> dict[str, FloatArray]:
    """Load the common DSNB and IBD inputs."""
    flux_energy, dsnb_flux = load_dsnb_flux(
        input_config.dsnb_flux
    )

    xsec_energy, ibd_xsec = load_ibd_xsec(
        input_config.ibd_xsec,
        scale=input_config.ibd_xsec_scale,
    )

    return {
        "flux_energy": np.asarray(
            flux_energy,
            dtype=float,
        ),
        "dsnb_flux": np.asarray(
            dsnb_flux,
            dtype=float,
        ),
        "xsec_energy": np.asarray(
            xsec_energy,
            dtype=float,
        ),
        "ibd_xsec": np.asarray(
            ibd_xsec,
            dtype=float,
        ),
    }



# ============================================================
# Spectrum construction
# ============================================================


def build_wc_spectra(
    config: WCConfig,
    input_config: InputFilesConfig,
    nominal_inputs: dict[str, FloatArray],
) -> DetectorSpectra:
    """Build WC signal and background spectra."""
    energy = create_energy_grid(
        energy_min=config.energy_min,
        energy_max=config.energy_max,
        energy_step=config.energy_step,
    )

    neutrino_energy = (
        energy + config.energy_offset_mev
    )

    flux = resample_quantity_linear(
        energy_new=neutrino_energy,
        energy_original=nominal_inputs[
            "flux_energy"
        ],
        quantity_original=nominal_inputs[
            "dsnb_flux"
        ],
        left=0.0,
        right=0.0,
    )

    xsec = resample_quantity_linear(
        energy_new=neutrino_energy,
        energy_original=nominal_inputs[
            "xsec_energy"
        ],
        quantity_original=nominal_inputs[
            "ibd_xsec"
        ],
        left=0.0,
        right=0.0,
    )

    efficiency_energy, efficiency_original = (
        load_sig_eff_wc(
            input_config.wc_signal_efficiency
        )
    )

    efficiency = resample_quantity_linear(
        energy_new=energy,
        energy_original=efficiency_energy,
        quantity_original=efficiency_original,
        left=0.0,
        right=float(efficiency_original[-1]),
    )

    number_of_targets = (
        WC_PROTONS_PER_KTON
        * config.detector_mass_kton
    )

    exposure_seconds = (
        SECONDS_PER_YEAR
        * config.exposure_years
    )

    signal_spectrum = (
        flux
        * xsec
        * efficiency
        * number_of_targets
        * exposure_seconds
        * config.signal_scale
    )

    signal = make_spectrum_component(
        spectrum=signal_spectrum,
        energy=energy,
    )

    (
        background_energy,
        background_original,
    ) = load_bkg_wc(
        input_config.wc_background
    )

    backgrounds: dict[str, SpectrumComponent] = {}

    exposure_scale = (
        config.detector_mass_kton
        / config._BACKGROUND_REFERENCE_MASS_KTON
        * config.exposure_years
        / config._BACKGROUND_REFERENCE_EXPOSURE_YEARS
    )

    for name, original_spectrum in (
        background_original.items()
    ):

        original_spectrum_per_mev = (
            original_spectrum
            / config._BACKGROUND_REFERENCE_BIN_WIDTH_MEV
        )

        spectrum = resample_quantity_linear(
            energy_new=energy,
            energy_original=background_energy,
            quantity_original=original_spectrum_per_mev,
            left=0.0,
            right=0.0,
        )

        spectrum = (
            spectrum
            * exposure_scale
            * config.background_scale
        )

        backgrounds[name] = (
            make_spectrum_component(
                spectrum=spectrum,
                energy=energy,
            )
        )

    if backgrounds:
        total_background_spectrum = add_spectra(
            list(backgrounds.values())
        )
    else:
        total_background_spectrum = (
            np.zeros_like(energy)
        )

    total_background = make_spectrum_component(
        spectrum=total_background_spectrum,
        energy=energy,
    )

    total_spectrum = (
        signal.spectrum
        + total_background.spectrum
    )

    total = make_spectrum_component(
        spectrum=total_spectrum,
        energy=energy,
    )

    return DetectorSpectra(
        energy=energy,
        signal=signal,
        backgrounds=backgrounds,
        total_background=total_background,
        total=total,
    )



def build_ls_spectra(
    config: LSConfig,
    input_config: InputFilesConfig,
    nominal_inputs: dict[str, FloatArray],
) -> DetectorSpectra:
    """Build LS signal and background spectra."""
    energy = create_energy_grid(
        energy_min=config.energy_min,
        energy_max=config.energy_max,
        energy_step=config.energy_step,
    )

    neutrino_energy = (
        energy + config.energy_offset_mev
    )

    flux = resample_quantity_linear(
        energy_new=neutrino_energy,
        energy_original=nominal_inputs[
            "flux_energy"
        ],
        quantity_original=nominal_inputs[
            "dsnb_flux"
        ],
        left=0.0,
        right=0.0,
    )

    xsec = resample_quantity_linear(
        energy_new=neutrino_energy,
        energy_original=nominal_inputs[
            "xsec_energy"
        ],
        quantity_original=nominal_inputs[
            "ibd_xsec"
        ],
        left=0.0,
        right=0.0,
    )

    efficiency_energy, efficiency_original = (
        load_sig_eff_ls(
            input_config.ls_signal_efficiency
        )
    )

    efficiency = resample_quantity_linear(
        energy_new=energy,
        energy_original=efficiency_energy,
        quantity_original=efficiency_original,
        left=0.0,
        right=0.0,
    )

    number_of_targets = (
        LS_PROTONS_PER_KTON
        * config.detector_mass_kton
    )

    exposure_seconds = (
        SECONDS_PER_YEAR
        * config.exposure_years
    )

    signal_spectrum = (
        flux
        * xsec
        * efficiency
        * number_of_targets
        * exposure_seconds
        * config.signal_scale
    )

    signal = make_spectrum_component(
        spectrum=signal_spectrum,
        energy=energy,
    )

    (
        background_energy,
        background_original,
    ) = load_bkg_ls(
        input_config.ls_background
    )

    backgrounds: dict[str, SpectrumComponent] = {}

    # Scale relative to the reference exposure.
    exposure_scale = (
        config.detector_mass_kton
        / config._BACKGROUND_REFERENCE_MASS_KTON
        * config.exposure_years
        / config._BACKGROUND_REFERENCE_EXPOSURE_YEARS
    )

    for name, original_spectrum in background_original.items():

        # Input spectra are already in events/MeV.
        spectrum = resample_quantity_linear(
            energy_new=energy,
            energy_original=background_energy,
            quantity_original=original_spectrum,
            left=0.0,
            right=0.0,
        )

        spectrum *= exposure_scale * config.background_scale

        backgrounds[name] = make_spectrum_component(
            spectrum=spectrum,
            energy=energy,
        )

    if backgrounds:
        total_background_spectrum = add_spectra(
            list(backgrounds.values())
        )
    else:
        total_background_spectrum = (
            np.zeros_like(energy)
        )

    total_background = make_spectrum_component(
        spectrum=total_background_spectrum,
        energy=energy,
    )

    total_spectrum = (
        signal.spectrum
        + total_background.spectrum
    )

    total = make_spectrum_component(
        spectrum=total_spectrum,
        energy=energy,
    )

    return DetectorSpectra(
        energy=energy,
        signal=signal,
        backgrounds=backgrounds,
        total_background=total_background,
        total=total,
    )



# ============================================================
# Toy generation
# ============================================================


def create_toy_dataset(
    spectra: DetectorSpectra,
    rng: np.random.Generator,
    fluctuate_event_count: bool = True,
) -> ToyDataset:
    """Generate one binned toy dataset."""
    expected_counts = (
        spectra.total.spectrum[:-1]
        * np.diff(spectra.energy)
    )

    if fluctuate_event_count:
        counts = rng.poisson(
            expected_counts
        ).astype(float)
    else:
        counts = expected_counts.copy()

    return ToyDataset(
        energy=spectra.energy.copy(),
        counts=counts,
    )



def create_toy_datasets(
    spectra: DetectorSpectra,
    config: ToyConfig,
    rng: np.random.Generator,
) -> list[ToyDataset]:
    """Generate multiple toy datasets."""
    if config.number_of_toys < 1:
        raise ValueError(
            "number_of_toys must be at least 1."
        )

    return [
        create_toy_dataset(
            spectra=spectra,
            rng=rng,
            fluctuate_event_count=(
                config.fluctuate_event_count
            ),
        )
        for _ in range(config.number_of_toys)
    ]



# ============================================================
# Binned Poisson likelihood
# ============================================================


def calculate_poisson_nll(
    observed_counts: FloatArray,
    expected_counts: FloatArray,
) -> float:
    """Calculate a binned Poisson negative log-likelihood.

    Terms independent of the model are omitted.
    """
    observed_counts = np.asarray(
        observed_counts,
        dtype=float,
    )

    expected_counts = np.asarray(
        expected_counts,
        dtype=float,
    )

    if observed_counts.shape != expected_counts.shape:
        raise ValueError(
            "observed_counts and expected_counts "
            "must have the same shape."
        )

    if np.any(observed_counts < 0):
        raise ValueError(
            "observed_counts must be non-negative."
        )

    if np.any(expected_counts < 0):
        raise ValueError(
            "expected_counts must be non-negative."
        )

    expected_counts = np.clip(
        expected_counts,
        a_min=1.0e-300,
        a_max=None,
    )

    return float(
        np.sum(
            expected_counts
            - observed_counts
            * np.log(expected_counts)
        )
    )



def calculate_gaussian_penalty(
    value: float,
    nominal_value: float,
    sigma: float | None,
) -> float:
    """Calculate Gaussian penalty contribution to NLL."""

    if sigma is None:
        return 0.0

    if sigma <= 0.0:
        raise ValueError(
            "Gaussian constraint sigma must be positive."
        )

    return 0.5 * (
        (value - nominal_value) / sigma
    ) ** 2



def _scan_likelihood_1d(
    spectra: DetectorSpectra,
    observed_counts: FloatArray,
    config: ScanConfig,
) -> ScanResult1D:
    """Scan signal strength with fixed background."""

    signal_strength = np.linspace(
        config.signal_strength_min,
        config.signal_strength_max,
        config.number_of_points,
    )

    bin_widths = np.diff(spectra.energy)

    signal_counts = (
        spectra.signal.spectrum[:-1]
        * bin_widths
    )

    background_counts = (
        spectra.total_background.spectrum[:-1]
        * bin_widths
    )

    nll = np.empty_like(signal_strength)

    for index, mu in enumerate(signal_strength):

        expected_counts = (
            mu * signal_counts
            + background_counts
        )

        nll[index] = calculate_poisson_nll(
            observed_counts=observed_counts,
            expected_counts=expected_counts,
        )

    best_index = int(np.argmin(nll))

    return ScanResult1D(
        signal_strength=signal_strength,
        negative_log_likelihood=nll,
        best_fit_signal_strength=float(
            signal_strength[best_index]
        ),
        minimum_negative_log_likelihood=float(
            nll[best_index]
        ),
    )



def _scan_likelihood_2d(
    spectra: DetectorSpectra,
    observed_counts: FloatArray,
    config: ScanConfig,
) -> ScanResult2D:
    """Scan signal and background normalization parameters."""

    mu_values = np.linspace(
        config.signal_strength_min,
        config.signal_strength_max,
        config.number_of_points,
    )

    beta_values = np.linspace(
        config.background_strength_min,
        config.background_strength_max,
        config.background_number_of_points,
    )

    bin_widths = np.diff(spectra.energy)

    signal_counts = (
        spectra.signal.spectrum[:-1]
        * bin_widths
    )

    background_counts = (
        spectra.total_background.spectrum[:-1]
        * bin_widths
    )

    nll = np.empty(
        (len(beta_values), len(mu_values)),
        dtype=float,
    )

    for i, beta in enumerate(beta_values):

        penalty = calculate_gaussian_penalty(
            value=beta,
            nominal_value=1.0,
            sigma=config.background_norm_uncertainty,
        )

        for j, mu in enumerate(mu_values):

            expected_counts = (
                mu * signal_counts
                + beta * background_counts
            )

            nll[i, j] = (
                calculate_poisson_nll(
                    observed_counts=observed_counts,
                    expected_counts=expected_counts,
                )
                + penalty
            )

    best_index = np.unravel_index(
        np.argmin(nll),
        nll.shape,
    )

    best_beta_index = best_index[0]
    best_mu_index = best_index[1]

    return ScanResult2D(
        signal_strength=mu_values,
        background_strength=beta_values,
        negative_log_likelihood=nll,
        best_fit_signal_strength=float(
            mu_values[best_mu_index]
        ),
        best_fit_background_strength=float(
            beta_values[best_beta_index]
        ),
        minimum_negative_log_likelihood=float(
            nll[best_index]
        ),
    )



def scan_likelihood(
    spectra: DetectorSpectra,
    observed_counts: FloatArray,
    config: ScanConfig,
) -> ScanResult1D | ScanResult2D:
    """Run a 1D or 2D likelihood scan."""

    if config.scan_background:
        return _scan_likelihood_2d(
            spectra=spectra,
            observed_counts=observed_counts,
            config=config,
        )

    return _scan_likelihood_1d(
        spectra=spectra,
        observed_counts=observed_counts,
        config=config,
    )



def scan_combined_likelihood(
    wc_spectra: DetectorSpectra,
    wc_observed_counts: FloatArray,
    ls_spectra: DetectorSpectra,
    ls_observed_counts: FloatArray,
    config: ScanConfig,
) -> CombinedScanResult:
    """Perform a combined WC+LS likelihood scan.

    Signal strength mu is shared by WC and LS.
    Background strengths are independently profiled.
    """

    if config.scan_background:

        # Detector-specific nuisance configurations
        wc_config = replace(
            config,
            background_norm_uncertainty=(
                config.wc_background_norm_uncertainty
            ),
        )

        ls_config = replace(
            config,
            background_norm_uncertainty=(
                config.ls_background_norm_uncertainty
            ),
        )

        # Calculate individual 2D likelihoods
        wc_scan = _scan_likelihood_2d(
            spectra=wc_spectra,
            observed_counts=wc_observed_counts,
            config=wc_config,
        )

        ls_scan = _scan_likelihood_2d(
            spectra=ls_spectra,
            observed_counts=ls_observed_counts,
            config=ls_config,
        )

        # Find the background minimum for every mu
        wc_beta_indices = np.argmin(
            wc_scan.negative_log_likelihood,
            axis=0,
        )

        ls_beta_indices = np.argmin(
            ls_scan.negative_log_likelihood,
            axis=0,
        )

        # Profiled beta values as functions of mu
        profiled_beta_wc = (
            wc_scan.background_strength[wc_beta_indices]
        )

        profiled_beta_ls = (
            ls_scan.background_strength[ls_beta_indices]
        )

        # Profiled NLL as a function of mu
        wc_profile_nll = np.min(
            wc_scan.negative_log_likelihood,
            axis=0,
        )

        ls_profile_nll = np.min(
            ls_scan.negative_log_likelihood,
            axis=0,
        )

        signal_strength = wc_scan.signal_strength

    else:

        # Background-fixed likelihood
        wc_scan = _scan_likelihood_1d(
            spectra=wc_spectra,
            observed_counts=wc_observed_counts,
            config=config,
        )

        ls_scan = _scan_likelihood_1d(
            spectra=ls_spectra,
            observed_counts=ls_observed_counts,
            config=config,
        )

        wc_profile_nll = wc_scan.negative_log_likelihood
        ls_profile_nll = ls_scan.negative_log_likelihood

        signal_strength = wc_scan.signal_strength

        # Fixed background strength = 1
        profiled_beta_wc = np.ones_like(signal_strength)
        profiled_beta_ls = np.ones_like(signal_strength)

    # Check consistency of signal-strength grids
    if not np.array_equal(
        wc_scan.signal_strength,
        ls_scan.signal_strength,
    ):
        raise ValueError(
            "WC and LS signal-strength grids must match."
        )

    # Combine independently profiled NLLs
    combined_nll = (
        wc_profile_nll
        + ls_profile_nll
    )

    best_index = int(np.argmin(combined_nll))

    return CombinedScanResult(
        signal_strength=signal_strength,
        negative_log_likelihood=combined_nll,

        best_fit_signal_strength=float(
            signal_strength[best_index]
        ),

        minimum_negative_log_likelihood=float(
            combined_nll[best_index]
        ),

        best_fit_background_strength_wc=float(
            profiled_beta_wc[best_index]
        ),

        best_fit_background_strength_ls=float(
            profiled_beta_ls[best_index]
        ),

        profiled_background_strength_wc=profiled_beta_wc,
        profiled_background_strength_ls=profiled_beta_ls,
    )



# ============================================================
# Main workflow
# ============================================================


def run(
    config: CarneConfig,
) -> CarneResult:
    """Run the CARNE spectrum and toy workflow."""
    nominal_inputs = prepare_nominal_inputs(
        config.input_files
    )

    wc_spectra: DetectorSpectra | None = None
    ls_spectra: DetectorSpectra | None = None

    if config.wc.enabled:
        wc_spectra = build_wc_spectra(
            config=config.wc,
            input_config=config.input_files,
            nominal_inputs=nominal_inputs,
        )

    if config.ls.enabled:
        ls_spectra = build_ls_spectra(
            config=config.ls,
            input_config=config.input_files,
            nominal_inputs=nominal_inputs,
        )

    wc_toys: list[ToyDataset] | None = None
    ls_toys: list[ToyDataset] | None = None

    wc_scan: ScanResult1D | ScanResult2D | None = None
    ls_scan: ScanResult1D | ScanResult2D | None = None
    combined_scan: CombinedScanResult | None = None

    if config.toy.enabled:
        rng = np.random.default_rng(
            config.toy.random_seed
        )

        if wc_spectra is not None:
            wc_toys = create_toy_datasets(
                spectra=wc_spectra,
                config=config.toy,
                rng=rng,
            )

        if ls_spectra is not None:
            ls_toys = create_toy_datasets(
                spectra=ls_spectra,
                config=config.toy,
                rng=rng,
            )

    if config.scan.enabled:
        # For now, use an Asimov dataset when toys are disabled.
        if wc_spectra is not None:
            if wc_toys:
                wc_observed = wc_toys[0].counts
            else:
                wc_observed = (
                    wc_spectra.total.spectrum[:-1]
                    * np.diff(wc_spectra.energy)
                )

            wc_scan = scan_likelihood(
                spectra=wc_spectra,
                observed_counts=wc_observed,
                config=config.scan,
            )

        if ls_spectra is not None:
            if ls_toys:
                ls_observed = ls_toys[0].counts
            else:
                ls_observed = (
                    ls_spectra.total.spectrum[:-1]
                    * np.diff(ls_spectra.energy)
                )

            ls_scan = scan_likelihood(
                spectra=ls_spectra,
                observed_counts=ls_observed,
                config=config.scan,
            )

        if (
            wc_spectra is not None
            and ls_spectra is not None
        ):

            combined_scan = scan_combined_likelihood(
                wc_spectra=wc_spectra,
                wc_observed_counts=wc_observed,
                ls_spectra=ls_spectra,
                ls_observed_counts=ls_observed,
                config=config.scan,
            )

    return CarneResult(
        wc_spectra=wc_spectra,
        ls_spectra=ls_spectra,
        wc_toys=wc_toys,
        ls_toys=ls_toys,
        wc_scan=wc_scan,
        ls_scan=ls_scan,
        combined_scan=combined_scan,
    )


