CLIP DOWNLOADER
Web lokal untuk mengunduh POTONGAN video YouTube (bukan seluruh video).
Berjalan hanya di komputermu (127.0.0.1), tidak ada data yang dikirim ke server lain
selain yang memang diminta yt-dlp ke YouTube.

ISI FOLDER
  app.py             server lokal (hanya butuh Python, tanpa pip install)
  index.html         tampilan web
  start.bat          jalankan aplikasi (Windows)
  install_tools.bat  pasang Python, yt-dlp, ffmpeg lewat winget (Windows)
  update_ytdlp.bat   perbarui yt-dlp (lakukan ini kalau unduhan mendadak gagal)
  start.sh           jalankan di Mac/Linux
  downloads/         hasil unduhan akan muncul di sini
  watermarks/        logo dan teks watermark yang tersimpan

INSTALL (Windows, sekali saja)
  1. Klik dua kali install_tools.bat. Tunggu sampai selesai, lalu TUTUP jendelanya.
  2. Klik dua kali start.bat. Saat pertama kali, yt-dlp dipasang otomatis lewat pip.
     Browser terbuka otomatis di http://localhost:8787
  Kalau winget tidak ada: pasang Python (python.org, centang "Add to PATH") dan ffmpeg
  (ffmpeg.org) secara manual.

INSTALL (Mac/Linux)
  Pasang python3, yt-dlp, ffmpeg (misalnya: brew install yt-dlp ffmpeg), lalu ./start.sh

CARA PAKAI
  1. Tempel link YouTube, klik "Cek video". Player dan durasi video muncul.
  2. Tentukan potongan, pilih salah satu cara:
     a. Putar video di player, berhenti di titik awal, klik "Ambil dari player" pada Mulai.
        Ulangi untuk Selesai.
     b. Ketik waktu langsung, misalnya 3:25:00.
     c. Tempel rentang dari transkrip di kolom "Tempel rentang", misalnya
        3:25:00 - 3:25:49  (format 3.25.00 - 3.25.49 juga dikenali).
     Tombol -5/-1/+1/+5 menggeser per detik. Bilah kuning menunjukkan posisi potongan
     di dalam video (geser untuk perkiraan kasar saja).
  3. Klik "Putar potongan" untuk memeriksa, lalu "Unduh potongan".
  4. Hasil muncul di bagian "Hasil di folder" dan di folder downloads/. Nama file memuat
     rentang waktunya, misalnya Judul_032500-032549.mp4.

LAYOUT 9:16 DUA LAYAR (facecam atas, gameplay bawah)
  1. Setelah potongan terunduh, klik "Layout 9:16" pada file di daftar "Hasil di folder"
     (atau pada unduhan yang sudah selesai). Bagian "Layout 9:16 dua layar" terbuka.
  2. Geser slider frame sampai wajah streamer terlihat jelas.
  3. Kotak putus-putus BIRU = bagian video yang jadi facecam (arahkan ke wajah streamer).
     Kotak putus-putus MERAH = bagian video yang jadi gameplay (arahkan ke bagian game).
     Geser kotak untuk memindah, tarik sudutnya untuk mengubah ukuran. Rasio terkunci
     supaya gambar tidak gepeng. Dengan keyboard: klik kotak, lalu panah untuk geser
     (Shift = langkah kecil), tombol + dan - untuk ukuran.
  4. Pratinjau 9:16 di kanan menunjukkan hasil akhir secara langsung.
  5. Atur "Tinggi facecam" dan "Tinggi gameplay" (default 760 dan 780 px dari 1920).
     Sisa tinggi di bawah dipakai sebagai area kosong untuk watermark campaign dan caption.
     Latar area itu bisa blur dari gameplay atau hitam.
  6. Klik "Buat video 9:16". Hasil 1080x1920 (H.264 + AAC) muncul di daftar dengan nama
     <nama>_9x16.mp4. Posisi kotak diingat untuk video berikutnya dengan rasio yang sama.
  Catatan: pratinjau memakai pemutar browser (Chrome/Edge). Render memakai ffmpeg dan
  butuh beberapa saat, sekitar sebanding dengan durasi clip pada laptop biasa.

WATERMARK (logo dan teks, langsung di hasil 9:16)
  Di bagian "Watermark" pada editor layout:
  - Unggah logo: pilih PNG (disarankan transparan), JPG, atau WebP, misalnya logo motion.klip.
    Logo tersimpan di folder watermarks/ dan bisa dipilih lagi lewat "Logo tersimpan".
  - Tambah teks: tulis teks (boleh beberapa baris dan emoji), pilih font, ukuran, warna, dan
    latar (kotak gelap bulat, garis tepi, atau tanpa latar). Teks digambar di browser jadi
    gambar PNG, jadi font dan emoji apa pun aman dan tampilannya sama dengan hasil akhir.
  - Geser watermark langsung di pratinjau 9:16 (ada tarikan ke tengah). Panah keyboard
    juga bisa. Atur "Ukuran" dan "Terang" (transparansi), atau pakai "Posisi cepat".
  - Maksimal 4 watermark. Watermark baru otomatis ditaruh di area kosong bawah dan ditumpuk
    tanpa saling menimpa. Susunan terakhir diingat untuk video berikutnya.
  - Klik "Buat video 9:16": semua watermark ikut tergabung di video.
  Catatan: ikuti aturan brief soal posisi, ukuran, dan teks watermark yang wajib.

TIPS KUALITAS HD
  - Pilih kualitas 1080p (default). Kalau info video bilang resolusi tertinggi hanya 720p,
    VOD stream mungkin belum selesai diproses YouTube. Cek lagi beberapa jam kemudian.
  - Pakai margin 1-2 detik di "Opsi lanjutan" supaya awal dan akhir tidak terpotong mepet.
  - Potong presisi (default aktif) membuat titik potong tepat. Hasilnya tetap berkualitas
    tinggi; matikan hanya kalau ingin tanpa re-encode.
  - Format H.264 (default aktif) paling aman untuk CapCut. Untuk 1440p/4K YouTube biasanya
    hanya menyediakan VP9/AV1, yang kadang bermasalah di CapCut.

MASALAH UMUM
  Error "yt-dlp.exe - Bad Image"  file yt-dlp.exe rusak/diblokir antivirus. Aplikasi ini
                               memakai yt-dlp versi pip, jadi jalankan di CMD:
                               py -m pip install -U "yt-dlp[default]"
                               (opsional: winget uninstall yt-dlp.yt-dlp)
  Error soal JavaScript runtime  jalankan: winget install DenoLand.Deno lalu buka ulang
  "yt-dlp belum terpasang"     jalankan install_tools.bat lalu buka ulang start.bat
  Gagal 403 / format tidak ada jalankan update_ytdlp.bat
  Diminta login / bukan bot    buka "Opsi lanjutan" > Cookies browser, pilih browser yang
                               sudah login YouTube
  Player tidak muncul          video melarang embed atau tidak ada internet; isi waktu manual
  Port 8787 dipakai            jalankan dengan CLIPPER_PORT=8788 (set CLIPPER_PORT=8788 di CMD)
  Siaran masih live            tunggu selesai dan VOD diproses; potongan live tidak bisa diunduh

CATATAN PENTING
  Unduh dan pakai footage hanya jika diizinkan brief campaign dan aturan YouTube/creator.
  Aplikasi ini hanya alat bantu; tanggung jawab penggunaan ada padamu.

KEAMANAN
  Server hanya menerima koneksi dari komputermu sendiri (127.0.0.1), menolak permintaan
  dari situs lain, dan hanya menerima link youtube.com / youtu.be.
