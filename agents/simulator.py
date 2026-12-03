"""Simulation agent: candidate design -> SPICE netlists -> LTspice (batch, scripted) -> numeric results.

Runs the analyses the handout lists for every candidate:
  open loop   .op + .ac          -> |Av| at 1 kHz, -3 dB bandwidth, Rin (100 Hz-100 kHz), DC output level
  closed loop .tran + .four      -> 500 mV / 10 kHz inverting test: swing, harmonics, THD, oscillation check,
                                    device dissipation
  quiescent   .tran, no signal   -> total power from all supplies (the objective)
Nothing is copied by hand: every number comes from the LTspice output files parsed below.
"""
import os, re, shutil, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "sim"))
import gen                      # the hand design's netlist generator
from rawread import read_raw
from refdes import rename_netlist
import problem

def make_params(c):
    """Candidate dict -> gen.P style parameter dict."""
    P = dict(gen.P)
    P.update(VDD=float(c["VDD"]), RB=float(c["RB"]), CC=float(c["CC"]), RF=float(c["RF"]),
             RSN=float(c["RSN"]), RSP=float(c["RSP"]), REIN=float(c["REIN"]), NOUT=int(c["NOUT"]),
             VDDC=float(c["VDDC"]))
    P["EXTRA"] = [f"CX X 0 {float(c['CX']):g}"] if float(c["CX"]) > 0 else []
    return P


def _col(d, name):
    for k in d:
        if k.lower() == name.lower():
            return d[k]
    raise KeyError(name)


def _run(text, name, outdir):
    log = gen.run(name, text)
    shutil.copy(os.path.join(gen.HERE, name + ".cir"), os.path.join(outdir, name + ".cir"))
    return log


def _cleanup(name):
    for ext in (".raw", ".op.raw", ".log", ".cir", ".db"):
        p = os.path.join(gen.HERE, name + ext)
        if os.path.exists(p):
            os.remove(p)


def simulate(c, tag, outdir):
    """Return a dict of measured results for candidate c. Netlists are kept in outdir."""
    os.makedirs(outdir, exist_ok=True)
    P = make_params(c)
    rfb = float(c["RFB"])
    r = {}

    # ---- open loop: DC operating point + AC ----
    name = f"ag_{tag}_ol"
    _run(gen.tb_openloop(P), name, outdir)
    _, d = read_raw(os.path.join(gen.HERE, name + ".raw"))
    f = np.real(_col(d, "frequency"))
    H = _col(d, "V(load)") / _col(d, "V(inp)")
    m = np.abs(H)
    a0 = m[np.argmin(abs(f - 1e3))]
    above = (f > 1e3) & (m < a0 / np.sqrt(2))
    r["gain"] = float(a0)
    if above.any():   # interpolate (log f) between the two points around the -3 dB level
        i = int(np.argmax(above)); lv = np.log10([m[i - 1], m[i]]); lt = np.log10(a0 / np.sqrt(2))
        r["f3db"] = float(10 ** np.interp(lt, lv[::-1], np.log10([f[i], f[i - 1]])))
    else:
        r["f3db"] = float(f[-1])
    rin = np.abs(_col(d, "V(inp)") / _col(d, "I(CIN)"))
    band = (f >= 100) & (f <= 1e5)
    r["rin_min"] = float(rin[band].min())
    beta = problem.RI / (problem.RI + rfb)
    ph = np.unwrap(np.angle(H)) * 180 / np.pi
    cross = (f > 1e3) & (m * beta < 1)
    r["pm_deg"] = float(180 + ph[np.argmax(cross)]) if cross.any() else None
    _, op = read_raw(os.path.join(gen.HERE, name + ".op.raw"))
    r["vout_dc"] = float(np.real(_col(op, "V(out)")[0]))
    _cleanup(name)

    # ---- closed loop: 500 mV, 10 kHz inverting test ----
    name = f"ag_{tag}_cl"
    log = _run(gen.tb_closed(P, amp_in=0.5, ri=problem.RI, rf=rfb), name, outdir)
    thd = re.search(r"Total Harmonic Distortion:\s*([\d.eE+-]+)%", log)
    r["thd_pct"] = float(thd.group(1)) if thd else None
    harm = re.findall(r"^\s*([2-9])\s+[\d.e+-]+\s+[\d.e+-]+\s+([\d.e+-]+)", log, re.M)
    norm = [float(h[1]) for h in harm]
    r["hd_db"] = float(20 * np.log10(max(max(norm), 1e-12))) if norm else None
    fund = re.search(r"^\s*1\s+1\.000e\+04\s+([\d.e+-]+)", log, re.M)
    r["fund_v"] = float(fund.group(1)) if fund else None
    _, d = read_raw(os.path.join(gen.HERE, name + ".raw"))
    t = np.real(_col(d, "time"))
    vload = np.real(_col(d, "V(load)"))
    r["vpk"], r["vmin"] = float(vload.max()), float(vload.min())
    r["swing"] = float(min(r["vpk"], -r["vmin"]))
    tt = np.linspace(t[0], t[-1], 2 ** 15)
    v = np.interp(tt, t, vload); v -= v.mean()
    F = np.abs(np.fft.rfft(v * np.hanning(len(v)))); fr = np.fft.rfftfreq(len(v), tt[1] - tt[0])
    r["hf_db"] = float(20 * np.log10(F[fr > 150e3].max() / F.max()))
    V = lambda n: np.real(_col(d, f"V({n})"))
    I = lambda n: np.real(_col(d, n))
    k = int(c["NOUT"])
    p_bjt = [np.mean(np.abs((V("out") - V(f"ep{i}")) * I(f"Ic(QP{i})"))) for i in range(k)]
    p_bjt += [np.mean(np.abs((V("out") - V(f"en{i}")) * I(f"Ic(QN{i})"))) for i in range(k)]
    r["p_bjt"] = float(max(p_bjt))
    r["p_mos"] = float(max(np.mean(np.abs((V("dp") - V("sn")) * I("Id(MDN0)"))),
                           np.mean(np.abs((V("dn") - V("sp")) * I("Id(MDP0)")))))
    supplies = [("VDD", float(c["VDD"]))] + ([("VDDC", float(c["VDDC"]))] if gen.core_node(P) == "VDDC" else [])
    r["p_full"] = float(sum(np.mean(-I(f"I({s})")) * vs for s, vs in supplies))
    _cleanup(name)

    # ---- quiescent power (objective) ----
    name = f"ag_{tag}_q"
    _run(gen.tb_quiet(P), name, outdir)
    _, d = read_raw(os.path.join(gen.HERE, name + ".raw"))
    r["p_quiescent"] = float(sum(np.mean(-np.real(_col(d, f"I({s})"))) * vs for s, vs in supplies))
    r["p_core"] = float(np.mean(-np.real(_col(d, "I(VDDC)"))) * float(c["VDDC"])) if len(supplies) > 1 else None
    _cleanup(name)

    r["vdd"] = max(float(c["VDD"]), float(c["VDDC"]))
    r["standard"] = all(problem.on_series(float(c[k]), problem.E24) for k in ("RB", "RF", "RSN", "RSP", "REIN", "RFB")) \
        and all(problem.on_series(float(c[k]), problem.E12) for k in ("CC", "CX"))
    return r


def final_netlists(c, outdir):
    """D6: the complete netlists of a design with plain designators (R1, C1, ...)."""
    P = make_params(c)
    files = {"openloop.cir": gen.tb_openloop(P), "ol_tran_5mV.cir": gen.tb_ol_tran(P),
             "closedloop_inverting.cir": gen.tb_closed(P, amp_in=0.5, ri=problem.RI, rf=float(c["RFB"]))}
    for n, t in files.items():
        open(os.path.join(outdir, n), "w").write(rename_netlist(t))
    return list(files)
