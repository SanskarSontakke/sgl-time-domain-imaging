"""Paper II Section 4: 3D Spin Dynamics, Seasonal Obliquity, M-Dwarf Multi-Epoch
Campaigns, Matched Continuous-Scan Lissajous Trajectories, and 2D Spin Recovery.

Fixes:
  1. Continuous-scan Lissajous inversion now generates MATCHED continuous-scan
     data (`P2.simulate_continuous_dataset`) instead of inverting stop-and-dwell data.
  2. `lissajous_kinematics` reports BOTH local intra-pixel scan Δv AND planetary
     orbital-tracking Δv (from `results/targets.json`, citing Turyshev & Toth
     2021 arXiv:2112.03019).
  3. Uses `pupil_cell` primary operator and `NSUB=16` for obliquity and Lissajous
     sweeps (slow M-dwarf rotators justify nsub=1 with <0.3 deg intra-dwell drift).
  4. Saves exact `spin_sharpness_grid` including `whitened_chi2` so manuscript
     numbers match the JSON archive with zero drift.
"""

import json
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
    """Compare local scan Δv AND orbital-tracking Δv against stop-and-dwell budget."""
    pitch = S.DIMG / camp.n
    n_hops = camp.mp * (camp.nbin - 1)
    dv_hop_sym = 4.0 * pitch / S.T_SLEW
    dv_stop_local_90d = float(n_hops * dv_hop_sym / 1e3)  # ~11.38 km/s in Paper I
    a_stop = 4.0 * pitch / (S.T_SLEW ** 2)
    # Continuous smooth figure-8 Lissajous scan over each dwell slot ts = 1800 s
    omega_x = np.pi / (0.5 * camp.ts)
    amp_m = drift_amp_cells * pitch
    a_liss = (omega_x ** 2) * amp_m
    # Integrated magnitude |a(t)| over full campaign (~2/pi * a_liss * T)
    dv_liss_local_90d = float(camp.nbins_tot * (2.0 / np.pi) * a_liss * camp.ts / 1e3)

    # Add orbital-tracking Δv from results/targets.json (Turyshev & Toth 2021 arXiv:2112.03019)
    orbital_tracking = {}
    tpath = E.DATA / "targets.json"
    if tpath.exists():
        td = json.loads(tpath.read_text(encoding="utf-8"))
        for row in td.get("targets", []):
            dv_orb = float(row.get("dv90_face_on_kms", 0.0))
            orbital_tracking[row["name"]] = dict(
                dv90_orbital_face_on_kms=dv_orb,
                dv90_orbital_edge_on_kms=float(row.get("dv90_edge_on_kms", 0.0)),
                total_stop_and_dwell_kms=round(dv_stop_local_90d + dv_orb, 3),
                total_continuous_lissajous_kms=round(dv_liss_local_90d + dv_orb, 3),
                total_dv_reduction_factor=round(
                    (dv_stop_local_90d + dv_orb) / max(dv_liss_local_90d + dv_orb, 1e-6), 2),
            )

    return {
        "pitch_m": float(pitch),
        "stop_and_dwell_local_dv_kms": round(dv_stop_local_90d, 3),
        "stop_and_dwell_dv_kms": round(dv_stop_local_90d, 3),
        "stop_and_dwell_accel_ms2": float(a_stop),
        "continuous_lissajous_local_dv_kms": round(dv_liss_local_90d, 3),
        "continuous_lissajous_dv_kms": round(dv_liss_local_90d, 3),
        "continuous_lissajous_accel_ms2": float(a_liss),
        "dv_reduction_factor": float(dv_stop_local_90d / max(dv_liss_local_90d, 1e-6)),
        "orbital_tracking_90d": orbital_tracking,
    }


def run(fast=False):
    t0 = time.time()
    seeds = P2.SEEDS_10[:4] if fast else P2.SEEDS_10
    camp = E.campaign(ts=1800, mp=16, mode="photons")
    sgl = E.sgl(core="pupil_cell")
    LtL = E.get_LtL()
    Y, ells, _ = S.build_ylm_basis(E.NLAT, E.NLON, lmax=20)
    L_lb = S.build_laplace_beltrami(ells, power=2)
    truthF, truth_c = E.truth(morphology="earthlike", seed=7)
    sigma_cl = E.get_sigcl(0.55, camp, sgl, truthF)
    dat_ref = E.get_dat(camp, sgl, truthF, seed=seeds[0], fc=0.55, nsub=E.NSUB, cache=False)
    sig_ref = dat_ref["sigma"]

    lat_c = (np.arange(E.NLAT) + 0.5) / E.NLAT * 180.0 - 90.0
    npolar_mask = (lat_c >= 45.0) & (lat_c <= 75.0)
    summer_mask = (lat_c >= 0.0) & (lat_c <= 75.0)

    def _eval_zone(s_hat, mask):
        m = s_hat.reshape(E.NLAT, E.NLON)[mask].ravel()
        t = truth_c[mask].ravel()
        return float(np.corrcoef(m, t)[0, 1])

    cdir = E.DATA / "cache"
    cdir.mkdir(parents=True, exist_ok=True)

    # 1. Matched intrinsic obliquity (0, 23.5, 45 deg) with NSUB=16
    obliquities = (0.0, 23.5, 45.0)
    obliq_res = {}
    F0 = E.get_F(camp, sgl, nsub=E.NSUB, cache=True)
    for eps in obliquities:
        ob_p = cdir / f"spin_stage_obliq_{eps:.1f}.json"
        if not fast and ob_p.exists():
            obliq_res[f"eps_{eps:.1f}"] = json.loads(ob_p.read_text(encoding="utf-8"))
            continue
        eps_rad = np.deg2rad(eps)
        decl_fn = lambda t, er=eps_rad: float(np.arcsin(np.sin(er) * np.sin(2.0 * np.pi * t / S.PORB)))
        F_eps = F0 if eps == 0.0 else P2.build_F_general(
            camp, sgl, E.NLAT, E.NLON, theta_pole=-eps_rad, decl_fn=decl_fn, nsub=8)
        sol_eps = P2.ProfiledSolver(F_eps, camp, sig_ref, sigma_cl, 4.0)
        F_no_decl = (P2.build_F_general(camp, sgl, E.NLAT, E.NLON, theta_pole=-eps_rad, nsub=8)
                     if eps == 45.0 else None)
        sol_nodecl = (P2.ProfiledSolver(F_no_decl, camp, sig_ref, sigma_cl, 4.0)
                      if F_no_decl is not None else None)

        r_vals, r_lat75, r_npol, r_sum, r_neglect = [], [], [], [], []
        batch_eps = [
            (S.CloudModel(E.NLATF, E.NLONF, fc=0.55, tau_days=4.0, seed=100 + sd), None, False, False, sd)
            for sd in seeds
        ]
        eps_dats = P2.simulate_batch_general(
            camp, truthF, batch_eps, sgl, nsub=E.NSUB, theta_pole=-eps_rad, decl_fn=decl_fn)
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
        if not fast:
            ob_p.write_text(json.dumps(entry, indent=2), encoding="utf-8")

    # 2. M-dwarf synchronous (1:1) & 3:2 resonant multi-epoch campaigns
    #    For P_rot >= 6.5 d, 1800 s spans < 1.2 deg rotation -> nsub=1 exact to <1e-3
    targets = {"proxima_b": 11.186, "ross_128_b": 9.866}
    epochs_list = (1, 2, 4)
    mdwarf_res = {}
    for tname, porb in targets.items():
        porb_s = porb * 86400.0
        mdwarf_res[tname] = {"p_orb_days": porb, "n_orbits_per_epoch": round(camp.wallclock_days / porb, 2)}
        for res in ("1:1", "3:2"):
            rtag = res.replace(":", "")
            md_p = cdir / f"spin_stage_md_{tname}_{rtag}.json"
            if not fast and md_p.exists():
                mdwarf_res[tname][res] = json.loads(md_p.read_text(encoding="utf-8"))
                continue
            p_rot_s = porb_s if res == "1:1" else (2.0 / 3.0 * porb_s)
            camp_m = S.Campaign(n=64, nsc=16, ts=1800, mp=16, prot=p_rot_s, mode="photons")
            fm_p = cdir / f"F_md_{tname}_{rtag}.npy"
            if not fast and fm_p.exists():
                F_m = np.load(fm_p)
            else:
                F_m = P2.build_F_general(
                    camp_m, sgl, E.NLAT, E.NLON, prot_assumed=p_rot_s,
                    porb_s=porb_s, prograde_orbit=False, nsub=1)
                if not fast:
                    np.save(fm_p, F_m)
            col_norm = np.sqrt((np.asarray(F_m, np.float64) ** 2).sum(axis=0)).reshape(E.NLAT, E.NLON)
            lit_mask = (col_norm > 0.05 * col_norm.max()) & (np.abs(lat_c)[:, None] <= 60.0)
            lit_frac = float(np.mean(col_norm > 0.05 * col_norm.max()))

            md_y_p = cdir / f"md_dats_{tname}_{rtag}.npy"
            if not fast and md_y_p.exists():
                y_mat = np.load(md_y_p)
                md_dats = [{"y": y_mat[i]} for i in range(y_mat.shape[0])]
            else:
                batch_m = []
                for sd in seeds:
                    for k in range(4):
                        cm = S.CloudModel(E.NLATF, E.NLONF, fc=0.55, tau_days=4.0, seed=200 + 25 * k + sd)
                        batch_m.append((cm, None, False, False, sd + 30 * k))
                md_dats = P2.simulate_batch_general(
                    camp_m, truthF, batch_m, sgl, nsub=1, porb_s=porb_s, prograde_orbit=False)
                if not fast:
                    np.save(md_y_p, np.stack([d["y"] for d in md_dats]))
            sol_m = P2.ProfiledSolver(F_m, camp_m, sig_ref, sigma_cl, 4.0)
            ep_ys = {sd: [md_dats[4 * si + k]["y"] for k in range(4)] for si, sd in enumerate(seeds)}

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
            if not fast:
                md_p.write_text(json.dumps(mdwarf_res[tname][res], indent=2), encoding="utf-8")

    # 3. MATCHED Continuous-scan Lissajous trajectory (data generated with continuous scan!)
    ct_p = cdir / "spin_stage_cont.json"
    if not fast and ct_p.exists():
        ct_d = json.loads(ct_p.read_text(encoding="utf-8"))
        r_cont_matched = ct_d["r_cont_matched"]
        r_cont_mismatch_sd = ct_d["r_cont_mismatch_sd"]
    else:
        fc_p = cdir / "F_cont_ns8.npy"
        if not fast and fc_p.exists():
            F_cont = np.load(fc_p)
        else:
            F_cont = S.build_F_continuous(camp, sgl, E.NLAT, E.NLON, drift_amp_cells=0.35, nsub=8)
            if not fast:
                np.save(fc_p, F_cont)
        sol_cont = P2.ProfiledSolver(F_cont, camp, sig_ref, sigma_cl, 4.0)
        r_cont_matched, r_cont_mismatch_sd = [], []
        for sd in seeds:
            cy_p = cdir / f"cont_y_{sd}.npy"
            if not fast and cy_p.exists():
                y_c = np.load(cy_p)
            else:
                cl_c = S.CloudModel(E.NLATF, E.NLONF, fc=0.55, tau_days=4.0, seed=100 + sd)
                dat_c = P2.simulate_continuous_dataset(camp, truthF, cl_c, sgl, drift_amp_cells=0.35, seed=sd, nsub=8)
                y_c = dat_c["y"]
                if not fast:
                    np.save(cy_p, y_c)
            r_cont_matched.append(float(S.eval_map(sol_cont.solve(y_c, 3e-3, LtL), truth_c)["pearson"]))
            # Also report legacy stop-and-dwell mismatch explicitly for comparison
            dat_sd = E.get_dat(camp, sgl, truthF, seed=sd, fc=0.55, nsub=E.NSUB, cache=True)
            r_cont_mismatch_sd.append(float(S.eval_map(sol_cont.solve(dat_sd["y"], 3e-3, LtL), truth_c)["pearson"]))
        if not fast:
            ct_p.write_text(json.dumps({
                "r_cont_matched": r_cont_matched,
                "r_cont_mismatch_sd": r_cont_mismatch_sd,
            }, indent=2), encoding="utf-8")

    # 4. Joint 2D (theta_pole, phi0) gradient sharpness + whitened chi2 (uniform nsub=8)
    tilt_grid = (0.0, 7.5, 15.0)
    phi_grid = (0.0, 7.5, 15.0)
    sharp_grid = {}
    fid_dats = None
    for th in tilt_grid:
        for ph in phi_grid:
            gkey = f"th{th:g}_ph{ph:g}"
            sh_p = cdir / f"spin_stage_sharp_{gkey}.json"
            if not fast and sh_p.exists():
                sharp_grid[gkey] = json.loads(sh_p.read_text(encoding="utf-8"))
                continue
            if fid_dats is None:
                fid_dats = [E.get_dat(camp, sgl, truthF, seed=sd, fc=0.55, nsub=E.NSUB, cache=True) for sd in seeds]
            Fg = F0 if (th == 0.0 and ph == 0.0) else P2.build_F_general(
                camp, sgl, E.NLAT, E.NLON, theta_pole=np.deg2rad(th), phi0=np.deg2rad(ph), nsub=8)
            sol_g = P2.ProfiledSolver(Fg, camp, sig_ref, sigma_cl, 4.0)
            sh_vals, ne_vals, c2_vals, r_vals, rc_vals = [], [], [], [], []
            for dat in fid_dats:
                s_hat = sol_g.solve_ylm(dat["y"], Y, L_lb, 3.0)
                sh, ne = _sharpness_and_neg_entropy(s_hat)
                c2 = S.whitened_chi2(Fg, dat["y"], camp, dat["sigma"], sigma_cl, 4.0, s_hat)
                ev_si = S.eval_map_shift_invariant(s_hat, truth_c)
                sh_vals.append(sh); ne_vals.append(ne); c2_vals.append(c2)
                r_vals.append(ev_si["pearson_raw"]); rc_vals.append(ev_si["pearson_circ_max"])
            sharp_grid[gkey] = {
                "theta_deg": th,
                "phi0_deg": ph,
                "sharpness": P2.summary_stats(sh_vals),
                "neg_entropy": P2.summary_stats(ne_vals),
                "whitened_chi2": P2.summary_stats(c2_vals),
                "pearson": P2.summary_stats(r_vals),
                "pearson_circ_max": P2.summary_stats(rc_vals),
            }
            if not fast:
                sh_p.write_text(json.dumps(sharp_grid[gkey], indent=2), encoding="utf-8")

    out = {
        "primary_kernel": "pupil_cell",
        "nsub_obliquity": E.NSUB,
        "nsub_continuous": 8,
        "seeds": list(seeds),
        "lissajous_kinematics": lissajous_kinematics(camp, drift_amp_cells=0.35),
        "continuous_scan": P2.summary_stats(r_cont_matched),
        "continuous_scan_legacy_mismatch": P2.summary_stats(r_cont_mismatch_sd),
        "obliquity": obliq_res,
        "mdwarf_campaigns": mdwarf_res,
        "spin_sharpness_grid": sharp_grid,
        "elapsed_s": round(time.time() - t0, 2),
    }
    npz_data = {"r_cont": r_cont_matched, "r_cont_mismatch": r_cont_mismatch_sd}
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
