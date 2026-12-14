from pathlib import Path

FOLDER_PROYEK = Path(__file__).resolve().parent

INTERVAL_DETIK = 300        # 5 menit
INDEX_KAMERA = 0            # 0 = webcam utama
FRAME_PEMANASAN = 15        # buang frame awal agar exposure stabil
KUALITAS_JPEG = 90
TULIS_WAKTU = True

FOLDER_ANTRE = FOLDER_PROYEK / "foto" / "antre"
FOLDER_TERKIRIM = FOLDER_PROYEK / "foto" / "terkirim"
FILE_LOG = FOLDER_PROYEK / "webcam.log"

# Isi manual jika deteksi otomatis gagal, misal: r"G:\My Drive"
LOKASI_MY_DRIVE = None
NAMA_FOLDER_TUJUAN = "Webcam-IoT"
