import json
from pathlib import Path
import pandas as pd
import streamlit as st

BASE = Path(__file__).parent
BOBOT_IDLE = 21.4  # estimasi regresi dari JSON; ganti dengan bobot final tim analytics

st.set_page_config(page_title="STEI Dashboard", layout="wide")

data = {p.stem.replace("data_video_", ""): json.loads(p.read_text())
        for p in sorted((BASE / "data").glob("*.json"))}
if not data:
    st.error("Folder data/ kosong. Salin file data_*.json ke sana.")
    st.stop()
names = list(data)

def frame(n):
    return pd.DataFrame(data[n]["time_series"]).set_index("second")

def pick(label, default, key):
    return st.sidebar.selectbox(label, names, index=names.index(default) if default in names else 0, key=key)

peran = st.sidebar.radio("Peran pengguna", ["Dinas Perhubungan / Pemkot", "Manajemen Sekolah"])
putus = st.sidebar.toggle("Simulasikan CCTV terputus")
st.sidebar.header("Pilih rekaman")
peak = pick("Jam sibuk (peak)", "padat_2", "peak")
base = pick("Pembanding (baseline)", "sepi_1", "base")

st.title("STEI: dampak lalu lintas antar-jemput sekolah")
meta, summ, df = data[peak]["metadata"], data[peak]["summary"], frame(peak)
b_summ = data[base]["summary"]

if meta["avg_confidence"] < 0.40:
    st.warning(f"Low Confidence Detection: rata-rata confidence {peak} = {meta['avg_confidence']:.2f}")
if data[base]["metadata"]["avg_confidence"] < 0.40:
    st.warning(f"Low Confidence Detection: rata-rata confidence {base} = {data[base]['metadata']['avg_confidence']:.2f}")

c = st.columns(4)
c[0].metric("STIX rata-rata", summ["avg_stix"], f"{summ['avg_stix'] - b_summ['avg_stix']:+} vs baseline", delta_color="inverse")
c[1].metric("STIX puncak", summ["max_stix"], f"{summ['max_stix'] - b_summ['max_stix']:+} vs baseline", delta_color="inverse")
c[2].metric("Kendaraan terlacak di ROI", summ["total_tracked_roi"])
c[3].metric("Confidence rata-rata", f"{meta['avg_confidence']:.2f}")

left, right = st.columns(2)
for col, n, label in ((left, peak, "Peak"), (right, base, "Baseline")):
    col.subheader(f"{label}: {n}")
    video = BASE / "videos" / f"{n}.mp4"
    if video.exists() and not (putus and n == peak):
        col.video(str(video))
    else:
        col.error("CCTV Disconnected / Stream Loss. Menampilkan data historis terakhir.")

st.subheader(f"Rekomendasi untuk {peran}")
if peran == "Dinas Perhubungan / Pemkot":
    st.markdown("""- Tinjau koridor dengan STIX tinggi sebagai kandidat titik rawan.
- Evaluasi kebutuhan petugas atau rekayasa lalu lintas pada jam puncak.
- Bandingkan STIX sebelum dan sesudah intervensi di lokasi yang sama.""")
else:
    st.markdown("""- Evaluasi jadwal kepulangan bergelombang.
- Tata zona drop-off dan area tunggu di dalam sekolah.
- Batasi waktu berhenti di depan gerbang dan siapkan petugas pengatur.""")
st.caption("Rekomendasi umum per peran, bukan hasil analisis otomatis. Pemilihan peran hanya simulasi, tanpa login.")

st.subheader("Peak vs baseline per detik")
for key, title in (("stix", "Skor STIX"), ("roi_vehicles", "Kendaraan di ROI"), ("idle_count", "Kendaraan berhenti (idle)")):
    st.markdown(f"**{title}**")
    st.line_chart(pd.DataFrame({f"Peak ({peak})": df[key], f"Baseline ({base})": frame(base)[key]}))
st.caption("Rekaman berasal dari lokasi yang berbeda, jadi perbandingan ini bersifat ilustratif.")

st.subheader("What-if: pengurangan waktu tunggu")
cut = st.slider("Pengurangan waktu tunggu (%)", 10, 60, 30, 5)
proj = (df["stix"] - BOBOT_IDLE * df["idle_count"] * cut / 100).clip(0, 100)
before, after = df["stix"].mean(), proj.mean()
a, b, d = st.columns(3)
a.metric("STIX saat ini", f"{before:.1f}")
b.metric("STIX proyeksi", f"{after:.1f}", f"{after - before:+.1f}", delta_color="inverse")
d.metric("Penurunan", f"{(before - after) / before * 100 if before else 0:.1f}%")
st.line_chart(pd.DataFrame({"Saat ini": df["stix"], "Proyeksi": proj}))
st.caption("Asumsi: hanya komponen kendaraan idle yang berkurang sebanding dengan waktu tunggu. Ini proyeksi sederhana, belum tervalidasi.")

report = pd.concat(
    [frame(n).reset_index().assign(rekaman=n, avg_confidence=data[n]["metadata"]["avg_confidence"]) for n in names]
)
report.loc[report.rekaman == peak, "stix_proyeksi"] = proj.round(1).values
report["pengurangan_tunggu_persen"] = report.rekaman.map({peak: cut})
st.download_button("Download CSV audit", report.to_csv(index=False).encode("utf-8"), "stei_audit.csv", "text/csv")
