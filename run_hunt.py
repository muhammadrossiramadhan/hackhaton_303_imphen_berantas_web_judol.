"""
run_hunt.py — orkestrator utama Hackathon 303 toolkit.

Alur: seed domain -> scan sinyal -> pathfinding mirror (1 hop) -> scan mirror
-> bangun graf klaster -> estimasi skor -> screenshot -> claims_draft.json +
ringkasan_untuk_dossier.md siap dipakai sebagai bahan Lampiran D.

INGAT — WAJIB DIBACA SEBELUM SUBMIT:
  1. Output tool ini adalah KANDIDAT klaim, bukan klaim final. Cek manual
     tiap item sebelum ditulis ke claims.json asli (Bagian 9.1 #4 & #14:
     klaim tanpa bukti kuat / "model bilang judol" bukan bukti -> [KOREKSI]
     atau [DQ] kalau berulang).
  2. Catat pemakaian AI di field ai_used & bagian "Metode" dossier — ini
     wajib (Bagian 4.2), bukan opsional.
  3. JANGAN pernah otomatisasi DEEP_WRITE (uji tulis ke situs target). Item
     itu wajib manual dan perubahannya wajib dikembalikan.
  4. Manusia di timmu yang harus menyetujui & melengkapi submission_id,
     team, evidence_page, dan contact sebelum dikirim.

Contoh pakai:
    python run_hunt.py --seed contoh-slot123.xyz --out out/
"""

import argparse
import json
import os
import sys

# Windows default console/file encoding (cp1252) tidak bisa menulis emoji
# (⚠️ dkk). Paksa UTF-8 di stdout dan di setiap file yang ditulis supaya
# toolkit ini jalan sama di Windows, Mac, maupun Linux.
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

from scanner import (extract_signals, get_dns_info, get_cert_sans, normalize_domain,
                      now_iso, get_registered_domain)
from cluster_score import build_cluster_graph, validate_clusters, estimate_score


def run(seed, out_dir, max_mirrors=10, do_screenshot=True, use_netra=False, skip_js_render=False):
    os.makedirs(out_dir, exist_ok=True)
    seed = normalize_domain(seed)
    print(f"[1/6] Memindai seed domain: {seed}")

    signal_map = {}
    seed_sig = extract_signals(seed)
    signal_map[seed] = seed_sig
    mirrors = seed_sig.get("mirror_candidates", [])[:max_mirrors]
    print(f"      Ditemukan {len(mirrors)} kandidat mirror (pathfinding 1-hop).")

    print("[2/6] Memindai kandidat mirror...")
    for m in mirrors:
        try:
            signal_map[m] = extract_signals(m)
        except Exception as e:
            print(f"      Lewati {m}: {e}")

    print("[3/6] Mengambil DNS & SAN sertifikat...")
    for d in signal_map:
        signal_map[d]["dns"] = get_dns_info(d)
        signal_map[d]["san"] = get_cert_sans(d)
        signal_map[d]["ns"] = tuple(sorted(signal_map[d]["dns"].get("ns", [])))

    js_candidates = [d for d, sig in signal_map.items()
                      if sig.get("looks_like_spa") or
                      (not sig.get("keywords_found") and not sig.get("trackers") and sig.get("reachable"))]
    if js_candidates and not skip_js_render:
        print(f"[4/6] {len(js_candidates)} domain kelihatan SPA (konten di-render "
              "JavaScript) — render ulang pakai browser...")
        try:
            from screenshot import make_driver
            from scanner import rerender_with_js
            driver = make_driver()
            for d in js_candidates:
                try:
                    updated = rerender_with_js(d, driver)
                    signal_map[d].update(updated)
                    found = bool(updated["keywords_found"] or updated["trackers"] or updated["payment_hints"])
                    print(f"      {d}: {'sinyal baru ketemu setelah render JS' if found else 'tetap kosong, cek manual'}")
                except Exception as e:
                    print(f"      {d}: render gagal ({e})")
            driver.quit()
        except Exception as e:
            print(f"[4/6] Render JS dilewati (Chrome/driver belum siap): {e}")
    else:
        print("[4/6] Tidak ada domain yang perlu di-render ulang (atau --no-js-render dipakai).")

    print("[5/6] Membangun graf klaster (pathfinding sinyal)...")
    g = build_cluster_graph(signal_map)
    valid_clusters, weak_clusters = validate_clusters(g)

    claims_by_cluster = {}
    clustered_domains = set()

    # --- Domain yang masuk klaster tervalidasi (>=2 domain, sinyal independen) ---
    for i, cluster in enumerate(valid_clusters):
        cid = f"CL-{i + 1}"
        items = []
        clustered_domains.update(cluster)

        if any(signal_map[d].get("reachable") for d in cluster):
            items.append("EVID_BASIC")
        if any(signal_map[d].get("keywords_found") for d in cluster):
            items.append("EVID_KEYWORD")

        n_classes = len({
            c for u, v, d in g.subgraph(cluster).edges(data=True)
            for c in d.get("classes", set()) if c != "infra_lemah"
        })
        # Anti-farming (Bagian 9.2 #12, glosarium eTLD+1): subdomain dari
        # domain terdaftar yang sama dihitung SATU, bukan satu per subdomain.
        unique_regdomains = len({get_registered_domain(d) for d in cluster})
        if unique_regdomains >= 3 and n_classes >= 2:
            items.append("KLASTER_3")
        elif n_classes >= 2:
            items.append("KLASTER_SIG2")
        elif n_classes >= 1:
            items.append("KLASTER_SIG1")
        if unique_regdomains >= 10:
            items.append("KLASTER_10")

        for d in cluster:
            sig = signal_map[d]
            # CATATAN: item DEEP_* (akses .git/.env/log) SENGAJA tidak diklaim
            # di sini — per CONTEXT.md, imphnen.dev tidak menerima item itu lagi,
            # hanya menilai bukti dari halaman publik. Data open_paths tetap
            # tersimpan di signals_raw.json cuma buat referensi, bukan buat diklaim.
            if sig.get("trackers", {}).get("adsense"):
                items.append("ADS_NETWORK")
            if sig.get("payment_hints", {}).get("va_prefix"):
                items.append("PAY_VA")
        claims_by_cluster[cid] = sorted(set(items))

    # --- BUG FIX: domain yang BELUM masuk klaster manapun (termasuk seed
    # domain kalau belum ketemu mirror) tetap dicek bukti dasarnya sendiri.
    # Sebelumnya domain begini dilewati total -> claims selalu kosong kalau
    # cuma 1 domain yang discan. ---
    for d, sig in signal_map.items():
        if d in clustered_domains:
            continue
        items = []
        if sig.get("reachable"):
            items.append("EVID_BASIC")
        if sig.get("keywords_found"):
            items.append("EVID_KEYWORD")
        if sig.get("trackers", {}).get("adsense"):
            items.append("ADS_NETWORK")
        if sig.get("payment_hints", {}).get("va_prefix"):
            items.append("PAY_VA")
        if items:
            claims_by_cluster[f"SOLO-{d}"] = sorted(set(items))

    print("[6/6] Menghitung estimasi skor...")
    score = estimate_score(claims_by_cluster)

    if do_screenshot:
        try:
            from screenshot import make_driver, capture
            driver = make_driver()
            for d in list(signal_map)[:6]:
                out_path = os.path.join(out_dir, f"shot_{d.replace('.', '_')}.png")
                capture(driver, f"https://{d}", out_path)
                print(f"      Screenshot: {out_path}")
            driver.quit()
        except Exception as e:
            print(f"      Screenshot dilewati (Chrome/chromedriver belum siap): {e}")

    with open(os.path.join(out_dir, "signals_raw.json"), "w", encoding="utf-8") as f:
        json.dump(signal_map, f, indent=2, default=str)

    ai_suggestion = None
    ai_used = ["BELUM PAKAI AI WAJIB — jalankan dengan --use-netra atau panggil "
               "DeepSeek Uncensored via Netra secara manual (Bagian 4.2 WAJIB)."]
    if use_netra:
        try:
            from netra_ai import suggest_category_and_summary, MODEL
            ai_suggestion = suggest_category_and_summary(seed, seed_sig)
            ai_used = [f"{MODEL} via Netra (api.netraruntime.com) — dipakai untuk saran "
                       "kategori awal & ringkasan domain seed (dikonfirmasi manual sebelum submit)"]
            print(f"      Saran AI (BUKAN final, wajib dicek manual): {ai_suggestion}")
        except Exception as e:
            print(f"      Netra dilewati: {e}")

    claims_json = {
        "submission_id": "GANTI-SEBELUM-SUBMIT",
        "team": "GANTI_NAMA_TIM",
        "seed_domain": seed,
        # category_claim SENGAJA tetap "tidak_yakin" walau ada ai_suggestion —
        # Bagian 4.3 & 9.2 #10 melarang AI memutuskan kategori/skor final.
        # Lihat ai_suggestion di bawah ini (kalau ada) lalu putuskan manual.
        "category_claim": "tidak_yakin",
        "ai_suggestion_DO_NOT_SUBMIT_AS_IS": ai_suggestion,
        "found_at": now_iso(),
        "claims": [
            {"item_code": code, "evidence_page": None}
            for items in claims_by_cluster.values() for code in items
        ],
        "cluster_claim": [d for cl in valid_clusters for d in cl if d != seed][:200],
        "tools_used": ["python-requests", "selenium", "crt.sh", "dnspython", "networkx"],
        "ai_used": ai_used,
        "contact": "GANTI_EMAIL_KETUA",
    }
    claims_path = os.path.join(out_dir, "claims_draft.json")
    with open(claims_path, "w", encoding="utf-8") as f:
        json.dump(claims_json, f, indent=2)
    size_kb = os.path.getsize(claims_path) / 1024
    if size_kb > 64:
        print(f"      ⚠️  claims_draft.json {size_kb:.1f} KB — MELEBIHI batas 64 KB "
              "situs! Kurangi cluster_claim atau claims sebelum submit.")
    n_claims = len(claims_json["claims"])
    if n_claims > 40:
        print(f"      ⚠️  Ada {n_claims} klaim — situs cuma terima 1-40 klaim per "
              "submission. Pangkas yang paling lemah.")

    with open(os.path.join(out_dir, "ringkasan_untuk_dossier.md"), "w", encoding="utf-8") as f:
        f.write(f"# Ringkasan otomatis — seed: {seed}\n\n")
        f.write(f"Dibuat: {now_iso()}\n\n")
        f.write("## Klaster valid (>=2 kelas sinyal independen)\n")
        for i, cl in enumerate(valid_clusters):
            cid = f"CL-{i + 1}"
            f.write(f"- {cid}: {', '.join(cl)} — kandidat klaim: "
                     f"{', '.join(claims_by_cluster.get(cid, [])) or '(belum ada)'}\n")
        f.write("\n## Klaster lemah (DITOLAK — jangan diklaim sebagai klaster)\n")
        for cl in weak_clusters:
            f.write(f"- {', '.join(cl)} (sinyal hanya 1 kelas, atau cuma IP/NS)\n")
        f.write(f"\n## Estimasi skor\n```json\n{json.dumps(score, indent=2)}\n```\n")
        f.write("\n> ⚠️ Semua di atas KANDIDAT, bukan final. Verifikasi manual tiap "
                 "klaim, isi evidence_page di claims_draft.json, dan lengkapi "
                 "submission_id/team/contact sebelum submit.\n")
        f.write("\n> ⚠️ PENTING (sumber: CONTEXT.md dari situs, lebih baru dari "
                 "handbook PDF): item DEEP_* (.git/.env/log) TIDAK DITERIMA lagi — "
                 "jangan masukkan ke claims.json atau dossier. evidence_page WAJIB "
                 "cocok dengan nomor halaman di PDF final kamu (situs menolak kalau "
                 "melebihi jumlah halaman PDF). Submission di akun imphnen kamu "
                 "mungkin hanya tersisa SATU kali kirim — cek dashboard tim sebelum "
                 "submit, dan pastikan claims.json + PDF ini benar-benar baru "
                 "(tidak sama dengan yang pernah dikirim sebelumnya).\n")

    print(f"\nSelesai. Lihat folder: {out_dir}")
    print(" - signals_raw.json           (data mentah semua domain)")
    print(" - claims_draft.json          (draft, WAJIB diverifikasi & dilengkapi manual)")
    print(" - ringkasan_untuk_dossier.md (tinggal adaptasi ke template Lampiran D)")
    print(" - shot_*.png                 (screenshot berstempel URL+waktu)")
    print("\n⚠️  SEBELUM SUBMIT: hapus field 'ai_suggestion_DO_NOT_SUBMIT_AS_IS' dari "
          "claims_draft.json — field itu bukan bagian skema resmi Lampiran B, cuma "
          "catatan kerja buat timmu.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Hackathon 303 OSINT toolkit")
    ap.add_argument("--seed", required=True, help="seed domain, misal slot123.xyz")
    ap.add_argument("--out", default="out", help="folder output")
    ap.add_argument("--max-mirrors", type=int, default=10)
    ap.add_argument("--no-screenshot", action="store_true")
    ap.add_argument("--use-netra", action="store_true",
                     help="Panggil DeepSeek Uncensored via Netra untuk saran kategori "
                          "& ringkasan (memenuhi Bagian 4.2). Butuh env NETRA_API_KEY.")
    ap.add_argument("--no-js-render", action="store_true",
                     help="Lewati render-ulang pakai Chrome untuk situs SPA. Pakai ini "
                          "kalau Chrome/driver bermasalah dan mau tes cepat tanpa browser.")
    args = ap.parse_args()
    run(args.seed, args.out, args.max_mirrors, not args.no_screenshot, args.use_netra,
        args.no_js_render)
