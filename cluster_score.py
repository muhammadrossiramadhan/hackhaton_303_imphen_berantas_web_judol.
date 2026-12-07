"""
cluster_score.py
Pengelompokan klaster pakai graph (networkx) + estimasi skor berdasarkan
Lampiran A dan Bagian 6 handbook.

PENTING: Ini ESTIMASI untuk membantu tim memprioritaskan mana yang paling
layak ditulis di dossier. Skor SAH tetap ditentukan panitia lewat audit
manual (Bagian 6.2 & 7). Jangan tempel angka dari sini langsung ke submission
tanpa verifikasi.
"""

import itertools
import networkx as nx

# item_code: (poin, kelas_verifikasi)
# SUMBER: CONTEXT.md (ditarik dari imphnen.dev, per pernyataan file itu sendiri
# ini yang dipakai situs kalau beda dengan handbook PDF v1.0). PERUBAHAN:
# - DEEP_* (akses .git/.env/log dsb) DIHAPUS: "tidak diterima di imphnen.dev,
#   hackathon ini hanya menilai bukti dari halaman publik."
# - LEGAL_CLAIM/LEGAL_INCONSISTENT DIHAPUS: tidak ada di daftar resmi situs.
ITEM_TABLE = {
    "EVID_BASIC": (1, "AUTO"), "EVID_ACTIVE": (1, "AUTO"),
    "EVID_KEYWORD": (1, "AUTO"), "EVID_FINGERPRINT": (1, "AUTO"),
    "LINK_ALT": (2, "AUTO"),
    "KLASTER_SIG1": (1, "AUTO"), "KLASTER_SIG2": (2, "AUTO"),
    "KLASTER_3": (3, "AUTO"), "KLASTER_10": (3, "AUTO"),
    "KLASTER_DOSSIER": (3, "SEMI"),
    "ADS_NETWORK": (3, "AUTO"), "ADS_REDIRECT": (3, "AUTO"),
    "ADS_AUDIT": (3, "AUTO"), "ADS_STORE": (3, "AUTO"),
    "PAY_BANK": (4, "SEMI"), "PAY_EWALLET": (4, "SEMI"), "PAY_QRIS": (4, "SEMI"),
    "PAY_VA": (4, "AUTO"), "PAY_MAP": (4, "SEMI"), "PAY_DOSSIER": (4, "JURI"),
    "ACT_TICKET": (3, "SEMI"), "ACT_ADUAN": (3, "SEMI"), "ACT_ACK": (4, "SEMI"),
    "ACT_AD": (5, "JURI"), "ACT_NXDOMAIN": (5, "AUTO"), "ACT_BLOCK": (5, "AUTO"),
    "ACT_MULTIRAIL": (5, "SEMI"), "ACT_FULL": (5, "JURI"),
}
ACT_ITEMS = {k for k in ITEM_TABLE if k.startswith("ACT_")}
CLUSTER_CAP = 20
MAX_FULL_CLUSTERS = 4


def build_cluster_graph(signal_map):
    """signal_map: {domain: {"favicon_hash":.., "trackers":{...}, "san":[...], "ns":(...)}}
    Edge dibuat kalau 2 domain berbagi sinyal; label edge = kelas sinyal, agar
    independensi sinyal (>=2 kelas) bisa dicek sebelum klaster disahkan."""
    g = nx.Graph()
    g.add_nodes_from(signal_map)

    for d1, d2 in itertools.combinations(signal_map, 2):
        s1, s2 = signal_map[d1], signal_map[d2]
        shared_classes = set()

        if s1.get("favicon_hash") is not None and s1.get("favicon_hash") == s2.get("favicon_hash"):
            shared_classes.add("konten")
        if set(s1.get("trackers", {}).get("ga", [])) & set(s2.get("trackers", {}).get("ga", [])):
            shared_classes.add("konten")
        if set(s1.get("trackers", {}).get("adsense", [])) & set(s2.get("trackers", {}).get("adsense", [])):
            shared_classes.add("konten")
        if set(s1.get("san", [])) & set(s2.get("san", [])):
            shared_classes.add("sertifikat")
        if s1.get("ns") and s1.get("ns") == s2.get("ns"):
            shared_classes.add("infra_lemah")  # NS pair = sinyal lemah (jangan jadi dasar tunggal)

        if shared_classes:
            g.add_edge(d1, d2, classes=shared_classes)
    return g


def validate_clusters(g):
    """Klaster sah hanya jika sinyal penghubung berasal dari >=2 kelas
    independen (bukan cuma NS pair/IP) — sesuai Bagian 6.3 & glosarium
    'sinyal lemah'."""
    valid, weak = [], []
    for comp in nx.connected_components(g):
        if len(comp) < 2:
            continue
        classes = set()
        for _, _, data in g.subgraph(comp).edges(data=True):
            classes.update(data.get("classes", set()))
        strong_classes = classes - {"infra_lemah"}
        if len(strong_classes) >= 2 or (len(strong_classes) >= 1 and len(comp) >= 3):
            valid.append(sorted(comp))
        else:
            weak.append(sorted(comp))
    return valid, weak


def estimate_score(claims_by_cluster):
    """claims_by_cluster: {cluster_id: [item_code, ...]}
    Mengikuti Bagian 6.1: cap 20/klaster, maks 4 klaster nilai penuh.
    (Kuota 60 submission & faktor x0.5 di atas itu adalah aturan per-tim,
    bukan per-klaster, jadi tidak dihitung di sini.)"""
    all_items = [code for items in claims_by_cluster.values() for code in items]
    has_auto_anywhere = any(ITEM_TABLE.get(code, (0, ""))[1] == "AUTO" for code in all_items)
    # Bagian 6.1: "Poin 5 hanya sah bila SUBMISSION YANG SAMA memiliki minimal
    # satu item poin 1-4 yang valid" — ini syarat lintas-klaster (satu
    # claims.json = satu submission), bukan syarat di dalam satu klaster saja.
    has_1to4_in_submission = any(1 <= ITEM_TABLE.get(code, (0, ""))[0] <= 4 for code in all_items)

    cluster_scores = {}
    for cid, items in claims_by_cluster.items():
        act_points = [ITEM_TABLE[c][0] for c in items if c in ACT_ITEMS and c in ITEM_TABLE]
        non_act = [c for c in items if c not in ACT_ITEMS]

        total = sum(ITEM_TABLE[c][0] for c in non_act if c in ITEM_TABLE)
        if act_points:
            best_act = max(act_points)  # milestone: diambil tertinggi, bukan dijumlah
            if best_act == 5 and not has_1to4_in_submission:
                best_act = 4  # item poin-5 belum sah tanpa pendamping 1-4 di submission ini
            total += best_act

        if not has_1to4_in_submission:
            # buang kontribusi item non-ACT yang bernilai 5 juga, dengan alasan sama
            total = sum(ITEM_TABLE[c][0] for c in non_act if c in ITEM_TABLE and ITEM_TABLE[c][0] < 5) \
                + (min(max(act_points), 4) if act_points else 0)

        if not has_auto_anywhere:
            total = sum(
                ITEM_TABLE[c][0] for c in items
                if c in ITEM_TABLE and ITEM_TABLE[c][1] != "JURI"
            )

        cluster_scores[cid] = min(total, CLUSTER_CAP)

    ranked = sorted(cluster_scores.items(), key=lambda kv: -kv[1])
    final = sum(score if i < MAX_FULL_CLUSTERS else score * 0.5
                for i, (_, score) in enumerate(ranked))
    return {
        "per_cluster": cluster_scores,
        "estimated_total": final,
        "note": "Estimasi saja — skor sah tetap dari audit panitia.",
    }
