# Arama-Kurtarma Görevlerinde İHA Sürüleri: kod ve sonuçlar

Bu depo, "Arama-Kurtarma Görevlerinde İHA Sürüleri: Tespit, Yanlış Alarm ve Yönlendirme Yöntemlerinin
Karşılaştırmalı Değerlendirmesi" başlıklı makalenin (M. Kara, D. N. Demir, M. Yeşil, B. H. Karademir;
Bilgisayar Mühendisliği Bölümü, Hava Harp Okulu, Millî Savunma Üniversitesi) benzetim kodunu, dedektör
betiklerini ve makalede raporlanan bütün sonuçların ham verisini içerir.

## Klasörler
| Klasör | İçerik |
|---|---|
| `src/` | Ağ simülatörü (`netsim*.py`), ortak ayarlar (`config.py`), istatistik (`stats.py`), deney betikleri (`run_*.py`) |
| `detector/` | YOLOv5s veri hazırlığı, eğitim, değerlendirme, AP50 şekli |
| `report/` | Sonuç CSV'lerinden tabloları ve Word raporunu üreten betikler |
| `data/` | Planlı uçuş rotaları, dedektör profili, EİAK ağırlıkları, veri bölünme kaydı |
| `results/` | Raporlanan sonuçların ham verisi (koşu başına bir satır) ve dedektör ölçümleri |

`netsim.py` temel simülatördür; `netsim21.py` ... `netsim35.py` onun üzerine eklenen katmanlardır (her biri bir
öncekini kalıtır). Hepsi gereklidir; dosya numaraları ayrı deney sürümleri değildir. EİAK `netsim34.py` ve
`netsim35.py` ile birlikte çalışır. Kodda `policy="ABC"` EİAK'ın komşu seçim ailesinin adıdır; yapay arı kolonisi
yöntemi `rabc="path"` ile seçilir.

## Deneyler
Proje klasöründen çalıştırılır. Süreler bilgisayara bağlıdır; büyük deneyler uzun sürer.

| Komut | Çıktı | Koşu |
|---|---|---|
| `python src/run_main.py` | `results/main.csv`: bütün yöntemlerin karşılaştırması | 2970 |
| `python src/run_experiments.py run` | `results/experiments.csv`: bağlantı protokolü, doygun kanal, parça çıkarma, filtre, eve dönüş, arama, merkezi video, ayar taraması | 9180 |
| `python src/run_checks.py` | `results/checks.csv`: doygun kanal tanısı, AODV 3 s | 810 |
| `python src/run_sensitivity.py` | `results/sensitivity.csv`: yanlış alarm varsayımları, konum hatası, kanal şiddeti | 1920 |
| `python src/run_battery.py` | `results/battery.csv`: pil teriminin etkisi (6000-6029 tohumları) | 1920 |
| | **Toplam** | **16.800** |

Ek hesaplar (benzetim koşusu değildir):

| Komut | Çıktı | Açıklama |
|---|---|---|
| `python src/net_deploy.py` | `results/net/N5_branching.csv`: çoklu hedef dallanma geometrisi (makale Bölüm 5.8, Tablo A15) | 36 belirlenimci geometride gereken İHA sayısı; röle sayısı `ceil(max(d - 60, 0) / 360)`, dallanma düğümü küme ağırlık merkezinde |
| `python src/packet_size.py` | `results/N1_packet_size.csv`: koordinat paketi boyutu | Paket kodlamalarına göre bayt hesabı |

`python src/run_experiments.py check` varsayılan ayarın `main.csv` ile aynı sonucu verdiğini denetler.
Betikler 8 süreç kullanır; iki büyük deneyi aynı anda çalıştırmayın (bellek yetmeyebilir).
Deney betikleri `results/` altındaki dosyaların üzerine yazar.

## Rapor ve tablolar
    python detector/plot_ap50.py
    python report/make_report.py

## Dedektör
Bu klasöre dahil olmayanlar: ham veri kümeleri (INRIA, E-FPDS, HERIDAL), YOLOv5 v7.0 kaynak kodu ve eğitilmiş
ağırlıklar. YOLOv5 v7.0'ı `yolov5/` klasörüne koyun (uyumluluk değişiklikleri `detector/yolov5_PATCHES.md`),
`yolov5s.pt` dosyasını `weights_pretrained/` altına koyun, veri kümelerinin yolunu `DATASETS_DIR` ile verin.

    python detector/prepare_data.py
    python detector/add_efpds_test.py <E-FPDS test klasörü>
    python detector/rebuild_report.py
    python detector/build_person.py
    python detector/run_train_queue.py merged
    python detector/run_train_queue.py matrix
    python detector/run_train_queue.py ft --seeds 0
    python detector/run_eval_all.py

Eğitim ayarları: YOLOv5 v7.0 varsayılan SGD ve hiperparametreleri (lr0 = 0,01), toplu iş 16, hiçbir katman
dondurulmamış; ön eğitim 40 dönem, HERIDAL ince ayarı 30 dönem. İnce ayar yapılandırması (640/1280 px,
varsayılan/güçlü artırım) yalnızca tohum 0 ve doğrulama kümesiyle seçilmiştir (`results/detector/D4_selection.json`);
döşeme bindirmesi aynı şekilde seçilmiştir (`results/detector/D5_selection.json`).

## Sınırlar
Ağ sonuçları simülasyondur; kanal modeli NS-3 değil, bu çalışma için yazılmış bir soyutlamadır.

## Ek tanı ve doğrulama deneyleri (src/ek, results/ek)

| Betik | Ne ölçer | Çıktı |
|---|---|---|
| `src/ek/exp_hoca.py m1` | Dedektörün tespit olasılığına duyarlılık (Tablo A3) | `hoca_m1.csv` |
| `src/ek/exp_hoca.py m2`, `m2b` | Kare aralığına uyarlanan teyit kuralı (Tablo A6) | `hoca_m2.csv`, `hoca_m2b.csv` |
| `src/ek/exp_hoca.py m3`, `m3b`, `m3k` | Merkezi videoda video hızı, bağ hızı ve tamponun ayrı etkisi (Tablo 8) | `hoca_m3*.csv` |
| `src/ek/exp_hoca.py m4` | MPR'li OLSR (Tablo 12) | `hoca_m4.csv` |
| `src/ek/exp_hoca.py m7` | Zamanında ve eninde sonunda teslim (Tablo A9) | `hoca_m7.csv` |
| `src/ek/diag_aodv.py` | AODV teslimini kanal şiddetiyle artıran etken (Tablo A14) | `diag_aodv.csv` |
| `src/ek/exp_dal_net.py run` | Dallanma yerleşimlerinde haberleşme başarımı (Tablo A16) | `dal_net.csv` |
| `src/ek/fig4_uyarlamali.py` | Şekil 4 (uyarlamalı teyit eklenmiş) | `results/figures/fig4_uyarlamali.png` |
| `src/run_direct.py` | Doğrudan HERIDAL modelinin ölçülen profiliyle (`results/detector/D6_direct_s*_tiled.json`) ağ sonuçları (Bölüm 5.2) | `results/direct.csv` |
