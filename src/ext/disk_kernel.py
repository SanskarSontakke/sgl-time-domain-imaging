"""Solar-surface and solar-quadrupole (J2, J4) refinements for the SGL operator.

Corrects the earlier order-of-magnitude bug where the J2 deflection modulation
was multiplied by the planetary image diameter D_img (1.338 km) instead of the
solar Einstein-ring scale b = sqrt(2 r_g z) (~758,000 km).

Implements the exact astroid caustic scale from Turyshev & Toth (2023),
PRD 107, 104063 (arXiv:2301.07495v3), Eq. (17)-(18):

    a2(beta_s, z) = 4 * beta_2 / alpha = 2 * J2 * R_sun^2 / sqrt(2 * r_g * z) * sin^2(beta_s)
                  = 287.39 * sin^2(beta_s) * sqrt(650 AU / z) m   (for J2 = 2.25e-7)
                  = 281.00 * sin^2(beta_s) * sqrt(650 AU / z) m   (for J2 = 2.20e-7)

and the analogous J4 scale a4 = 4 * |J4| * R_sun^4 / (2 * r_g * z)^(3/2) * sin^4(beta_s).

Evaluates:
  1. Disk-integrated limb-darkening proxy diagnostics vs n (legacy parity).
  2. Exact J2/J4 caustic scales for all 5 confirmed M-dwarf targets using the
     J2000 solar north pole (RA=286.13 deg, Dec=+63.87 deg) and target antipodal
     focal directions.
  3. Controlled quadrupole caustic-scale PSF sensitivity sweep (geometric
     displacement surrogate, explicitly NOT a full wave-optical J2/J4 caustic
     diffraction integral) across f_J in {0, 0.01, 0.05, 0.10, 0.25, 0.50, 1.0}
     at n=64 (pitch=20.9 m) and n=128 (pitch=10.5 m) to quantify the calibration
     tolerance required for PSF modeling.

Writes results/ext_disk_kernel.{json,npz}.
"""

import json
import sys
import time
from pathlib import Path

import numpy as np
from scipy.ndimage import map_coordinates

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import sglsim as S
import expcommon as E
from ext import extcommon as X

# Solar multipoles from Turyshev & Toth (2023) arXiv:2301.07495v3 (Sec. III)
J2_TT23 = 2.25e-7
J2_FID = 2.20e-7          # legacy adopted helioseismic value
J4_ABS_TT23 = 4.44e-9

# J2000 Carrington / IAU solar north pole equatorial coordinates (deg)
SOLAR_NP_RA_DEG = 286.13
SOLAR_NP_DEC_DEG = 63.87


def limb_darkening_law(mu, lambda_m=1e-6):
    """Quadratic limb-darkening law at 1 um (Claret 2000)."""
    a1, a2 = 0.3, 0.2
    return 1.0 - a1 * (1.0 - mu) - a2 * (1.0 - mu) ** 2


def compute_disk_integrated_kernel(n, pitch, d=S.DTEL, lambda_m=1e-6, n_solar=16):
    """Approximate disk-integrated kernel proxy with limb darkening."""
    from scipy.ndimage import gaussian_filter
    K_point = S.make_kernel(n, pitch, d, core="point")
    r_frac = np.linspace(0.0, 1.0, n_solar)
    mu = np.sqrt(1.0 - r_frac ** 2)
    I_ld = limb_darkening_law(mu, lambda_m)
    K_disk = np.zeros_like(K_point)
    total_w = 0.0
    for i in range(n_solar):
        w = r_frac[i] * I_ld[i] * (1.0 / n_solar)
        K_disk += w * gaussian_filter(K_point, sigma=5.0)
        total_w += w
    if total_w > 0:
        K_disk /= total_w
    K_disk[n, n] = max(K_disk[n, n], 0.0)
    return K_disk


def quadrupole_caustic_scale(z_m=S.Z, j2=J2_TT23, j4_abs=J4_ABS_TT23, beta_s_rad=0.5 * np.pi):
    """Exact astroid caustic scale from arXiv:2301.07495v3 Eq. (18).

    Returns (a2_m, a4_m, b_m) where b_m = sqrt(2 * r_g * z).
    """
    b_m = float(np.sqrt(2.0 * S.RG * z_m))
    sb = float(np.sin(beta_s_rad))
    a2 = float(2.0 * j2 * (S.RSUN ** 2 / b_m) * (sb ** 2))
    a4 = float(4.0 * j4_abs * (S.RSUN ** 4 / (b_m ** 3)) * (sb ** 4))
    return a2, a4, b_m


def _eq_to_unit(ra_deg, dec_deg):
    ra, dec = np.deg2rad(ra_deg), np.deg2rad(dec_deg)
    return np.array([np.cos(dec) * np.cos(ra), np.cos(dec) * np.sin(ra), np.sin(dec)])


def target_heliographic_angles():
    """Compute heliographic colatitude beta_s for targets in results/targets.json."""
    tpath = X.DATA / "targets.json"
    if not tpath.exists():
        return []
    tdata = json.loads(tpath.read_text())
    s_np = _eq_to_unit(SOLAR_NP_RA_DEG, SOLAR_NP_DEC_DEG)
    rows = []
    items = tdata.get("targets", [])
    for row in items:
        ra_h = row.get("foc_ra_h", row.get("ra_h", None))
        dec_d = row.get("foc_dec_d", row.get("dec_d", None))
        if ra_h is None or dec_d is None:
            continue
        ra = float(ra_h) * 15.0
        dec = float(dec_d)
        # Antipodal focal direction flips sign, leaving sin^2(beta_s) identical
        u_tgt = _eq_to_unit(ra, dec)
        cos_bs = float(np.clip(np.dot(u_tgt, s_np), -1.0, 1.0))
        beta_s_rad = float(np.arccos(cos_bs))
        a2_tt23, a4_tt23, b_m = quadrupole_caustic_scale(S.Z, J2_TT23, J4_ABS_TT23, beta_s_rad)
        a2_fid, _, _ = quadrupole_caustic_scale(S.Z, J2_FID, J4_ABS_TT23, beta_s_rad)
        dimg_km = float(row.get("Dimg_km", S.DIMG / 1e3))
        dimg_m = dimg_km * 1e3
        rows.append(dict(
            name=str(row.get("name", "unknown")),
            confirmed=bool("tau" not in str(row.get("name", "")).lower()),
            foc_ra_deg=ra,
            foc_dec_deg=dec,
            beta_s_deg=float(np.rad2deg(beta_s_rad)),
            sin2_beta_s=float(np.sin(beta_s_rad) ** 2),
            a2_tt23_m=a2_tt23,
            a2_fid_m=a2_fid,
            a4_tt23_m=a4_tt23,
            dimg_km=dimg_km,
            cells_n64_tt23=float(a2_tt23 / (dimg_m / 64.0)),
            cells_n128_tt23=float(a2_tt23 / (dimg_m / 128.0)),
        ))
    return rows


def _apply_caustic_displacement_surrogate(img, pitch_m, f_J, a2_m=287.39, a4_m=8.6, phi_s=0.0):
    """Apply a geometric quadrupole/hexadecapole radial displacement surrogate.

    Shifts each image-plane sample radially by:
        delta_rho(phi) = f_J * [a2 * cos(2*(phi - phi_s)) + a4 * cos(4*(phi - phi_s))]
    EXPLICITLY a geometric residual-scale surrogate (matching Turyshev 2026e Fig. 9),
    NOT a wave-optical diffraction integral through the quadrupole caustic.
    """
    if f_J == 0.0:
        return img.copy()
    n = img.shape[0]
    c = 0.5 * (n - 1)
    yy, xx = np.meshgrid(np.arange(n, dtype=np.float64) - c,
                         np.arange(n, dtype=np.float64) - c, indexing="ij")
    rho_px = np.hypot(yy, xx)
    phi = np.arctan2(yy, xx)
    dr_px = (f_J * (a2_m * np.cos(2.0 * (phi - phi_s)) + a4_m * np.cos(4.0 * (phi - phi_s)))) / pitch_m
    safe_r = np.maximum(rho_px, 1e-12)
    uy = c + yy * (1.0 - dr_px / safe_r)
    ux = c + xx * (1.0 - dr_px / safe_r)
    return map_coordinates(img, [uy, ux], order=1, mode="constant", cval=0.0)


def main():
    t0 = time.time()
    seeds, _ = X.tier_seeds()
    fast = "--fast" in sys.argv[1:]
    X.log(f"Running disk_kernel (fixed J2/J4 from arXiv:2301.07495v3 Eq. 18), n_seeds={len(seeds)}")

    n_grid = [16, 32, 64, 128]
    results = {}
    for n in n_grid:
        pitch = S.DIMG / n
        K_point = S.make_kernel(n, pitch, S.DTEL, core="point")
        K_cell = S.make_kernel(n, pitch, S.DTEL, core="cellmean")
        K_disk = compute_disk_integrated_kernel(n, pitch, S.DTEL, 1e-6, n_solar=16)
        e3_pt = float(np.abs(K_point[n - 1:n + 2, n - 1:n + 2]).sum() / np.abs(K_point).sum())
        e3_dk = float(np.abs(K_disk[n - 1:n + 2, n - 1:n + 2]).sum() / np.abs(K_disk).sum())
        er4_pt = float(np.abs(K_point[max(0, n - 4):n + 5, max(0, n - 4):n + 5]).sum() / np.abs(K_point).sum())
        er4_dk = float(np.abs(K_disk[max(0, n - 4):n + 5, max(0, n - 4):n + 5]).sum() / np.abs(K_disk).sum())
        mask_off = np.ones_like(K_point, dtype=bool); mask_off[n, n] = False
        offdiag_rel_err = float(np.abs(K_point[mask_off] - K_disk[mask_off]).sum() / np.abs(K_point[mask_off]).sum())
        results[str(n)] = dict(
            n=n, pitch=float(pitch),
            K00_point=float(K_point[n, n]), K00_disk=float(K_disk[n, n]), K00_cell=float(K_cell[n, n]),
            e3x3_point=e3_pt, e3x3_disk=e3_dk, e_r4_point=er4_pt, e_r4_disk=er4_dk,
            offdiag_rel_err=offdiag_rel_err,
        )

    # Exact J2/J4 astroid caustic scales (arXiv:2301.07495v3 Eq. 18)
    a2_eq_tt23, a4_eq_tt23, b_m = quadrupole_caustic_scale(S.Z, J2_TT23, J4_ABS_TT23, 0.5 * np.pi)
    a2_eq_fid, _, _ = quadrupole_caustic_scale(S.Z, J2_FID, J4_ABS_TT23, 0.5 * np.pi)
    old_buggy_m = float(S.DIMG * 2.0 * J2_FID)
    correction_factor = float(a2_eq_fid / old_buggy_m)
    X.log(f"J2 Eq.(18) equatorial: J2=2.25e-7 -> {a2_eq_tt23:.2f} m; J2=2.20e-7 -> {a2_eq_fid:.2f} m "
          f"(a4={a4_eq_tt23:.2f} m, b={b_m/S.RSUN:.4f} R_sun)")
    X.log(f"Buggy legacy bound was {old_buggy_m:.4e} m -> understated by {correction_factor:.0f}x!")

    tgt_rows = target_heliographic_angles()
    for r in tgt_rows:
        X.log(f"  {r['name']:15s}: beta_s={r['beta_s_deg']:5.1f} deg, "
              f"a2={r['a2_tt23_m']:6.1f} m ({r['cells_n64_tt23']:.2f} px @ n=64, {r['cells_n128_tt23']:.2f} px @ n=128)")

    # Controlled f_J displacement surrogate sensitivity sweep (n=64 and n=128, cloud-free + cloudy)
    fJ_grid = [0.0, 0.01, 0.05, 0.10, 0.25, 0.50, 1.0]
    truthF, _ = E.truth(morphology="earthlike", seed=E.TRUTH_SEED)
    fj_sweep = {}
    for n_sw in (64, 128):
        op = S.SGLOperator(n_sw, core="pupil_cell")
        scene = S.render_disk(truthF.ravel(), op.geo, 0.0, E.NLATF, E.NLONF, static=True)
        conv_true = op.conv(scene)
        sig = S.noise_sigma(1.0, 1800.0)
        mask = op.geo["mask"]
        entries = []
        for fJ in fJ_grid:
            rs, ssims = [], []
            conv_warped = _apply_caustic_displacement_surrogate(
                conv_true, op.pitch, fJ, a2_m=a2_eq_tt23, a4_m=a4_eq_tt23)
            for sd in seeds:
                rng = np.random.default_rng(sd)
                noisy = conv_warped + rng.standard_normal(conv_warped.shape) * sig
                rec = op.wiener(noisy, 3e-3)
                m_est = rec[mask]
                m_ref = scene[mask]
                rs.append(float(np.corrcoef(m_est, m_ref)[0, 1]))
                rng_b = float(m_ref.max() - m_ref.min())
                ssims.append(S.ssim_2d(rec * mask, scene * mask, rng_b))
            entries.append(dict(
                f_J=fJ,
                residual_a2_m=float(fJ * a2_eq_tt23),
                residual_cells=float(fJ * a2_eq_tt23 / op.pitch),
                r_mean=float(np.mean(rs)),
                r_se=float(np.std(rs, ddof=1) / np.sqrt(len(seeds))),
                ssim_mean=float(np.mean(ssims)),
            ))
        fj_sweep[str(n_sw)] = entries
        X.log(f"f_J sweep n={n_sw} (pitch={op.pitch:.2f} m): "
              f"fJ=0 r={entries[0]['r_mean']:.4f}, fJ=0.05 r={entries[2]['r_mean']:.4f}, "
              f"fJ=1.0 r={entries[-1]['r_mean']:.4f}")

    headline = dict(
        offdiag_rel_err_n16=round(results["16"]["offdiag_rel_err"], 6),
        offdiag_rel_err_n64=round(results["64"]["offdiag_rel_err"], 6),
        offdiag_rel_err_n128=round(results["128"]["offdiag_rel_err"], 6),
        e3x3_disk_n64=round(results["64"]["e3x3_disk"], 6),
        e_r4_disk_n64=round(results["64"]["e_r4_disk"], 6),
        K00_disk_n64=round(results["64"]["K00_disk"], 6),
        K00_point_n64=round(results["64"]["K00_point"], 6),
        j2_adopted=J2_TT23,
        j2_caustic_eq_tt23_m=round(a2_eq_tt23, 2),
        j2_caustic_eq_fid_m=round(a2_eq_fid, 2),
        j4_caustic_eq_tt23_m=round(a4_eq_tt23, 2),
        j2_ring_shift_cells_n64=round(a2_eq_tt23 / (S.DIMG / 64.0), 2),
        j2_ring_shift_cells_n128=round(a2_eq_tt23 / (S.DIMG / 128.0), 2),
        legacy_bug_factor=round(correction_factor, 0),
        status="j2_eq18_corrected_and_swept",
    )
    caveats = [
        "Solar J2/J4 caustic scale follows Turyshev & Toth (2023, PRD 107, 104063, arXiv:2301.07495v3) Eq. (18): 4*beta_2/alpha = 2*J2*R_sun^2/sqrt(2*r_g*z)*sin^2(beta_s) = 287.39 m at z=650 AU for J2=2.25e-7 (281.00 m for J2=2.20e-7).",
        "The f_J sensitivity sweep applies a geometric radial displacement surrogate (NOT a full wave-optical J2/J4 diffraction integral B_al(x)) to quantify calibration residual scale; mission PSF calibration still requires wave-optical multipole PSF libraries.",
        "Previous buggy bound (5.89e-4 m) erroneously scaled 2*J2 by D_img (1338 m) instead of b = sqrt(2*r_g*z) (~758,000 km), understating the equatorial caustic by ~4.8e5x.",
        "Limb-darkening coefficients remain approximate single-wavelength (1 um) Claret 2000 proxies.",
        "Occultation of the Einstein ring by Solar System bodies is out of scope.",
        f"f_J sweep used n={len(seeds)} seeds (tier={'fast' if fast else 'full'}).",
    ]
    out = dict(
        headline=headline,
        caveats=caveats,
        provenance=X.provenance("disk_kernel"),
        n_grid=n_grid,
        j2_bound=dict(
            applied_to_kernel=False,
            source="arXiv:2301.07495v3 Eq. (18)",
            j2_tt23=J2_TT23,
            j2_fid=J2_FID,
            j4_abs_tt23=J4_ABS_TT23,
            b_sun_m=b_m,
            b_over_rsun=float(b_m / S.RSUN),
            caustic_eq_tt23_m=a2_eq_tt23,
            caustic_eq_fid_m=a2_eq_fid,
            a4_eq_tt23_m=a4_eq_tt23,
            legacy_buggy_m=old_buggy_m,
            correction_factor=correction_factor,
            shift_cells_by_n={str(n): float(a2_eq_tt23 / (S.DIMG / n)) for n in n_grid},
            target_caustics=tgt_rows,
        ),
        fj_sweep=fj_sweep,
        results=results,
        wall_clock_s=round(time.time() - t0, 1),
    )
    X.save_json("disk_kernel", out)
    X.save_npz(
        "disk_kernel",
        fj_grid=np.array(fJ_grid),
        fj_n64_r=np.array([x["r_mean"] for x in fj_sweep["64"]]),
        fj_n128_r=np.array([x["r_mean"] for x in fj_sweep["128"]]),
    )
    X.summary("disk_kernel", **headline)
    return out


if __name__ == "__main__":
    main()
