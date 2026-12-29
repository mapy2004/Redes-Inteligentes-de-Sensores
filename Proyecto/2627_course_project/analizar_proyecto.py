import json
import re
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

LOG_DIR = Path("logs")
OUT_DIR = Path("resultados")
OUT_DIR.mkdir(exist_ok=True)

SIM_DURATION = 900.0
WARMUP_SEC = 120.0
PUB_PERIOD = 30.0
EXPECTED_MSGS_PER_NODE = (SIM_DURATION - WARMUP_SEC) / PUB_PERIOD  # 26 mensajes

# Prefijos exactos de tus archivos en logs/
CONFIGS = {
    "base":      {"N": 5,  "Saltos": 1, "RX": 100},
    "N10":       {"N": 10, "Saltos": 1, "RX": 100},
    "N15":       {"N": 15, "Saltos": 1, "RX": 100},
    "N5_2jumps": {"N": 5,  "Saltos": 2, "RX": 100},
    "N5_4jumps": {"N": 5,  "Saltos": 4, "RX": 100},
    "N5_rx90":   {"N": 5,  "Saltos": 1, "RX": 90},
    "N5_rx70":   {"N": 5,  "Saltos": 1, "RX": 70},
}

ESCENARIOS = {
    "1_Num_Nodos": {
        "x_col": "N",
        "x_label": "Número de nodos (N)",
        "title_suffix": "frente al número de nodos",
        "cfg_ids": ["base", "N10", "N15"],
    },
    "2_Num_Saltos": {
        "x_col": "Saltos",
        "x_label": "Número de saltos máximos al Border Router",
        "title_suffix": "frente al número de saltos",
        "cfg_ids": ["base", "N5_2jumps", "N5_4jumps"],
    },
    "3_Calidad_Enlace": {
        "x_col": "RX",
        "x_label": "Probabilidad de recepción UDGM - RX (%)",
        "title_suffix": "frente a la calidad del enlace",
        "cfg_ids": ["base", "N5_rx90", "N5_rx70"],
    },
}


def ipv6_to_node_id(ipv6_str: str):
    """Extrae el ID del nodo padre desde 'Def Route' (ej. fe80::206:6:6:6 -> 6)."""
    if not isinstance(ipv6_str, str) or ":" not in ipv6_str:
        return None
    try:
        return int(ipv6_str.split(":")[-1], 16)
    except ValueError:
        return None


def compute_hop_depths(df_nodes: pd.DataFrame, border_router_id: int) -> dict:
    """Reconstruye el número de saltos RPL de cada nodo hasta el nodo frontera."""
    parent_map = {}
    for node_id, grp in df_nodes.groupby("Node"):
        mode_route = grp["DefRoute"].mode()
        parent_map[node_id] = ipv6_to_node_id(mode_route.iloc[0]) if not mode_route.empty else None

    depths = {}
    for node_id in parent_map:
        hops = 0
        curr = node_id
        visited = set()
        while curr is not None and curr != border_router_id and curr not in visited:
            visited.add(curr)
            curr = parent_map.get(curr)
            hops += 1
        depths[node_id] = hops if curr == border_router_id else np.nan
    return depths


def parse_broker_file(filepath: Path) -> pd.DataFrame:
    rows = []
    if not filepath.exists():
        return pd.DataFrame()
    with filepath.open("r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            m = re.search(r"(\{.*\})", line)
            if not m:
                continue
            try:
                d = json.loads(m.group(1)).get("d", {})
            except json.JSONDecodeError:
                continue
            if d.get("Platform") != "cooja":
                continue
            rows.append({
                "Node": int(d["Node"]),
                "Seq": int(d["Seq #"]),
                "Uptime": float(d["Uptime (sec)"]),
                "DefRoute": d.get("Def Route", ""),
                "RSSI": float(d.get("RSSI (dBm)", np.nan)),
                "RTT": float(d.get("RTT (ms)", np.nan)),
                "Temp": float(d.get("Sim Temp (deg C)", np.nan)),
            })
    return pd.DataFrame(rows)


def parse_cooja_file(filepath: Path) -> dict:
    """Extrae tiempos de suscripción MQTT y desconexiones antes y después de 120 s."""
    sub_times = {}
    disc_warmup = 0
    disc_steady = 0
    if not filepath.exists():
        return {"sub_times": sub_times, "disc_warmup": np.nan, "disc_steady": np.nan}

    with filepath.open("r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            m = re.match(r"^(\d+):(\d+\.\d+)\s+ID:(\d+)\s+(.*)$", line)
            if not m:
                continue
            t_sec = int(m.group(1)) * 60.0 + float(m.group(2))
            node_id = int(m.group(3))
            msg = m.group(4)

            if "subscribed to topic successfully" in msg and node_id not in sub_times:
                sub_times[node_id] = t_sec
            elif "MQTT Disconnect" in msg:
                if t_sec < WARMUP_SEC:
                    disc_warmup += 1
                else:
                    disc_steady += 1

    return {
        "sub_times": sub_times,
        "disc_warmup": disc_warmup,
        "disc_steady": disc_steady,
    }


def evaluate_all():
    seed_records = []
    node_join_records = []
    rtt_raw_records = []

    for cfg_id, cfg in CONFIGS.items():
        N = cfg["N"]
        br_id = N + 1

        for seed in [1, 2, 3]:
            broker_path = LOG_DIR / f"{cfg_id}_s{seed}.log"
            cooja_path = LOG_DIR / f"cooja_{cfg_id}_s{seed}.txt"

            df = parse_broker_file(broker_path)
            if df.empty:
                print(f"[AVISO] No encontrado o vacío: {broker_path}")
                continue

            cooja_info = parse_cooja_file(cooja_path)

            # 1. Tiempo de incorporación a la red (Sección 4.2: Seq # == 1)
            df_first = df[df["Seq"] == 1].copy()
            df_first["Join_Est_s"] = df_first["Uptime"] - PUB_PERIOD
            df_first["Join_Cooja_s"] = df_first["Node"].map(cooja_info["sub_times"])

            # 2. Ventana estacionaria: [120 s, 900 s]
            df_steady = df[(df["Uptime"] >= WARMUP_SEC) & (df["Uptime"] <= SIM_DURATION)].copy()

            # Topología RPL reconstruida mediante Def Route
            hop_depths = compute_hop_depths(df_steady if not df_steady.empty else df, br_id)
            df_first["Node_Hops"] = df_first["Node"].map(hop_depths)

            for _, r in df_first.iterrows():
                node_join_records.append({
                    "cfg_id": cfg_id,
                    "N": N,
                    "Saltos_Config": cfg["Saltos"],
                    "RX": cfg["RX"],
                    "Seed": seed,
                    "Node": int(r["Node"]),
                    "Node_Hops": r["Node_Hops"],
                    "Join_Est_s": r["Join_Est_s"],
                    "Join_Cooja_s": r["Join_Cooja_s"],
                })

            # 3. Tasa de entrega de la red (Sección 4.1)
            counts_per_node = df_steady.groupby("Node")["Seq"].nunique()
            te_nodes = [
                (counts_per_node.get(k, 0) / EXPECTED_MSGS_PER_NODE) * 100.0
                for k in range(1, N + 1)
            ]
            te_red = float(np.mean(te_nodes))

            # 4. Latencia RTT en ventana estacionaria (Sección 4.3)
            rtt_vals = df_steady["RTT"].dropna().values
            for val in rtt_vals:
                rtt_raw_records.append({
                    "cfg_id": cfg_id,
                    "N": N,
                    "Saltos": cfg["Saltos"],
                    "RX": cfg["RX"],
                    "Seed": seed,
                    "RTT": val,
                })

            # 5. Estabilidad de ruta RPL (cambios de padre en régimen estacionario)
            route_changes = sum(
                max(0, grp["DefRoute"].nunique() - 1)
                for _, grp in df_steady.groupby("Node")
            )

            seed_records.append({
                "cfg_id": cfg_id,
                "N": N,
                "Saltos": cfg["Saltos"],
                "RX": cfg["RX"],
                "Seed": seed,
                "TE_pct": te_red,
                "Join_Est_s": df_first["Join_Est_s"].mean(),
                "Join_Cooja_s": df_first["Join_Cooja_s"].mean(),
                "RTT_mean_ms": np.mean(rtt_vals) if len(rtt_vals) else np.nan,
                "RTT_p95_ms": np.percentile(rtt_vals, 95) if len(rtt_vals) else np.nan,
                "RTT_max_ms": np.max(rtt_vals) if len(rtt_vals) else np.nan,
                "RSSI_mean_dBm": df_steady["RSSI"].mean(),
                "Disc_Warmup": cooja_info["disc_warmup"],
                "Disc_Steady": cooja_info["disc_steady"],
                "Route_Changes": route_changes,
                "Max_Hops_Detected": np.nanmax(list(hop_depths.values())) if hop_depths else np.nan,
            })

    return (
        pd.DataFrame(seed_records),
        pd.DataFrame(node_join_records),
        pd.DataFrame(rtt_raw_records),
    )


def summarize_by_config(df_seeds: pd.DataFrame) -> pd.DataFrame:
    metrics = [
        "TE_pct", "Join_Est_s", "Join_Cooja_s",
        "RTT_mean_ms", "RTT_p95_ms", "RTT_max_ms",
        "RSSI_mean_dBm", "Disc_Steady", "Route_Changes"
    ]
    agg_dict = {}
    for m in metrics:
        agg_dict[f"{m}_mean"] = (m, "mean")
        agg_dict[f"{m}_std"] = (m, "std")
    return df_seeds.groupby(["cfg_id", "N", "Saltos", "RX"], as_index=False).agg(**agg_dict)


def plot_scenarios(df_summary: pd.DataFrame, df_join: pd.DataFrame, df_rtt: pd.DataFrame):
    plt.rcParams.update({"font.size": 10, "axes.grid": True, "grid.alpha": 0.3})

    for esc_name, esc in ESCENARIOS.items():
        x_col = esc["x_col"]
        x_label = esc["x_label"]
        t_suffix = esc["title_suffix"]
        sub = df_summary[df_summary["cfg_id"].isin(esc["cfg_ids"])].sort_values(x_col)
        if sub.empty:
            continue

        x = sub[x_col].to_numpy()

        # 1. Tasa de Entrega (Media ± DT entre semillas)
        fig, ax = plt.subplots(figsize=(6.5, 4))
        ax.errorbar(
            x,
            sub["TE_pct_mean"].to_numpy(),
            yerr=sub["TE_pct_std"].to_numpy(),
            fmt="-o",
            capsize=5,
            lw=2,
        )
        ax.set_ylim(0, 105)
        ax.set_xticks(x)
        ax.set_xlabel(x_label)
        ax.set_ylabel("Tasa de entrega - TE (%)")
        ax.set_title(f"Tasa de entrega {t_suffix} (Media ± DT)")
        plt.tight_layout()
        plt.savefig(OUT_DIR / f"{esc_name}_TE.png", dpi=300)
        plt.close()

        # 2. Latencia RTT: Media ± DT, P95 ± DT y Máximo
        fig, ax = plt.subplots(figsize=(7, 4.2))
        ax.errorbar(
            x,
            sub["RTT_mean_ms_mean"].to_numpy(),
            yerr=sub["RTT_mean_ms_std"].to_numpy(),
            fmt="-o",
            capsize=5,
            label="RTT Medio (± DT)",
        )
        ax.errorbar(
            x,
            sub["RTT_p95_ms_mean"].to_numpy(),
            yerr=sub["RTT_p95_ms_std"].to_numpy(),
            fmt="--s",
            capsize=5,
            label="Percentil 95 (± DT)",
        )
        ax.plot(
            x,
            sub["RTT_max_ms_mean"].to_numpy(),
            ":^",
            label="RTT Máximo (media semillas)",
        )
        ax.set_ylim(bottom=0)  # <--- Evita barras de error negativas en N5_2jumps
        ax.set_xticks(x)
        ax.set_xlabel(x_label)
        ax.set_ylabel("RTT (ms)")
        ax.set_title(f"Distribución de latencia RTT {t_suffix}")
        ax.legend()
        plt.tight_layout()
        plt.savefig(OUT_DIR / f"{esc_name}_RTT.png", dpi=300)
        plt.close()

        # 3. Boxplot de dispersión completa de RTT por configuración
        fig, ax = plt.subplots(figsize=(6.5, 4))
        sub_rtt = df_rtt[df_rtt["cfg_id"].isin(esc["cfg_ids"])]
        grupos = [sub_rtt[sub_rtt["cfg_id"] == cid]["RTT"].to_numpy() for cid in sub["cfg_id"]]
        ax.boxplot(grupos, labels=[str(v) for v in x], showfliers=True)
        ax.set_ylim(bottom=0)  # <--- Mantiene el eje Y empezando en 0 ms
        ax.set_xlabel(x_label)
        ax.set_ylabel("RTT (ms)")
        ax.set_title(f"Dispersión de muestras RTT {t_suffix}")
        plt.tight_layout()
        plt.savefig(OUT_DIR / f"{esc_name}_RTT_boxplot.png", dpi=300)
        plt.close()


    # 4. Tiempo de incorporación frente al número de saltos reales (Sección 4.2)
    if not df_join.empty and df_join["Node_Hops"].notna().any():
        df_j_valid = df_join.dropna(subset=["Node_Hops"])
        hop_stats = df_j_valid.groupby("Node_Hops")["Join_Est_s"].agg(["mean", "std"]).reset_index()

        fig, ax = plt.subplots(figsize=(6.5, 4))
        ax.errorbar(
            hop_stats["Node_Hops"].to_numpy(),
            hop_stats["mean"].to_numpy(),
            yerr=hop_stats["std"].to_numpy(),
            fmt="-o",
            capsize=5,
            lw=2,
            color="tab:green",
            label="Media ± DT por salto",
        )
        jitter = np.random.default_rng(42).uniform(-0.08, 0.08, size=len(df_j_valid))
        ax.scatter(
            df_j_valid["Node_Hops"].to_numpy() + jitter,
            df_j_valid["Join_Est_s"].to_numpy(),
            alpha=0.35,
            s=18,
            color="gray",
            label="Nodos individuales",
        )
        ax.set_xticks(sorted(hop_stats["Node_Hops"].unique()))
        ax.set_xlabel("Distancia al nodo frontera (saltos RPL)")
        ax.set_ylabel("Tiempo de incorporación ΔT (s)")
        ax.set_title("Tiempo de incorporación a la red frente al número de saltos")
        ax.legend()
        plt.tight_layout()
        plt.savefig(OUT_DIR / "Tiempo_Incorporacion_vs_Saltos.png", dpi=300)
        plt.close()

if __name__ == "__main__":
    df_seeds, df_join, df_rtt = evaluate_all()
    if df_seeds.empty:
        print("No se encontraron logs en la carpeta 'logs/'.")
    else:
        df_summary = summarize_by_config(df_seeds)
        df_seeds.to_csv(OUT_DIR / "metricas_por_semilla.csv", index=False)
        df_summary.to_csv(OUT_DIR / "resumen_escenarios.csv", index=False)

        tabla_tex = pd.DataFrame({
            "Config": df_summary["cfg_id"],
            "TE (%)": df_summary.apply(lambda r: f"{r['TE_pct_mean']:.2f} ± {r['TE_pct_std']:.2f}", axis=1),
            "ΔT Est. (s)": df_summary.apply(lambda r: f"{r['Join_Est_s_mean']:.2f} ± {r['Join_Est_s_std']:.2f}", axis=1),
            "ΔT Cooja (s)": df_summary.apply(lambda r: f"{r['Join_Cooja_s_mean']:.2f} ± {r['Join_Cooja_s_std']:.2f}", axis=1),
            "RTT Medio (ms)": df_summary.apply(lambda r: f"{r['RTT_mean_ms_mean']:.1f} ± {r['RTT_mean_ms_std']:.1f}", axis=1),
            "RTT P95 (ms)": df_summary.apply(lambda r: f"{r['RTT_p95_ms_mean']:.1f} ± {r['RTT_p95_ms_std']:.1f}", axis=1),
            "RTT Max (ms)": df_summary.apply(lambda r: f"{r['RTT_max_ms_mean']:.1f}", axis=1),
            "RSSI (dBm)": df_summary.apply(lambda r: f"{r['RSSI_mean_dBm_mean']:.1f}", axis=1),
            "Desc. Estac.": df_summary.apply(lambda r: f"{r['Disc_Steady_mean']:.2f} ± {r['Disc_Steady_std']:.2f}", axis=1),
        })
        tabla_tex.to_latex(OUT_DIR / "tabla_resultados.tex", index=False)
        print(tabla_tex.to_string(index=False))

        plot_scenarios(df_summary, df_join, df_rtt)

        # Verificación de topología RPL (Sección 4.5: Def Route y RSSI)
        topo_rows = []
        for cfg_id in CONFIGS:
            df_s1 = parse_broker_file(LOG_DIR / f"{cfg_id}_s1.log")
            df_s1 = df_s1[df_s1["Uptime"] >= WARMUP_SEC]
            for (node, padre), grp in df_s1.groupby(["Node", "DefRoute"]):
                topo_rows.append({
                    "Config": cfg_id,
                    "Node": node,
                    "Padre": padre,
                    "Padre_ID": ipv6_to_node_id(padre),
                    "RSSI_medio_dBm": round(grp["RSSI"].mean(), 1),
                    "Paquetes": len(grp),
                })
        df_topo = pd.DataFrame(topo_rows)
        df_topo.to_csv(OUT_DIR / "topologia_rpl.csv", index=False)
        print("\n--- Topología RPL (Semilla 1, régimen estacionario) ---")
        print(df_topo.to_string(index=False))

        print(f"\nTablas, topología y 10 gráficas actualizadas en '{OUT_DIR}/'.")
