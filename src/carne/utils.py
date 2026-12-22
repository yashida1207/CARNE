# src/carne/utils.py

from __future__ import annotations

from pathlib import Path
from typing import TypeAlias

import numpy as np
from numpy.typing import NDArray


FloatArray: TypeAlias = NDArray[np.float64]



# ============================================================
# Physical and detector constants
# ============================================================

# Number of seconds in one Julian year.
SECONDS_PER_YEAR: float = 365.25 * 24.0 * 60.0 * 60.0

# Approximate number of free protons per kiloton of water.
#
# 1 kiloton = 10^9 g
# Molecular mass of H2O ~ 18 g/mol
# Two hydrogen atoms per molecule.
WC_PROTONS_PER_KTON: float = 6.69e31

# Approximate number of free protons per kiloton of
# liquid scintillator.
#
# This value depends on the actual scintillator composition.
# Replace it if a more accurate detector-specific value is known.
LS_PROTONS_PER_KTON: float = 7.15e31



# ============================================================
# Basic validation helpers
# ============================================================


def _as_float_array(
    values: NDArray[np.floating] | list[float],
    *,
    name: str,
) -> FloatArray:
    """Convert input values to a one-dimensional float array."""
    array = np.asarray(values, dtype=float)

    if array.ndim != 1:
        raise ValueError(
            f"{name} must be a one-dimensional array."
        )

    if array.size == 0:
        raise ValueError(
            f"{name} must not be empty."
        )

    if not np.all(np.isfinite(array)):
        raise ValueError(
            f"{name} contains non-finite values."
        )

    return array



def _validate_energy_array(
    energy: FloatArray,
    *,
    name: str,
) -> None:
    """Validate that an energy array is strictly increasing."""
    if energy.size < 2:
        raise ValueError(
            f"{name} must contain at least two points."
        )

    differences = np.diff(energy)

    if not np.all(differences > 0.0):
        raise ValueError(
            f"{name} must be strictly increasing."
        )



def _validate_file_path(
    file_path: str | Path,
) -> Path:
    """Check that an input file exists."""
    path = Path(file_path).expanduser()

    if not path.exists():
        raise FileNotFoundError(
            f"Input file was not found: {path}"
        )

    if not path.is_file():
        raise ValueError(
            f"Input path is not a file: {path}"
        )

    return path



# ============================================================
# Generic text-file loaders
# ============================================================


def load_table(
    file_path: str | Path,
    *,
    delimiter: str | None = None,
    skiprows: int = 0,
    comments: str | None = "#",
) -> FloatArray:
    """Load a numerical table from a text file.

    Parameters
    ----------
    file_path
        Path to the input file.

    delimiter
        Column delimiter. If None, arbitrary whitespace is used.

    skiprows
        Number of rows to skip from the beginning of the file.

    comments
        Character used to indicate comments.

    Returns
    -------
    numpy.ndarray
        Two-dimensional array with shape
        ``(number_of_rows, number_of_columns)``.
    """
    path = _validate_file_path(file_path)

    try:
        table = np.loadtxt(
            path,
            dtype=float,
            delimiter=delimiter,
            skiprows=skiprows,
            comments=comments,
            ndmin=2,
        )
    except ValueError as error:
        raise ValueError(
            f"Could not parse numerical data from {path}: "
            f"{error}"
        ) from error

    if table.size == 0:
        raise ValueError(
            f"Input file is empty: {path}"
        )

    if table.ndim != 2:
        raise ValueError(
            f"Input data must be a two-dimensional table: "
            f"{path}"
        )

    if not np.all(np.isfinite(table)):
        raise ValueError(
            f"Input file contains non-finite values: {path}"
        )

    return np.asarray(table, dtype=float)



def load_two_column_data(
    file_path: str | Path,
    *,
    delimiter: str | None = None,
    skiprows: int = 0,
    comments: str | None = "#",
) -> tuple[FloatArray, FloatArray]:
    """Load a two-column numerical text file.

    The first column is interpreted as energy and the second
    column as the corresponding quantity.
    """
    table = load_table(
        file_path=file_path,
        delimiter=delimiter,
        skiprows=skiprows,
        comments=comments,
    )

    if table.shape[1] != 2:
        raise ValueError(
            "Expected exactly two columns in "
            f"{Path(file_path)}, but found "
            f"{table.shape[1]} columns."
        )

    energy = np.asarray(
        table[:, 0],
        dtype=float,
    )

    quantity = np.asarray(
        table[:, 1],
        dtype=float,
    )

    _validate_energy_array(
        energy,
        name=f"energy in {Path(file_path)}",
    )

    return energy, quantity



# ============================================================
# Physics input loaders
# ============================================================


def load_dsnb_flux(
    file_path: str | Path,
) -> tuple[FloatArray, FloatArray]:
    """Load a DSNB flux file.

    Expected format
    ---------------
    Column 1:
        Neutrino energy in MeV.

    Column 2:
        DSNB flux, typically in
        cm^-2 s^-1 MeV^-1.
    """
    energy, flux = load_two_column_data(
        file_path
    )

    if np.any(flux < 0.0):
        raise ValueError(
            "DSNB flux contains negative values: "
            f"{file_path}"
        )

    return energy, flux



def load_ibd_xsec(
    file_path: str | Path,
    *,
    scale: float = 1.0,
) -> tuple[FloatArray, FloatArray]:
    """Load an inverse-beta-decay cross-section file.

    Parameters
    ----------
    file_path
        Two-column file containing energy and cross section.

    scale
        Multiplicative conversion factor applied to the second
        column. For example, use ``1.0e-41`` when values in the
        file are expressed in units of 10^-41 cm^2.
    """
    if not np.isfinite(scale):
        raise ValueError(
            "IBD cross-section scale must be finite."
        )

    if scale <= 0.0:
        raise ValueError(
            "IBD cross-section scale must be positive."
        )

    energy, cross_section = load_two_column_data(
        file_path
    )

    cross_section = cross_section * scale

    if np.any(cross_section < 0.0):
        raise ValueError(
            "IBD cross section contains negative values: "
            f"{file_path}"
        )

    return energy, cross_section



def load_sig_eff_wc(
    file_path: str | Path,
) -> tuple[FloatArray, FloatArray]:
    """Load WC signal efficiency."""
    energy, efficiency = load_two_column_data(
        file_path
    )

    _validate_efficiency(
        efficiency,
        detector_name="WC",
        file_path=file_path,
    )

    return energy, efficiency



def load_sig_eff_ls(
    file_path: str | Path,
) -> tuple[FloatArray, FloatArray]:
    """Load LS signal efficiency."""
    energy, efficiency = load_two_column_data(
        file_path
    )

    _validate_efficiency(
        efficiency,
        detector_name="LS",
        file_path=file_path,
    )

    return energy, efficiency



def _validate_efficiency(
    efficiency: FloatArray,
    *,
    detector_name: str,
    file_path: str | Path,
) -> None:
    """Validate a detector efficiency array."""
    if np.any(efficiency < 0.0):
        raise ValueError(
            f"{detector_name} efficiency contains "
            f"negative values: {file_path}"
        )

    if np.any(efficiency > 1.0 + 1.0e-12):
        raise ValueError(
            f"{detector_name} efficiency contains values "
            f"larger than one: {file_path}"
        )



# ============================================================
# Background loaders
# ============================================================


def load_background_table(
    file_path: str | Path,
    *,
    component_names: list[str] | tuple[str, ...] | None = None,
) -> tuple[FloatArray, dict[str, FloatArray]]:
    """Load one or more background spectra.

    Supported formats
    -----------------
    A two-column file is interpreted as::

        energy  background

    A file with three or more columns is interpreted as::

        energy  component_1  component_2  ...

    Parameters
    ----------
    file_path
        Background input file.

    component_names
        Optional names for the background columns. Its length
        must equal the number of columns after the energy column.

        If omitted, names such as ``background_1`` and
        ``background_2`` are generated automatically.

    Returns
    -------
    energy
        Energy grid from the first column.

    backgrounds
        Dictionary mapping each component name to its spectrum.
    """
    table = load_table(file_path)

    number_of_columns = table.shape[1]

    if number_of_columns < 2:
        raise ValueError(
            "A background file must contain at least "
            f"two columns: {file_path}"
        )

    energy = np.asarray(
        table[:, 0],
        dtype=float,
    )

    _validate_energy_array(
        energy,
        name=f"background energy in {Path(file_path)}",
    )

    number_of_components = number_of_columns - 1

    if component_names is None:
        if number_of_components == 1:
            names = ["background"]
        else:
            names = [
                f"background_{index + 1}"
                for index in range(
                    number_of_components
                )
            ]
    else:
        names = list(component_names)

        if len(names) != number_of_components:
            raise ValueError(
                "The number of component names does not "
                "match the number of background columns. "
                f"Found {number_of_components} background "
                f"columns but received {len(names)} names."
            )

        if len(set(names)) != len(names):
            raise ValueError(
                "Background component names must be unique."
            )

    backgrounds: dict[str, FloatArray] = {}

    for column_index, name in enumerate(
        names,
        start=1,
    ):
        spectrum = np.asarray(
            table[:, column_index],
            dtype=float,
        )

        if np.any(spectrum < 0.0):
            raise ValueError(
                f"Background component '{name}' contains "
                f"negative values: {file_path}"
            )

        backgrounds[name] = spectrum

    return energy, backgrounds



def load_bkg_wc(
    file_path: str | Path,
) -> tuple[FloatArray, dict[str, FloatArray]]:
    """Load WC background spectra.

    By default, background component names are generated from
    the number of columns in the input file.
    """
    return load_background_table(file_path)



def load_bkg_ls(
    file_path: str | Path,
) -> tuple[FloatArray, dict[str, FloatArray]]:
    """Load LS background spectra.

    By default, background component names are generated from
    the number of columns in the input file.
    """
    return load_background_table(file_path)



# ============================================================
# Interpolation and numerical operations
# ============================================================


def resample_quantity_linear(
    energy_new: FloatArray,
    energy_original: FloatArray,
    quantity_original: FloatArray,
    *,
    left: float | None = None,
    right: float | None = None,
) -> FloatArray:
    """Linearly interpolate a quantity onto a new energy grid.

    Parameters
    ----------
    energy_new
        Target energy grid.

    energy_original
        Original energy grid.

    quantity_original
        Quantity defined on ``energy_original``.

    left
        Value assigned below the original energy range.

        If None, the first value of ``quantity_original`` is
        used, reproducing NumPy's default behavior.

    right
        Value assigned above the original energy range.

        If None, the last value of ``quantity_original`` is
        used, reproducing NumPy's default behavior.

    Returns
    -------
    numpy.ndarray
        Interpolated quantity evaluated on ``energy_new``.
    """
    energy_new = _as_float_array(
        energy_new,
        name="energy_new",
    )

    energy_original = _as_float_array(
        energy_original,
        name="energy_original",
    )

    quantity_original = _as_float_array(
        quantity_original,
        name="quantity_original",
    )

    if (
        energy_original.shape
        != quantity_original.shape
    ):
        raise ValueError(
            "energy_original and quantity_original "
            "must have the same shape."
        )

    _validate_energy_array(
        energy_original,
        name="energy_original",
    )

    if left is None:
        left_value = float(
            quantity_original[0]
        )
    else:
        left_value = float(left)

    if right is None:
        right_value = float(
            quantity_original[-1]
        )
    else:
        right_value = float(right)

    if not np.isfinite(left_value):
        raise ValueError(
            "left interpolation value must be finite."
        )

    if not np.isfinite(right_value):
        raise ValueError(
            "right interpolation value must be finite."
        )

    interpolated = np.interp(
        x=energy_new,
        xp=energy_original,
        fp=quantity_original,
        left=left_value,
        right=right_value,
    )

    return np.asarray(
        interpolated,
        dtype=float,
    )



def calculate_expected_events(
    spectrum: FloatArray,
    energy: FloatArray,
) -> float:
    """Integrate a differential event spectrum.

    This uses the left-bin rectangular rule:

        sum(spectrum[:-1] * diff(energy))

    This is intentionally kept consistent with the original
    CARNE prototype.
    """
    spectrum = _as_float_array(
        spectrum,
        name="spectrum",
    )

    energy = _as_float_array(
        energy,
        name="energy",
    )

    if spectrum.shape != energy.shape:
        raise ValueError(
            "spectrum and energy must have the same shape."
        )

    _validate_energy_array(
        energy,
        name="energy",
    )

    expected_events = np.sum(
        spectrum[:-1] * np.diff(energy)
    )

    return float(expected_events)



def normalize_discrete_pdf(
    spectrum: FloatArray,
) -> FloatArray:
    """Normalize spectrum values into a discrete PDF.

    The PDF is defined for the intervals represented by
    ``spectrum[:-1]``. The final array entry corresponds to the
    upper edge of the final bin and is therefore set to NaN.

    This preserves the convention used in the original
    CARNE prototype.
    """
    spectrum = _as_float_array(
        spectrum,
        name="spectrum",
    )

    if spectrum.size < 2:
        raise ValueError(
            "spectrum must contain at least two points."
        )

    if np.any(spectrum < 0.0):
        raise ValueError(
            "spectrum must not contain negative values."
        )

    normalization = float(
        np.sum(spectrum[:-1])
    )

    if normalization <= 0.0:
        raise ValueError(
            "Cannot normalize a spectrum whose total "
            "bin weight is zero."
        )

    pdf = np.empty_like(
        spectrum,
        dtype=float,
    )

    pdf[:-1] = (
        spectrum[:-1] / normalization
    )

    pdf[-1] = np.nan

    return pdf


