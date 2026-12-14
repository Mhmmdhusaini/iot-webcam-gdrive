import sys
from datetime import datetime
from pathlib import Path

import cv2

import config


def _buka_kamera():
    """Buka webcam (pakai DirectShow di Windows agar lebih cepat)."""
    if sys.platform == "win32":
        return cv2.VideoCapture(config.INDEX_KAMERA, cv2.CAP_DSHOW)
    return cv2.VideoCapture(config.INDEX_KAMERA)


def _tulis_waktu(frame, waktu):
    """Tulis tanggal dan jam di pojok kiri bawah frame."""
    teks = waktu.strftime("%d-%m-%Y %H:%M:%S")
    posisi = (10, frame.shape[0] - 15)
    font = cv2.FONT_HERSHEY_SIMPLEX
    cv2.putText(frame, teks, posisi, font, 0.7, (0, 0, 0), 4, cv2.LINE_AA)
    cv2.putText(frame, teks, posisi, font, 0.7, (255, 255, 255), 2, cv2.LINE_AA)


def ambil_foto(folder: Path = config.FOLDER_ANTRE) -> Path:
    """Ambil satu foto dari webcam dan simpan ke folder antre."""
    kamera = _buka_kamera()
    try:
        if not kamera.isOpened():
            raise RuntimeError(f"Webcam index {config.INDEX_KAMERA} tidak bisa dibuka")

        for _ in range(config.FRAME_PEMANASAN):
            kamera.read()

        berhasil, frame = kamera.read()
        if not berhasil or frame is None:
            raise RuntimeError("Webcam terbuka, tetapi gagal membaca gambar")
    finally:
        kamera.release()

    waktu = datetime.now()
    if config.TULIS_WAKTU:
        _tulis_waktu(frame, waktu)

    # Pakai imencode + write_bytes agar aman terhadap path non-ASCII
    berhasil, data = cv2.imencode(
        ".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, config.KUALITAS_JPEG]
    )
    if not berhasil:
        raise RuntimeError("Gagal mengubah gambar ke format JPG")

    folder.mkdir(parents=True, exist_ok=True)
    tujuan = folder / f"webcam_{waktu:%Y%m%d_%H%M%S}.jpg"
    sementara = tujuan.with_suffix(".part")
    sementara.write_bytes(data.tobytes())
    sementara.replace(tujuan)
    return tujuan
