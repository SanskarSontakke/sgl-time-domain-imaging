"""Paper II Section 4: 3D Spin Dynamics, Seasonal Obliquity, M-Dwarf Multi-Epoch
Campaigns, Continuous-Scan Lissajous Trajectories, and 2D Sharpness Spin Recovery.
"""

import time
import numpy as np

from paper2 import p2common as P2
import expcommon as E
import sglsim as S


def _sharpness_and_neg_entropy(s_map):
    m = s_map.reshape(E.NLAT, E.NLON)
    gx = np.diff(m, axis=1)
    gy = np.diff(m, axis=0)
    sharp = float(np.mean(gx ** 2) + np.mean(gy ** 2))
    p = np.clip(m.ravel() - m.min() + 1e-9, 1e-9, None)
    p /= p.sum()
    neg_ent = float(np.sum(p * np.log(p)))
    return sharp, neg_ent


def lissajous_kinematics(camp, drift_amp_cells=0.35):
    """Compare continuous Lissajous scan kinematics vs Paper I stop-and-dwell budget."""
    pitch = S.DIMG / camp.n
    # Paper I slew allocation t_slew = 30 s over Mp*(nbin-1) = 4080 intra-pass steps
    n_hops = camp.mp * (camp.nbin - 1)
    dv_hop_sym = 4.0 * pitch / S.T_SLEW
    dv_stop_90d = float(n_hops * dv_hop_sym / 1e3)  # ~11.38 km/s in Paper I
    a_stop = 4.0 * pitch / (S.T_SLEW ** 2)
    # Continuous smooth figure-8 Lissajous scan over each dwell slot ts = 1800 s
    a_liss = (2.0 * np.pi / camp.ts) ** 2 * (drift_amp_cells * pitch)
    dv_liss_90d = float(camp.nbins_tot * a_liss * camp.ts * 0.25 / 1e3)
    return {
        "pitch_m": float(pitch),
        "stop_and_dwell_dv_kms": round(dv_stop_90d, 3),
        "stop_and_dwell_accel_ms2": float(a_stop),
        "continuous_lissajous_dv_kms": round(dv_liss_90d, 3),
        "continuous_lissajous_accel_ms2": float(a_liss),
        "dv_reduction_factor": float(dv_stop_90d / max(dv_liss_90d, 1e-6)),
    }


def run(fast=False):
    t0 = time.time()
    seeds = P2.SEEDS_10[:3] if fast else P2.SEEDS_10
    camp = E.campaign(ts=1800, mp=16, mode="photons")
    sgl = E.sgl(core="point")
    LtL = E.get_LtL()
    Y, ells, _ = S.build_ylm_basis(E.NLAT, E.NLON, lmax=20)
    L_lb = S.build_laplace_beltrami(ells, power=2)
    truthF, truth_c = E.truth(morphology="earthlike", seed=7)
    sigma_cl = float(np.load(E.DATA / "parts" / "clouds_f3_s0.npz")["sigma_cl"])
    dat_ref = E.get_dat(camp, sgl, truthF, seed=seeds[0], fc=0.55)
    sig_ref = dat_ref["sigma"]

    lat_c = (np.arange(E.NLAT) + 0.5) / E.NLAT * 180.0 - 90.0
    npolar_mask = (lat_c >= 45.0) & (lat_c <= 75.0)
    summer_mask = (lat_c >= 0.0) & (lat_c <= 75.0)

    def _eval_zone(s_hat, mask):
        m = s_hat.reshape(E.NLAT, E.NLON)[mask].ravel()
        t = truth_c[mask].ravel()
        return float(np.corrcoef(m, t)[0, 1])

    # 1. Matched intrinsic obliquity (0, 23.5, 45 deg): pole tilted toward observer (-eps)
    #    matching positive summer northern seasonal declination decl(t) in [0, +eps]
    obliquities = (0.0, 23.5, 45.0)
    obliq_res = {}
    for eps in obliquities:
        eps_rad = np.deg2rad(eps)
        decl_fn = lambda t, er=eps_rad: float(np.arcsin(np.sin(er) * np.sin(2.0 * np.pi * t / S.PORB)))
        F_eps = P2.build_F_general(
            camp, sgl, E.NLAT, E.NLON, theta_pole=-eps_rad, decl_fn=decl_fn, nsub=3)
        sol_eps = P2.ProfiledSolver(F_eps, camp, sig_ref, sigma_cl, 4.0)
        F_no_decl = (P2.build_F_general(camp, sgl, E.NLAT, E.NLON, theta_pole=-eps_rad, nsub=1)
                     if eps == 45.0 else None)
        sol_nodecl = (P2.ProfiledSolver(F_no_decl, camp, sig_ref, sigma_cl, 4.0)
                      if F_no_decl is not None else None)

        r_vals, r_lat75, r_npol, r_sum, r_neglect = [], [], [], [], []
        batch_eps = [
            (S.CloudModel(E.NLATF, E.NLONF, fc=0.55, tau_days=4.0, seed=100 + sd), None, False, False, sd)
            for sd in seeds
        ]
        eps_dats = P2.simulate_batch_general(
            camp, truthF, batch_eps, sgl, nsub=3, theta_pole=-eps_rad, decl_fn=decl_fn)
        for d_eps in eps_dats:
            s_hat = sol_eps.solve(d_eps["y"], 3e-3, LtL)
            r_vals.append(S.eval_map(s_hat, truth_c, lat_max_deg=60.0)["pearson"])
            r_lat75.append(S.eval_map(s_hat, truth_c, lat_max_deg=75.0)["pearson"])
            r_npol.append(_eval_zone(s_hat, npolar_mask))
            r_sum.append(_eval_zone(s_hat, summer_mask))
            if sol_nodecl is not None:
                s_nd = sol_nodecl.solve(d_eps["y"], 3e-3, LtL)
                r_neglect.append(S.eval_map(s_nd, truth_c, lat_max_deg=75.0)["pearson"])

        entry = {
            "pearson_midlat60": P2.summary_stats(r_vals),
            "pearson_lat75": P2.summary_stats(r_lat75),
            "pearson_north_highlat": P2.summary_stats(r_npol),
            "pearson_summer_hemisphere": P2.summary_stats(r_sum),
        }
        if r_neglect:
            entry["decl_neglect_lat75"] = P2.summary_stats(r_neglect)
            entry["paired_decl_gain_lat75"] = P2.paired_summary(r_lat75, r_neglect)
        obliq_res[f"eps_{eps:.1f}"] = entry

    # 2. M-dwarf synchronous (1:1) & 3:2 resonant multi-epoch campaigns
    #    Note nsub=1 is exact to <1e-4 for P_rot >= 6.5d (~0.3 deg intra-dwell drift)
    targets = {"proxima_b": 11.186, "ross_128_b": 9.866}
    epochs_list = (1, 2, 4)
    mdwarf_res = {}
    for tname, porb in targets.items():
        porb_s = porb * 86400.0
        mdwarf_res[tname] = {"p_orb_days": porb, "n_orbits_per_epoch": round(camp.wallclock_days / porb, 2)}
        for res in ("1:1", "3:2"):
            p_rot_s = porb_s if res == "1:1" else (2.0 / 3.0 * porb_s)
            camp_m = S.Campaign(n=64, nsc=16, ts=1800, mp=16, prot=p_rot_s, mode="photons")
            F_m = P2.build_F_general(
                camp_m, sgl, E.NLAT, E.NLON, prot_assumed=p_rot_s,
                porb_s=porb_s, prograde_orbit=False, nsub=1)
            # Identify illuminated dayside longitudes vs permanently unlit nightside
            col_norm = np.sqrt((np.asarray(F_m, np.float64) ** 2).sum(axis=0)).reshape(E.NLAT, E.NLON)
            lit_mask = (col_norm > 0.05 * col_norm.max()) & (np.abs(lat_c)[:, None] <= 60.0)
            lit_frac = float(np.mean(col_norm > 0.05 * col_norm.max()))

            # Reuse exact ProfiledSolver across n_ep = 1, 2, 4 (uniform variance scaling 1/n_ep cancels!)
            sol_m = P2.ProfiledSolver(F_m, camp_m, sig_ref, sigma_cl, 4.0)

            batch_m = []
            for sd in seeds:
                for k in range(4):
                    cm = S.CloudModel(E.NLATF, E.NLONF, fc=0.55, tau_days=4.0, seed=200 + 25 * k + sd)
                    batch_m.append((cm, None, False, False, sd + 30 * k))
            md_dats = P2.simulate_batch_general(
                camp_m, truthF, batch_m, sgl, nsub=1, porb_s=porb_s, prograde_orbit=False)
            ep_ys = {}
            for si, sd in enumerate(seeds):
                ep_ys[sd] = [md_dats[4 * si + k]["y"] for k in range(4)]

            mdwarf_res[tname][res] = {"illuminated_fraction": lit_frac}
            for n_ep in epochs_list:
                r_eq_g, r_eq_lit, r_ylm_g, r_ylm_lit = [], [], [], []
                for sd in seeds:
                    y_mean = np.mean(ep_ys[sd][:n_ep], axis=0)
                    s_eq = sol_m.solve(y_mean, 3e-3, LtL)
                    s_ylm = sol_m.solve_ylm(y_mean, Y, L_lb, 1.0)
                    r_eq_g.append(S.eval_map(s_eq, truth_c)["pearson"])
                    r_ylm_g.append(S.eval_map(s_ylm, truth_c)["pearson"])
                    r_eq_lit.append(float(np.corrcoef(s_eq.reshape(E.NLAT, E.NLON)[lit_mask], truth_c[lit_mask])[0, 1]))
                    r_ylm_lit.append(float(np.corrcoef(s_ylm.reshape(E.NLAT, E.NLON)[lit_mask], truth_c[lit_mask])[0, 1]))
                mdwarf_res[tname][res][f"epochs_{n_ep}"] = {
                    "equirect_global": P2.summary_stats(r_eq_g),
                    "equirect_dayside": P2.summary_stats(r_eq_lit),
                    "ylm_global": P2.summary_stats(r_ylm_g),
                    "ylm_dayside": P2.summary_stats(r_ylm_lit),
                    "mean": P2.summary_stats(r_ylm_g)["mean"],
                    "se": P2.summary_stats(r_ylm_g)["se"],
                }

    # 3. Continuous-scan Lissajous trajectory + Joint 2D (theta_pole, phi0) gradient sharpness
    F_cont = S.build_F_continuous(camp, sgl, E.NLAT, E.NLON, drift_amp_cells=0.35, nsub=3)
    sol_cont = P2.ProfiledSolver(F_cont, camp, sig_ref, sigma_cl, 4.0)
    r_cont = []
    for sd in seeds:
        dat = E.get_dat(camp, sgl, truthF, seed=sd, fc=0.55)
        r_cont.append(S.eval_map(sol_cont.solve(dat["y"], 3e-3, LtL), truth_c)["pearson"])

    tilt_grid = (0.0, 7.5, 15.0)
    phi_grid = (0.0, 7.5, 15.0)
    sharp_grid = {}
    for th in tilt_grid:
        for ph in phi_grid:
            # Uniform nsub=1 quadrature and Y_lm Laplace-Beltrami (lam=3.0) across all 9 grid points
            # avoids discretization artifacts between (0,0) and off-grid candidates.
            Fg = P2.build_F_general(
                camp, sgl, E.NLAT, E.NLON, theta_pole=np.deg2rad(th), phi0=np.deg2rad(ph), nsub=1)
            sol_g = P2.ProfiledSolver(Fg, camp, sig_ref, sigma_cl, 4.0)
            sh_vals, ne_vals, c2_vals, r_vals = [], [], [], []
            for sd in seeds:
                dat = E.get_dat(camp, sgl, truthF, seed=sd, fc=0.55)
                s_hat = sol_g.solve_ylm(dat["y"], Y, L_lb, 3.0)
                sh, ne = _sharpness_and_neg_entropy(s_hat)
                c2 = S.whitened_chi2(Fg, dat["y"], camp, dat["sigma"], sigma_cl, 4.0, s_hat)
                sh_vals.append(sh)
                ne_vals.append(ne)
                c2_vals.append(c2)
                r_vals.append(S.eval_map(s_hat, truth_c)["pearson"])
            sharp_grid[f"th{th:g}_ph{ph:g}"] = {
                "theta_deg": th,
                "phi0_deg": ph,
                "sharpness": P2.summary_stats(sh_vals),
                "neg_entropy": P2.summary_stats(ne_vals),
                "whitened_chi2": P2.summary_stats(c2_vals),
                "pearson": P2.summary_stats(r_vals),
            }

    out = {
        "seeds": list(seeds),
        "lissajous_kinematics": lissajous_kinematics(camp, drift_amp_cells=0.35),
        "continuous_scan": P2.summary_stats(r_cont),
        "obliquity": obliq_res,
        "mdwarf_campaigns": mdwarf_res,
        "spin_sharpness_grid": sharp_grid,
        "elapsed_s": round(time.time() - t0, 2),
    }
    npz_data = {"r_cont": r_cont}
    for eps in obliquities:
        npz_data[f"obliq_eps_{eps:.1f}"] = obliq_res[f"eps_{eps:.1f}"]["pearson_midlat60"]["per_seed"]
        npz_data[f"obliq_npol_{eps:.1f}"] = obliq_res[f"eps_{eps:.1f}"]["pearson_north_highlat"]["per_seed"]
    for tname in targets:
        for res in ("1:1", "3:2"):
            for n_ep in epochs_list:
                npz_data[f"{tname}_{res.replace(':', '')}_ep{n_ep}_ylm"] = (
                    mdwarf_res[tname][res][f"epochs_{n_ep}"]["ylm_global"]["per_seed"])
                npz_data[f"{tname}_{res.replace(':', '')}_ep{n_ep}_eq"] = (
                    mdwarf_res[tname][res][f"epochs_{n_ep}"]["equirect_global"]["per_seed"])
    P2.save_p2("spin_and_targets", out, **npz_data)
    return out


if __name__ == "__main__":
    import sys
    print(run(fast="--fast" in sys.argv[1:]))
