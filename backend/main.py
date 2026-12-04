import asyncio
from tools import (
    DAFTAR_ANALIS,
    MODEL_JURI_PPLX,
    MODEL_JURI_CADANGAN,
    MODEL_JURI_QWEN,
    tanya_analis,
    evaluasi_via_perplexity,
    evaluasi_via_typesafe_fallback,
    sintesis_streaming,
    simpan_laporan_md,
)


async def jalankan_evaluasi(kasus: str):
    print(f"\n[1/3] Mengirim kasus ke {len(DAFTAR_ANALIS)} analis lintas-vendor...")
    tasks = [tanya_analis(cfg, kasus) for cfg in DAFTAR_ANALIS]
    hasil_semua = await asyncio.gather(*tasks, return_exceptions=True)

    laporan_debat = []
    model_sukses = []
    for h in hasil_semua:
        if isinstance(h, Exception):
            print(f"      [GAGAL] {h}")
            continue
        print(f"      [OK] {h['label']} selesai.")
        model_sukses.append(h["label"])
        laporan_debat.append(f"=== Pendapat {h['label']} ===\n{h['jawaban']}")

    if not laporan_debat:
        print("Semua analis gagal merespons.")
        return

    gabungan_teks = "\n\n".join(laporan_debat)

    # Tahap 2: Juri 3 Lapis (PPLX Flash -> PPLX Reguler -> TypeSafe Qwen4-Max)
    print(f"[2/3] Mengukur distribusi probabilitas via {MODEL_JURI_PPLX}...")
    try:
        prob_model, prob_risiko, skor_sepakat, confidence, juri_aktif = await evaluasi_via_perplexity(
            kasus, gabungan_teks, model_sukses
        )
    except Exception as e:
        print(f"      [FALLBACK JURI 1] {MODEL_JURI_PPLX} gagal ({e}), pindah ke {MODEL_JURI_CADANGAN}...")
        try:
            prob_model, prob_risiko, skor_sepakat, confidence, juri_aktif = await evaluasi_via_perplexity(
                kasus, gabungan_teks, model_sukses, MODEL_JURI_CADANGAN
            )
        except Exception as e2:
            print(f"      [FALLBACK JURI 2] {MODEL_JURI_CADANGAN} gagal ({e2}), pindah ke {MODEL_JURI_QWEN}...")
            prob_model, prob_risiko, skor_sepakat, confidence, juri_aktif = await evaluasi_via_typesafe_fallback(
                kasus, gabungan_teks, model_sukses
            )

    print("\n" + "=" * 64)
    print(f"HASIL EVALUASI PROBABILITAS ({len(model_sukses)} MODEL AKTIF)")
    print(f"Juri: {juri_aktif}")
    print("=" * 64)
    print("Bobot Keyakinan Model Terbaik:")
    for nama, nilai in sorted(prob_model.items(), key=lambda x: x[1], reverse=True):
        print(f"  - {nama:<45} : {nilai * 100:.1f}%")

    print("\nDistribusi Risiko Solusi:")
    for level, nilai in prob_risiko.items():
        print(f"  - {level.capitalize():<45} : {nilai * 100:.1f}%")

    print(f"\nSkor Konsensus Lintas-Vendor                : {skor_sepakat * 100:.1f}%")
    print(f"Decision Confidence Juri                    : {confidence * 100:.1f}%")
    print("=" * 64)
    print("\nJAWABAN FINAL GABUNGAN (KETUA SIDANG):\n")

    # Tahap 3: Sintesis Jawaban Akhir (Streaming)
    jawaban_final = await sintesis_streaming(kasus, gabungan_teks)
    file_tersimpan = simpan_laporan_md(
        kasus, juri_aktif, prob_model, prob_risiko, skor_sepakat, confidence, jawaban_final
    )
    print(f"\n[Tersimpan otomatis di: {file_tersimpan}]")
    print("-" * 64 + "\n")


async def main():
    print("=== ENGINE PENALARAN MULTI-VENDOR + PERPLEXITY DECIDER ===")
    print("Ketik 'exit' atau 'keluar' untuk berhenti.\n")
    while True:
        soal = input("Kasus / Pertanyaan > ").strip()
        if not soal:
            continue
        if soal.lower() in {"exit", "keluar", "quit"}:
            print("Selesai.")
            break
        await jalankan_evaluasi(soal)


if __name__ == "__main__":
    asyncio.run(main())