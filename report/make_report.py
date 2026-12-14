"""Sonuç CSV'lerinden bütün tabloları ve Word raporunu üretir.  python report/make_report.py
Gerekli: Microsoft Edge (akış şemalarını görsele çevirmek için); AP50 şekli için önce detector/plot_ap50.py."""
import sys
from pathlib import Path
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import flowcharts
from stats import compare, holm

ROOT = Path(__file__).resolve().parents[1]
R = ROOT / "results"
FIG = R / "figures"
OUT = ROOT / "report" / "Deneyler - Guncel Belge.docx"


def num(x, d=2):
    return "–" if pd.isna(x) else f"{x:.{d}f}".replace(".", ",")


NO = {"t": 0, "s": 0}


def tcap(cap):
    if not cap:
        return ""
    NO["t"] += 1
    return f"<p class='cap'><b>Tablo {NO['t']}.</b> {cap}</p>"


def table(head, rows, cls="small", cap=""):
    h = "".join(f"<th>{c}</th>" for c in head)
    b = "".join("<tr>" + "".join(c if str(c).startswith("<td") else f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return tcap(cap) + f"<table class='{cls}'><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table>"


def fig(n, cap, w=100):
    p = FIG / (n + ".png"); assert p.exists(), p
    NO["s"] += 1
    return f"<figure><img style='width:{w}%' src='{p.as_uri()}'><figcaption><b>Şekil {NO['s']}.</b> {cap}</figcaption></figure>"


def figsvg(svg, cap):
    NO["s"] += 1
    return f"<figure>{svg}<figcaption><b>Şekil {NO['s']}.</b> {cap}</figcaption></figure>"


def warn(t): return f"<div class='warn'>{t}</div>"
def box(t): return f"<div class='box'>{t}</div>"
def h2(t, page=True): return ("<div class='page'></div>" if page else "") + f"<h2>{t}</h2>"
def h3(t): return f"<h3>{t}</h3>"
def p(t): return f"<p>{t}</p>"
def ul(*items): return "<ul>" + "".join(f"<li>{i}</li>" for i in items) + "</ul>"


# ------------------------------------------------------------------ ana karşılaştırma verisi
T = pd.read_csv(R / "main.csv")
SC = [("mesh_hetero", "Örgü"), ("mesh_homog", "Örgü, eşit pil"), ("chain_hetero", "Zincir"), ("mesh_40", "40 afetzede"),
      ("U12", "12 İHA"), ("U20w", "20 İHA"), ("U30", "30 İHA")]
ME = "EIAK"
NAMES = [("EIAK", "<b>EİAK</b>"), ("AODV", "AODV"), ("OLSR", "OLSR"), ("MOPSO", "MOPSO"), ("ABC", "ABC (arı kolonisi)"),
         ("GPSR", "GPSR (açgözlü)"), ("GPSR+cevre", "GPSR (çevre modlu)"), ("Epidemic", "Epidemic"), ("SW4", "Spray-and-Wait"), ("GeoSaW", "GeoSaW-esinli"),
         ("Melez", "Melez"), ("Melez+GB", "Melez + geri basınç"), ("LECAR-A", "LECAR-esinli A"), ("LECAR-B", "LECAR-esinli B"), ("AO-AOMDV", "AO-AOMDV-esinli")]
G = T.groupby(["scenario", "variant"])[["delivery_ratio", "mean_latency_s", "total_kb", "found_victims", "buffer_drops"]].mean()
HIGHER = {"delivery_ratio": True, "mean_latency_s": False, "total_kb": False, "found_victims": True}


def tests(metric):
    """EİAK ile her yöntem: eşleştirilmiş t, senaryo içinde Holm. +1: EİAK anlamlı iyi, -1: kötü, 0: fark yok."""
    out = {}
    for s, _ in SC:
        d = T[T.scenario == s]
        piv = d.pivot(index="seed", columns="variant", values=metric)
        vs = [v for v, _ in NAMES if v != ME and v in piv.columns]
        res = [compare(piv[v], piv[ME]) for v in vs]
        ph = holm(pd.Series([1.0 if pd.isna(r[2]) else r[2] for r in res]))
        for v, r, q in zip(vs, res, np.asarray(ph)):
            better = (r[1] > 0) == HIGHER[metric]
            out[(s, v)] = 0 if (q >= 0.05 or r[1] == 0) else (1 if better else -1)
    return out


TS = {m: tests(m) for m in HIGHER}


def matrix(metric, d, cap=""):
    rows = []
    for v, n in NAMES:
        r = [n]
        for s, _ in SC:
            if (s, v) not in G.index:
                r.append("–"); continue
            x = num(G.loc[(s, v), metric], d)
            k = TS[metric].get((s, v), 0)
            r.append(f"<td class='win'>{x} +</td>" if k == 1 else f"<td class='lose'>{x} −</td>" if k == -1 else x)
        rows.append(r)
    return table(["Yöntem"] + [l for _, l in SC], rows, "small", cap)


def scoreboard():
    rows = []
    for v, n in NAMES[1:]:
        r = [n]
        for m in ["delivery_ratio", "mean_latency_s", "total_kb"]:
            vals = [TS[m][(s, v)] for s, _ in SC if (s, v) in TS[m]]
            r.append(f"{vals.count(1)} / {vals.count(0)} / {vals.count(-1)}")
        rows.append(r)
    return table(["EİAK şu yönteme göre", "Teslim: üstün / fark yok / geride", "Gecikme: üstün / fark yok / geride", "Trafik: üstün / fark yok / geride"], rows, cap="EİAK'ın yedi senaryonun kaçında anlamlı üstün, farksız veya geride olduğu.")


def g(v, s, m="delivery_ratio", d=3):
    return num(G.loc[(s, v), m], d)


def pct_of(v, s):
    return f"%{100 * G.loc[(s, ME), 'total_kb'] / G.loc[(s, v), 'total_kb']:.0f}"


# ------------------------------------------------------------------ yöntem tanımları
METHODS = [
    ["<b>EİAK</b>", "Puanlı ileri komşu seçimi + geri basınç + bağlantı kapısı (Bölüm 3)", "Yok", "Duruma göre bekler veya taşır", "Pil, ilerleme, tampon", "Tek", "Bizim birleşimimiz; parçaları bilinen"],
    ["AODV", "En az sekmeli tam yolu istek yayınıyla bulur, 10 s saklar", "İsteğe bağlı yayın", "Bekler", "Yalnız sekme sayısı", "Tek", "Literatür; sadeleştirilmiş"],
    ["OLSR", "Topolojiyi 5 s'de bir herkese yayar, tablodan en kısa yolu izler", "Sürekli", "Bekler", "Yalnız sekme sayısı", "Tek", "Literatür; sadeleştirilmiş"],
    ["MOPSO", "Parçacık sürüsüyle yol arar; maliyet = sekme + yoldaki pil eksikliği", "İsteğe bağlı", "Bekler", "Sekme, pil", "Tek", "Tek puana indirgenmiş çok amaç"],
    ["ABC (arı kolonisi)", "Aynı maliyeti yapay arı kolonisiyle en küçükler", "İsteğe bağlı", "Bekler", "Sekme, pil", "Tek", "Karaboga ABC"],
    ["GPSR (açgözlü)", "GS'ye en yakın ileri komşu", "Yok", "Taşır; ileri komşu yoksa bekler", "Konum", "Tek", "Literatür; yalnız açgözlü mod"],
    ["GPSR (çevre modlu)", "Açgözlü tıkanınca düzlemsel çizgede sağ el kuralıyla dolanır", "Yok", "Dolanır", "Konum", "Tek", "Karp ve Kung 2000'e göre"],
    ["Epidemic", "Pakete sahip olmayan her komşuya kopya verir", "Yok", "Taşır ve kopyalar", "Yok", "Sınırsız", "Literatür; sadeleştirilmiş"],
    ["Spray-and-Wait", "4 kopyayı ikiye bölerek dağıtır, sonra GS'yi bekler", "Yok", "Taşır", "Yok", "4", "Literatür"],
    ["GeoSaW-esinli", "Planlı rotasına göre GS'ye en az 30 s daha erken varacak komşuya verir", "Yok", "Taşır", "Planlı rota", "Tek", "Esinli; orijinal çok kopyalı"],
    ["Melez", "Tam yol varsa AODV yolu, yoksa en yakın ileri komşu", "İsteğe bağlı", "Taşır", "Sekme veya konum", "Tek", "Route or Carry ile aynı mantık"],
    ["Melez + geri basınç", "Melez; tamponu dolu komşuya göndermez", "İsteğe bağlı", "Taşır", "+ tampon", "Tek", "Bilinen mekanizmaların birleşimi"],
    ["LECAR-esinli A ve B", "Uzaklık ve tampon doluluğundan maliyet; en düşük maliyetli komşu emanetçi olur, yoksa ~31 s bekler", "Yok", "Taşır", "Konum, tampon", "Tek", "Esinli; denklemin iki okunuşu"],
    ["AO-AOMDV-esinli", "Yol varken daha az sekmeli komşular arasından 4 ölçütlü puan", "İsteğe bağlı", "Bekler", "Bağ ömrü, pil, tampon, sekme", "Tek", "Esinli; ağırlıklar varsayım"],
]

DIFF = [
    ["AODV, OLSR, MOPSO, ABC", "Bunlar önce uçtan uca yol ister. EİAK yol aramaz, yalnız komşusuna bakar; bu yüzden kontrol trafiği düşüktür ve gerektiğinde yol olmadan da paketi ilerletir."],
    ["GPSR", "GPSR yalnız uzaklığa bakar. EİAK pil ve tamponu da puana katar, dolu komşuya göndermez, kopukken beklemeyi seçebilir."],
    ["Epidemic, Spray-and-Wait", "Bunlar kopya çoğaltır. EİAK tek kopya taşır."],
    ["GeoSaW-esinli", "GeoSaW komşunun gelecekteki rotasına bakar; EİAK anlık konuma ve geçmiş bağlantıya bakar."],
    ["Melez", "Melez yol varsa en kısa yolu, yoksa hep taşımayı seçer. EİAK yol bilgisini yalnız 'var/yok' olarak kullanır, yolun kendisini hesaplamaz; yeni kopmuşsa bekler."],
    ["LECAR-esinli", "İkisi de komşu tamponuna bakar. LECAR uzaklık-tampon maliyetini en küçükler, pile ve bağlantı geçmişine bakmaz; EİAK yalnız ileri komşuyu aday alır."],
    ["AO-AOMDV-esinli", "AO-AOMDV tam yol yoksa bekler ve yolu keşifle bulur; EİAK keşif yapmaz."],
]

OTHER = [
    ["Teyit (2/3)", "Aynı yerde son 3 karenin 2'sinde görülmeyen tespit atılır", "Anlık yanlış alarm"],
    ["Tekilleştirme", "Aynı konum belirli süre içinde yeniden raporlanmaz", "Aynı nesnenin tekrarı"],
    ["Geri basınç", "Tamponu dolu komşuya gönderilmez", "Aktarma düğümünde kayıp"],
    ["Eskiyi atma", "Tampon dolunca en eski paket atılır", "Eski paketlerin birikmesi"],
    ["Bağlantı kapısı", "GS'ye yol yoksa, son 300 s'deki duruma göre bekletir veya iletir", "Paketin çıkmazda takılması"],
    ["Eve dönüş (RTB) + tampon", "Pil dönüş eşiğine inince üsse uçar, inişte boşaltır", "Veri ve İHA kaybı"],
]

LIT = [
    ["Route or Carry (Asadpour ve ark., IEEE TMC)", "FANET arama-kurtarma", "En kısa yol", "Yakın komşuya ver ya da taşı", "Yok"],
    ["Pu ve Carpenter, To Route or To Ferry (2019)", "FANET arama-kurtarma", "Keşfedilen yol", "Feribot İHA'ya ver ya da uçarak taşı", "Yok"],
    ["LAROD-LoDiS (Kuiper ve Nadjm-Tehrani, IEEE TVT)", "FANET keşif", "Ayrım yok, açgözlü", "Bekle", "Yok"],
    ["GeoSaW (Sensors 2018; kısmen okundu)", "FANET arama-kurtarma", "Ayrım yok", "Planlı rotaya göre taşıyıcı", "Yok"],
    ["CAR (Musolesi ve Mascolo, IEEE TMC)", "Genel DTN", "DSDV yolu", "Geçmişten tahmin edilen taşıyıcı", "Var"],
    ["CoMANDR (Raffelsberger tezi; 4. bölüm)", "MANET", "Yol", "Geçmiş faydası yüksek komşu, yoksa sakla", "Var"],
    ["SF-BATMAN (2012)", "MANET", "Yol", "Sakla", "Yok"],
    ["<b>EİAK</b>", "FANET arama-kurtarma", "Puanlı açgözlü iletim", "Son 300 s'de yol olduysa beklet, olmadıysa taşı", "Var (ikili)"],
]

# ------------------------------------------------------------------ belge
exec((Path(__file__).parent / "report_tables.py").read_text(encoding="utf-8"))
from config import CASE
from netsim35 import Cfg35

SENS = [("chain_hetero", "Zincir"), ("mesh_40", "Örgü, 40 afetzede"), ("U12", "12 İHA"), ("U20w", "20 İHA"), ("U30", "30 İHA")]
FOUR = [("chain_hetero", "Zincir"), ("mesh_40", "Örgü, 40 afetzede"), ("U12", "12 İHA"), ("U20w", "20 İHA")]


def m3(df, exp, s, v, m="delivery_ratio", d=3):
    return num(mean(df, exp, s, v, m), d)


def dl(df, exp, s, v):
    return f"{m3(df, exp, s, v)} / {mean(df, exp, s, v, 'mean_latency_s'):.0f}"


S = []
S.append("<h1>Arama-kurtarma İHA sürülerinde ağ darboğazları ve EİAK yönlendirme yöntemi</h1>")
S.append(p("Arama-kurtarma görevinde insansız hava araçları (İHA) insanı kendi üzerinde tespit eder ve yer istasyonuna (GS) görüntü yerine küçük bir koordinat paketi gönderir. İHA'ların birbirine aktarma yaparak kurduğu bu ağa uçan geçici ağ (FANET) denir. Bu belge, paketlerin sürü içinde nasıl iletildiğini, nerede tıkandığını, hangi çözümlerin işe yarayıp hangilerinin yaramadığını anlatır."))
S.append(warn("<b>Okurken akılda tutulacaklar</b>" + ul(
    "Ağ sonuçlarının tamamı <b>simülasyondur</b>; uçuş veya radyo ölçümü yoktur. Kanal modeli NS-3 paket benzetimi değil, bu çalışma için yazılmış bir soyutlamadır.",
    "Yanlış alarm sonuçları, kartın saniyede kaç tam görüntü işleyebildiğine bağlıdır; bu hız ölçülmemiştir (Bölüm 7.2).",
    "Literatürden uyarlanan yöntemler orijinal kodla değil, makalelerdeki tanımdan sadeleştirilerek yeniden yazılmıştır (Bölüm 4.5).",
    "EİAK'ın ayarları ayrı rastgele tohumlarda (1000–1029) yapıldı; karşılaştırmalar o tohumlardan bağımsız 4000–4029 tohumlarındadır.",
    "Literatür taraması sistematik değildir.")))

S.append(h2("1. Özet", page=False))
S.append("__OZET__")

# ---------------------------------------------------------------- 2
S.append(h2("2. Sistem ve deney düzeneği"))
S.append(figsvg(flowcharts.sistem(), "Sistemin uçtan uca akışı: İHA üzerinde tespit, süzme, çok sekmeli iletim ve yer istasyonu."))
S.append(table(["Öğe", "Değer"], [
    ["Dedektör", "YOLOv5s, HERIDAL veri kümesinde ince ayar, görüntüyü parçalara bölerek çıkarım; kişi başına tespit olasılığı 0,740, görüntü başına yanlış alarm 0,432"],
    ["Haberleşme", "Menzil 360 m, bağ hızı 250 kbit/s, İHA başına saniyede en çok 3 paket, tampon 50 paket, koordinat paketi 150 B (hesaplanan)"],
    ["Uçuş", "8 m/s, kamera ayak izi yarıçapı 60 m, görev 2400 s, pil bittiğinde düşme, dönüş payı %5"],
    ["Kanal", "Mesafeye bağlı paket hatası + paylaşımlı hava süresi + çarpışma soyutlaması; hafif, orta (ana ayar), ağır ve doygun düzeyleri"],
    ["İstatistik", "Aynı tohumda aynı dünya; 30 eşleştirilmiş tohum; eşleştirilmiş t-testi, Holm çoklu karşılaştırma düzeltmesi, eşik 0,05"],
    ["Ölçütler", "Teslim oranı (üretilen paketin GS'ye ulaşan payı), gecikme (yalnız ulaşan paketler), toplam trafik (veri + kontrol), ulaşan afetzede oranı, tampon taşması"]],
    cap="Bütün ağ deneylerinde ortak olan ayarlar."))
LAB = {"mesh_hetero": ("Örgü", "yan yana şeritler"), "mesh_homog": ("Örgü, eşit pil", "yan yana şeritler"), "chain_hetero": ("Zincir", "GS'den uzaklaşan bantlar"),
       "mesh_40": ("40 afetzede (örgü)", "yan yana şeritler"), "U12": ("12 İHA", "yan yana şeritler"), "U20w": ("20 İHA", "yan yana şeritler"), "U30": ("30 İHA", "yan yana şeritler")}
base = Cfg35()
rows = []
for k, (n, y) in LAB.items():
    c = CASE[k]
    rows.append([n, str(c.get("n_uav", base.n_uav)), str(c.get("n_victims", base.n_victims)), f"{c['area_x']:.0f} × {c['area_y']:.0f}", y,
                 f"%{c['batt_lo']:.0f}–{c['batt_hi']:.0f}" if c['batt_lo'] != c['batt_hi'] else f"%{c['batt_lo']:.0f}"])
S.append(table(["Senaryo", "İHA", "Afetzede", "Alan (m)", "Yerleşim", "Başlangıç pili"], rows,
               cap="Senaryo ölçekleri. Ağ karşılaştırmalarında en büyük sürü 30 İHA'dır; '40 afetzede' İHA sayısını değil hedef sayısını belirtir."))
S.append(table(["Kısaltma", "Açılımı"], [
    ["İHA / FANET / MANET", "İnsansız hava aracı / uçan geçici ağ / hareketli geçici ağ"],
    ["GS", "Yer istasyonu (ground station); paketlerin varış noktası"],
    ["DTN", "Gecikmeye dayanıklı ağ: yol yokken paketi saklayıp taşıyan ağ yaklaşımı"],
    ["EİAK", "Enerji ve İlerleme farkındalıklı Açgözlü Komşu seçimi (bu çalışmadaki yönlendirme kuralı)"],
    ["AODV / OLSR", "İsteğe bağlı / sürekli güncellenen klasik yol bulma protokolleri"],
    ["GPSR / LECAR / AO-AOMDV / GeoSaW", "Literatürdeki konum veya çok ölçütlü yönlendirme yöntemleri (Bölüm 4)"],
    ["MOPSO / ABC", "Parçacık sürüsü ve yapay arı kolonisi en iyileme algoritmaları"],
    ["RTB", "Pil azalınca üsse dönüş (return to base)"],
    ["NS-3", "Ağ araştırmalarında yaygın paket düzeyli benzetim yazılımı (bu çalışmada kullanılmadı)"],
    ["AP50", "Kesişim eşiği 0,5 için ortalama kesinlik (tespit başarımı ölçüsü)"]], cap="Kısaltmalar."))

# ---------------------------------------------------------------- 3
S.append(h2("3. EİAK yönlendirme kuralı"))
S.append(p("EİAK (Enerji ve İlerleme farkındalıklı Açgözlü Komşu seçimi) bir yol bulma algoritması değildir. Her İHA, elindeki paketi hangi komşuya vereceğine veya bekleteceğine yakınındaki bilgiyle karar verir. Komşular konum, pil ve tampon doluluğunu kısa durum mesajıyla bildirir. Adındaki 'arı kolonisi' çağrışımına karşın yapay arı kolonisi algoritması değildir."))
S.append(figsvg(flowcharts.eiak(), "EİAK'ın her İHA'da her saniye işlettiği karar akışı."))
S.append(h3("3.1 Tasarımın dayandığı dört soru"))
S.append(p("Arama-kurtarma FANET'inde bağlantı ya örgüde kısa süreli kopar ya da zincir biçiminde uzayan bölgede çoğu anda yoktur; yük ise yanlış alarmlar ve sürü büyüklüğüyle artar. Tasarım bu iki özelliğe dayanır. Aşağıdaki sorular tasarımın gerekçesini özetler; yanıtları Bölüm 6.2'dedir."))
S.append(table(["Soru", "Beklenti ve gerekçe", "Sınama"], [
    ["Yol yokken beklemek mi taşımak mı?", "Zincirde tam yol nadir olduğundan beklemek gecikmeyi uzatır; örgüde kopukluk kısa olduğundan beklemek paketi çıkmazdan korur. Geçmiş bağlantıya bakan 300 s penceresi iki durumu ayırır.", "Kural yok / hep bekle / 300 s kuralı; pencere 120, 300, 900 s"],
    ["Geri basınç büyük sürüde tampon taşmasını önler mi?", "Sürü büyüdükçe GS'ye yakın aktarma İHA'larında yük birikir; dolu komşuya göndermemek zincirleme kaybı keser.", "Geri basınç çıkarılır; 6–30 İHA"],
    ["Puana pili katmak yarar sağlar mı?", "Yükü pili yüksek aktarıcılara vermek, tamponuyla birlikte kaybolacak paketi azaltır.", "Pil terimi çıkarılır; pil %20–60 senaryoları"],
    ["Pil ve bağlantı geçmişi olmayan yöntem nasıl davranır?", "LECAR-esinli yöntem yalnız uzaklık ve tampona bakar; EİAK'ın ek bilgilerinin değerini gösterir.", "Aynı koşulda LECAR-esinli A ile karşılaştırma"]],
    cap="Tasarım soruları, beklentiler ve sınama yolu."))
S.append(h3("3.2 Kuralların gerekçesi"))
S.append(table(["Adım", "Ne yapar", "Neden"], [
    ["Aday süzgeci", "Yalnız GS'ye daha yakın, paketi görmemiş, pili %5'ten çok komşu", "Döngüyü ve geri gidişi önler; bitmek üzere olan İHA'ya yük vermez"],
    ["Puan", "0,6 pil + 0,3 ilerleme + 0,1 boş tampon", "Ağırlıklar ayar tohumlarında seçildi; pil teriminin etkisi Bölüm 6.3'tedir"],
    ["Geri basınç", "Seçilen komşunun tamponu doluysa, tamponu boş olan ve GS'ye en yakın adaya döner", "Dolu tampona gönderilen paket kaybolur"],
    ["Bağlantı kapısı", "GS'ye yol varsa iletir", "Yol yokken ileri vermek paketi bağlantısız bir grupta takabilir"],
    ["300 s kuralı", "Son 300 s içinde yol olduysa bekler, olmadıysa taşır", "Bağlantılı ağda beklemek, sürekli kopuk ağda taşımak amaçlanır"],
    ["Eskiyi atma", "Tampon doluyken en eski paket atılır", "Yeni tespitin girişini engellemez"]], cap="EİAK'ın adımları."))

S.append(h3("3.3 'GS'ye yol var mı' bilgisi mesajla yayıldığında"))
S.append(p("Ana karşılaştırmada bu bilgi bağlantı grafiğinden 5 s'de bir hazır olarak hesaplanır. Gerçekte İHA bunu komşularından öğrenmek zorundadır. Bunu sınamak için bir yayılma protokolü eklendi: GS her periyotta bir zaman damgası yayınlar, her İHA durum mesajıyla komşusuna en yeni damgayı iletir (periyot başına bir sekme), her alış belirli olasılıkla kaybolur; damga geçerlilik süresinden eskiyse İHA kendini bağlantısız sayar. Damganın ek bayt maliyeti trafiğe eklenmemiştir."))
PV = [("hazir", "Hazır bilgi (referans)"), ("p1_k0.0_t10", "1 s periyot, kayıpsız, 10 s geçerli"), ("p1_k0.6_t10", "1 s, %60 kayıp, 10 s"),
      ("p1_k0.6_t30", "1 s, %60 kayıp, 30 s"), ("p5_k0.0_t10", "5 s, kayıpsız, 10 s"), ("p5_k0.6_t10", "5 s, %60 kayıp, 10 s"),
      ("p5_k0.0_t30", "5 s, kayıpsız, 30 s"), ("p5_k0.6_t30", "5 s, %60 kayıp, 30 s")]
S.append(cmp_table(K, "proto", SENS, PV, "hazir", "delivery_ratio", 3, "Bilginin kaynağı", cap="Bağlantı bilgisi protokolle yayıldığında teslim oranı. + / −: hazır bilgiye göre anlamlı yüksek / düşük (30 tohum, orta kanal)."))
S.append(cmp_table(K, "proto", SENS, PV, "hazir", "mean_latency_s", 0, "Bilginin kaynağı", cap="Aynı koşularda ortalama gecikme (s). + / −: hazır bilgiye göre anlamlı kısa / uzun."))
S.append(p(f"<b>Sonuç:</b> bilgi saniyede bir yayılır ve 10 s geçerli sayılırsa, %60 kayıpta bile teslim oranı korunur (30 İHA: {m3(K,'proto','U30','p1_k0.6_t10')}, referans {m3(K,'proto','U30','hazir')}); gecikme çoğu senaryoda değişmez, 30 İHA'da {m3(K,'proto','U30','hazir','mean_latency_s',0)} s'den {m3(K,'proto','U30','p1_k0.6_t10','mean_latency_s',0)} s'ye uzar. Periyot 5 s'ye çıkarsa birkaç sekme öteden gelen damga 10 s dolmadan yetişemez; 30 İHA'da teslim {m3(K,'proto','U30','p5_k0.0_t10')}'e düşer. Geçerlilik süresini 30 s'ye uzatmak büyük sürüyü kısmen düzeltir ama zincirde gecikmeyi {m3(K,'proto','chain_hetero','hazir','mean_latency_s',0)} s'den {m3(K,'proto','chain_hetero','p5_k0.0_t30','mean_latency_s',0)} s'ye çıkarır, çünkü eskimiş 'yol var' bilgisi İHA'yı bekletir. Gereksinim: durum mesajı yaklaşık 1 s periyotlu olmalıdır."))

# ---------------------------------------------------------------- 4
S.append(h2("4. Deneylerde kullanılan yöntem ve algoritmalar"))
S.append(h3("4.1 Yönlendirme yöntemleri"))
S.append(table(["Yöntem", "Sonraki adımı nasıl seçer", "Yol keşfi", "Yol yoksa", "Baktığı bilgi", "Kopya", "Kaynak / sadakat"], METHODS, cap="Karşılaştırılan yönlendirme yöntemleri."))
S.append(h3("4.2 EİAK'ın diğerlerinden farkı"))
S.append(table(["Karşılaştırılan", "Fark"], DIFF, cap="EİAK ile diğer yöntemler arasındaki işleyiş farkları."))
S.append(h3("4.3 Yönlendirme dışındaki mekanizmalar"))
S.append(table(["Mekanizma", "Ne yapar", "Hedeflediği sorun"], OTHER, cap="Sistemde kullanılan, yönlendirme seçimi dışındaki mekanizmalar."))
S.append(h3("4.4 Literatürde 'yol varsa / yoksa' kararı"))
S.append(table(["Çalışma", "Ağ", "Yol varsa", "Yol yoksa", "Geçmişe göre kip seçimi"], LIT, cap="Benzer karar yapısını kullanan çalışmalar."))
S.append(box("<b>Özgünlük ve katkı.</b> EİAK'ın parçaları literatürde vardır: pil, ilerleme ve tamponla komşu seçimi LECAR ve AO-AOMDV'de; yol yoksa saklamak veya taşımak Route or Carry ve SF-BATMAN'da; bağlantı geçmişine göre karar CAR ve CoMANDR'da görülür. 300 s'lik ikili kuralın aynısı okunan çalışmalarda görülmedi, ancak küçük bir varyanttır. <b>EİAK özgün yöntem iddiası taşımaz.</b> Çalışmanın katkısı, arama-kurtarma FANET'i koşullarında hangi mekanizmanın hangi durumda işe yaradığını aynı düzenekte ölçmektir."))
S.append(h3("4.5 Uyarlamalarda korunan ve sadeleştirilen varsayımlar"))
S.append(p("Bütün yöntemler aynı dünyayı, menzili, bağ hızını, tampon boyutunu, kanalı ve komşu durum mesajını kullanır; durum mesajının baytı hiçbirinin trafiğine yazılmaz."))
S.append(table(["Yöntem", "Korunan", "Sadeleştirilen veya varsayılan", "Sabit parametre"], [
    ["AODV", "İsteğe bağlı keşif, en az sekme, yayın maliyeti", "Keşif anlık; sıra numarası ve hata mesajı yok", "Yol ömrü 10 s; başarısız keşiften sonra 5 s bekleme; istek 40 B"],
    ["OLSR", "Sürekli topoloji yayını, en kısa yol", "Çok noktalı aktarıcı seçimi yok: her İHA her mesajı yeniden yayar (trafiği olduğundan yüksek gösterir)", "Periyot 5 s; mesaj 60 B"],
    ["GPSR", "Açgözlü ve çevre modu", "Kusursuz konum bilgisi", "–"],
    ["Epidemic, Spray-and-Wait", "Kopya yayma ve ikiye bölme", "Özet ve silme mesajları bedelsiz (bu yöntemler lehine)", "4 kopya (Spray-and-Wait)"],
    ["GeoSaW-esinli", "Planlı rotaya göre taşıyıcı seçimi", "Tek kopya; hedef sabit GS", "Eşik 30 s"],
    ["LECAR-esinli A, B", "Uzaklık-tampon maliyeti, emanetçi, bekleme", "Makaledeki denklem bozuk okunduğundan iki yorum; sekme sınırı İHA sayısı", "Bekleme yaklaşık 31 s"],
    ["AO-AOMDV-esinli", "Dört ölçütlü komşu puanı, keşif maliyeti", "Çok yollu yapı yok; ağırlıklar varsayım", "Ağırlıklar 0,25; yol ömrü 10 s"],
    ["MOPSO, ABC", "Algoritmanın arama adımları, keşif maliyeti", "Çok amaç tek maliyete indirgendi", "20 parçacık, 25 yineleme; 20 kaynak, 12 çevrim"]],
    cap="Literatür yöntemlerinin uyarlanmasında korunan ve sadeleştirilen noktalar."))
S.append(p("EİAK'ın ağırlıkları ve penceresi ayarlandığı için karşılaştırma yöntemlerinin ana parametreleri de ayar tohumlarında tarandı:"))
TUNE = [("LECAR-A|0.001", "LECAR-A, bekleme 125 s"), ("LECAR-A|0.004", "LECAR-A, 31 s (kullanılan)"), ("LECAR-A|0.0125", "LECAR-A, 10 s"), ("LECAR-A|0.125", "LECAR-A, 1 s"),
        ("AODV|3", "AODV, yol ömrü 3 s"), ("AODV|10", "AODV, 10 s (kullanılan)"), ("AODV|30", "AODV, 30 s"),
        ("Melez+GB|3", "Melez+GB, 3 s"), ("Melez+GB|10", "Melez+GB, 10 s (kullanılan)"), ("Melez+GB|30", "Melez+GB, 30 s"),
        ("AO-AOMDV|3", "AO-AOMDV, 3 s"), ("AO-AOMDV|10", "AO-AOMDV, 10 s (kullanılan)"), ("AO-AOMDV|30", "AO-AOMDV, 30 s"),
        ("EIAK|120", "EİAK, pencere 120 s"), ("EIAK|300", "EİAK, 300 s (kullanılan)"), ("EIAK|900", "EİAK, 900 s")]
S.append(table(["Ayar"] + [l for _, l in FOUR], [[n] + [f"{dl(K,'ayar',s,v)} / {mean(K,'ayar',s,v,'total_kb'):.0f}" for s, _ in FOUR] for v, n in TUNE],
               cap="Ayar taraması (1000–1029 tohumları, orta kanal). Her hücre: teslim oranı / gecikme (s) / toplam trafik (KB)."))
AD = []
for s, lab in SC:
    e = T[(T.scenario == s) & (T.variant == ME)].set_index("seed").delivery_ratio
    a3 = KB[(KB.exp == "aodv3") & (KB.scenario == s)].set_index("seed").delivery_ratio
    r = compare(a3.sort_index(), e.sort_index())
    AD.append([lab, g("AODV", s), num(a3.mean(), 3), g(ME, s), "evet" if (not pd.isna(r[2]) and r[2] < 0.05 and r[1] > 0) else "hayır"])
S.append(table(["Senaryo", "AODV, 10 s", "AODV, 3 s", "EİAK", "EİAK, AODV 3 s'den anlamlı yüksek mi"], AD,
               cap="AODV'nin taramada daha iyi çıkan ayarıyla nihai tohumlarda (4000–4029) teslim oranı."))
S.append(p("AODV, 3 s yol ömrüyle büyük sürüde ana karşılaştırmadaki 10 s ayarından daha yüksek teslim verir. Bu ayarda fark daralır, ancak EİAK'ın 12, 20 ve 30 İHA'daki teslim üstünlüğü bu ayarda da sürer ve AODV'nin trafiği daha da artar. Melez ve AO-AOMDV'de yol ömrünün etkisi küçüktür; LECAR-esinli A'da 10 s bekleme gecikmeyi kısaltır, trafiği artırır."))

# ---------------------------------------------------------------- 5
S.append(h2("5. Bütün yöntemlerin aynı koşulda karşılaştırılması"))
S.append(p("Aşağıdaki tablolar aynı simülatörde, aynı dünyada, aynı 30 tohumda (4000–4029) ve orta kanalda elde edildi. <span class='win'>Yeşil +</span>: EİAK satırdaki yöntemden anlamlı üstün. <span class='lose'>Kırmızı −</span>: EİAK anlamlı geride. Renksiz: anlamlı fark yok. MOPSO ve ABC hesap maliyeti nedeniyle yalnız 6 İHA'da koşuldu (–)."))
S.append(h3("5.1 Teslim oranı") + matrix("delivery_ratio", 3, "Teslim oranı (yüksek olan üstün). İşaretler EİAK'ın o yönteme göre durumudur."))
S.append(h3("5.2 Ortalama gecikme") + matrix("mean_latency_s", 0, "Ulaşan paketlerin ortalama gecikmesi, s (düşük olan üstün). İşaretler EİAK'a göredir."))
S.append(h3("5.3 Toplam trafik") + matrix("total_kb", 0, "Veri ve kontrol trafiği toplamı, KB; komşu durum mesajı hariç (düşük olan üstün). İşaretler EİAK'a göredir."))
S.append(h3("5.4 Ulaşan afetzede oranı") + matrix("found_victims", 3, "En az bir raporu GS'ye ulaşan afetzedelerin oranı (yüksek olan üstün). İşaretler EİAK'a göredir."))
S.append(h3("5.5 Sayım") + scoreboard())
S.append("__BULGU__")

# ---------------------------------------------------------------- 6
S.append(h2("6. EİAK bileşenlerinin katkısı"))
S.append(h3("6.1 Her parça tek tek çıkarıldığında"))
ABS = [("mesh_hetero", "Örgü"), ("chain_hetero", "Zincir"), ("mesh_40", "40 afetz."), ("U12", "12 İHA"), ("U20w", "20 İHA"), ("U30", "30 İHA"), ("mesh_40_dusuk", "40 afetz., düşük pil"), ("U20w_dusuk", "20 İHA, düşük pil")]
ABV = [("tam", "<b>EİAK (tam)</b>"), ("geribasincsiz", "Geri basınç yok"), ("kapisiz", "Bağlantı kapısı yok (hep ilet)"), ("kapi_hep", "300 s kuralı yok (yol yoksa hep bekle)"),
       ("eskiyiatmasiz", "Eskiyi atma yok"), ("pilsiz", "Pil terimi yok"), ("yalniz_ilerleme", "Puan yalnız ilerleme"), ("LECAR-A", "LECAR-esinli A")]
S.append(cmp_table(K, "bilesen", ABS, ABV, "tam", "delivery_ratio", 3, "Sürüm", cap="Parça çıkarma deneyi: teslim oranı. + / −: tam EİAK'tan anlamlı yüksek / düşük. '−' çıkarılan parçanın yararlı olduğunu gösterir. Düşük pil: %20–60."))
S.append(cmp_table(K, "bilesen", ABS, ABV, "tam", "mean_latency_s", 0, "Sürüm", cap="Aynı deneyde gecikme (s). + / −: tam EİAK'tan anlamlı kısa / uzun."))
S.append(h3("6.2 Dört sorunun yanıtı"))
S.append(table(["Soru", "Bulgu", "Hüküm"], [
    ["Beklemek mi taşımak mı?", f"Kapı kaldırılırsa örgüde gecikme {m3(K,'bilesen','mesh_hetero','tam','mean_latency_s',0)} → {m3(K,'bilesen','mesh_hetero','kapisiz','mean_latency_s',0)} s. Hep beklenirse zincirde {m3(K,'bilesen','chain_hetero','tam','mean_latency_s',0)} → {m3(K,'bilesen','chain_hetero','kapi_hep','mean_latency_s',0)} s. Ancak zincirde kapısız sürüm ({m3(K,'bilesen','chain_hetero','kapisiz','mean_latency_s',0)} s) tam EİAK'tan da hızlıdır. Pencere 120 s'de örgü, 900 s'de zincir zarar görür.", "Desteklendi; 300 s bir uzlaşmadır, her topolojide en iyi değildir"],
    ["Geri basınç taşmayı önler mi?", f"Çıkarılınca teslim 30 İHA'da {m3(K,'bilesen','U30','tam')} → {m3(K,'bilesen','U30','geribasincsiz')}, 20 İHA'da {m3(K,'bilesen','U20w','tam')} → {m3(K,'bilesen','U20w','geribasincsiz')}, 12 İHA'da {m3(K,'bilesen','U12','tam')} → {m3(K,'bilesen','U12','geribasincsiz')}. 6 İHA'lı örgüde etkisi yoktur.", "Desteklendi; etkisi sürü büyüdükçe artar"],
    ["Pil terimi yararlı mı?", f"Orta kanalda hiçbir senaryoda anlamlı teslim kazancı yoktur. 30 İHA'da pil terimi çıkarılınca teslim {m3(K,'bilesen','U30','tam')} → {m3(K,'bilesen','U30','pilsiz')}, gecikme {m3(K,'bilesen','U30','tam','mean_latency_s',0)} → {m3(K,'bilesen','U30','pilsiz','mean_latency_s',0)} s. Düşük pil senaryolarında da kazanç görülmedi. Doygun kanalda ise küçük bir teslim yararı vardır (6.3).", "Orta kanalda desteklenmedi; aşırı yükte küçük yarar"],
    ["Ek bilgisi olmayan yöntem?", "LECAR-esinli A aynı teslimi daha az trafikle verir; gecikmede 12 ve 20 İHA'da daha kısa, eşit pilli örgüde daha uzundur.", "EİAK'ın ek bilgileri bu senaryolarda üstünlük sağlamıyor"]], cap="Bölüm 3.1'deki sorulara deney yanıtları."))
S.append(h3("6.3 Puandaki pil teriminin etkisi"))
S.append(p("Pil teriminin etkisini ayırmak için pil terimsiz sürüm (0,75 ilerleme + 0,25 boş tampon), ayrı bir tohum kümesinde (6000–6029) tam EİAK ile karşılaştırıldı."))
PR = []
for e, kosul, scens in [("orta", "Orta kanal", [("mesh_hetero", "Örgü"), ("mesh_homog", "Örgü, eşit pil"), ("chain_hetero", "Zincir"), ("mesh_40", "40 afetzede"), ("U12", "12 İHA"), ("U20w", "20 İHA"), ("U30", "30 İHA"), ("mesh_40_dusuk", "40 afetzede, düşük pil"), ("U20w_dusuk", "20 İHA, düşük pil")]),
                       ("doygun", "Doygun kanal", FOUR), ("ariza", "Rastgele arıza", [("mesh_hetero", "Örgü"), ("chain_hetero", "Zincir"), ("U20w", "20 İHA")])]:
    MM = {}
    for m in ["delivery_ratio", "mean_latency_s"]:
        res = [compare(piv(KD, e, s, m)["tam"], piv(KD, e, s, m)["pilsiz"]) for s, _ in scens]
        q = np.asarray(holm(pd.Series([1.0 if pd.isna(x[2]) else x[2] for x in res])))
        MM[m] = [0 if (qq >= 0.05 or x[1] == 0) else (1 if (x[1] > 0) == (m == "delivery_ratio") else -1) for x, qq in zip(res, q)]
    for i, (s, lab) in enumerate(scens):
        PR.append([kosul, lab, m3(KD, e, s, "tam"), cell(m3(KD, e, s, "pilsiz"), MM["delivery_ratio"][i]),
                   m3(KD, e, s, "tam", "mean_latency_s", 0), cell(m3(KD, e, s, "pilsiz", "mean_latency_s", 0), MM["mean_latency_s"][i])])
S.append(table(["Koşul", "Senaryo", "Teslim, tam", "Teslim, pil terimsiz", "Gecikme, tam (s)", "Gecikme, pil terimsiz (s)"], PR,
               cap="Tam EİAK ile pil terimsiz sürüm (6000–6029 tohumları). + / −: tam EİAK'tan anlamlı üstün / geride (Holm düzeltmesi koşul içinde senaryolar arasında)."))
S.append(p(f"<b>Etki kanal yüküne bağlıdır.</b> Orta kanalda ve rastgele arızada pil terimsiz sürüm hiçbir senaryoda geride değildir; büyük sürüde gecikmeyi kısaltır, 30 İHA'da teslimi {m3(KD,'orta','U30','tam')}'den {m3(KD,'orta','U30','pilsiz')}'e çıkarır. Doygun kanalda ise 12 İHA'da {m3(KD,'doygun','U12','tam')} → {m3(KD,'doygun','U12','pilsiz')}, 20 İHA'da {m3(KD,'doygun','U20w','tam')} → {m3(KD,'doygun','U20w','pilsiz')} teslime düşer. Yani pil teriminin orta kanalda gecikme maliyeti, aşırı yükte küçük bir teslim yararı vardır; terim bu yüzden EİAK'ta tutulmaktadır. Olası neden (sınanmadı): pil puanı yükü yalnız en çok ilerleten komşuda toplamayıp dağıtıyor olabilir."))
S.append(p(f"Aynı koşular ana bulguları bu tohum kümesinde de yineler: 30 İHA'da EİAK {m3(KD,'orta','U30','tam')}, AODV {m3(KD,'orta','U30','AODV')} teslim eder; LECAR-esinli A aynı teslimi daha az trafikle verir; doygun zincirde EİAK ({m3(KD,'doygun','chain_hetero','tam')}) AODV'nin ({m3(KD,'doygun','chain_hetero','AODV')}) gerisindedir."))

# ---------------------------------------------------------------- 7
S.append(h2("7. Ağ darboğazları ve çözümleri"))
S.append(p("Aksi belirtilmedikçe bu bölümdeki deneyler güncel EİAK kuralı ve orta kanalla, 4000–4029 tohumlarında koşulmuştur."))
S.append(h3("7.1 Yanlış alarm seli"))
FS = [("mesh_hetero", "Örgü"), ("chain_hetero", "Zincir"), ("mesh_40", "40 afetz.")]
FV = [("yok_1", "Filtre yok"), ("teyit_1", "Yalnız teyit (2/3 kare)"), ("tekil_1", "Yalnız tekilleştirme"), ("var_1", "Teyit + tekilleştirme")]
S.append(table(["Filtre"] + [f"{l}: paket / teslim" for _, l in FS],
               [[n] + [f"{mean(K,'filtre',s,v,'packets_created'):.0f} / {m3(K,'filtre',s,v)}" for s, _ in FS] for v, n in FV],
               cap="Süzme adımlarının üretilen paket sayısına ve teslim oranına etkisi (saniyede bir kare)."))
S.append(p("Filtresiz durumda kare başına yaklaşık 0,43 yanlış alarm binlerce paket üretir, tamponlar taşar. Teyit ve tekilleştirmenin ikisi birlikte gereklidir; tek başlarına yetmezler."))
FA = [("yok", "Filtre yok"), ("var", "Filtre var (temel varsayım)"), ("konum10", "Konum hatası 10 m"), ("sabit", "Yanlış alarmların hepsi sabit nesneden"),
      ("tekrar", "Alarm 0,5 olasılıkla sonraki karede tekrarlar"), ("ucu", "Son üç zorluk birlikte"), ("ucu2", "Üçü birlikte + alarm oranı 2 kat"), ("yok_az", "Filtre yok, alarm oranı onda bir")]
S.append(table(["Durum (örgü)", "Üretilen paket", "Taşan paket", "Ulaşan afetzede", "Teslim"],
               [[n, f"{mean(KC,'fa','mesh_hetero',v,'packets_created'):.0f}", f"{mean(KC,'fa','mesh_hetero',v,'buffer_drops'):.0f}", m3(KC,'fa','mesh_hetero',v,'found_victims',2), m3(KC,'fa','mesh_hetero',v,'delivery_ratio',2)] for v, n in FA],
               cap="Filtre sonucunun iyimser varsayımlara duyarlılığı."))
S.append("__ZORFA__")
S.append(h3("7.2 Algılama hızı ile ağ yükü arasındaki bağ"))
FR = []
for n in (1, 2, 5, 10):
    for fl, lab in [("yok", "yok"), ("var", "var")]:
        FR.append([f"{n} s'de bir", lab] + [f"{mean(K,'filtre',s,f'{fl}_{n}','detected_victims'):.2f} / {mean(K,'filtre',s,f'{fl}_{n}','delivery_ratio'):.2f}".replace('.', ',') for s, _ in FS])
S.append(table(["Tam görüntü işleme aralığı", "Filtre"] + [f"{l}: tespit / teslim" for _, l in FS], FR,
               cap="Kartın tam görüntüyü işleme aralığına göre tespit edilen afetzede oranı ve teslim oranı. Filtreli durumda teyit, son 3 işlenen karenin 2'sidir."))
S.append(p("4000×3000 görüntüyü 640'lık parçalarla taramak yaklaşık 48 çıkarım geçişi ister; gömülü kartın tam görüntü başına süresi ölçülmemiştir. Tablo bu bilinmeyenin sonucunu gösterir. Kart yavaşladıkça yanlış alarm seli kendiliğinden küçülür, fakat afetzede kamera altında kısa süre kaldığından (yaklaşık 15 s) üç karelik teyit şartı sağlanamaz ve tespit düşer. Teyit kuralı 5 s ve daha seyrek işlemede yeniden tasarlanmalıdır. Algılama hızı ölçülmeden filtrenin gerçek sistemdeki kazancı sayıyla savunulamaz."))
S.append(h3("7.3 Merkezi video ile kartta tespit"))
CV = [("kartta", "Kartta tespit, koordinat gönderimi"), ("merkezi_tamponlu", "Merkezi, tamponlu video 0,25 Mbit/s"), ("merkezi", "Merkezi, canlı 1,5 Mbit/s"),
      ("merkezi_sikistirilmis", "Merkezi, sıkıştırılmış 0,25 Mbit/s"), ("merkezi_hizli_bag", "Merkezi, 6 Mbit/s bağ")]
S.append(table(["Yapı (örgü)", "Ulaşan afetzede", "Bir İHA arızalanınca"], [[n, m3(K,'merkez','mesh_hetero',v,'found_victims',2), m3(K,'merkez','mesh_hetero',v+'|ariza','found_victims',2)] for v, n in CV],
               cap="Görüntüyü merkeze akıtan yapılar ile kartta tespit (30 tohum; kanal soyutlaması video akışına uygulanmaz)."))
S.append(p("Merkezi yapıların hiçbiri kartta tespite yaklaşamaz. Bu bölümde kanal soyutlaması kapalıdır; paylaşımlı kanal eklenmesi video akışı için koşulları daha da zorlaştıracağından sıralamanın değişmesi beklenmez, ancak bu sınanmamıştır."))
S.append(h3("7.4 Düşen İHA'da veri kaybı"))
RV = [("hicbiri", "Hiçbiri"), ("rtb", "Yalnız eve dönüş"), ("tampon", "Yalnız tampon"), ("rtb+tampon", "Eve dönüş + tampon")]
S.append(table(["Önlem", "Rastgele arıza", "Örgü: düşen İHA / ulaşan afetzede / teslim", "Zincir: düşen İHA / ulaşan afetzede / teslim"],
               [[n, "yok" if h == "0" else "var"] + [f"{m3(K,'rtb',s,f'{v}|{h}','crashes',1)} / {m3(K,'rtb',s,f'{v}|{h}','found_victims',2)} / {m3(K,'rtb',s,f'{v}|{h}','delivery_ratio',2)}" for s in ["mesh_hetero", "chain_hetero"]] for h in ["0", "0.0001"] for v, n in RV],
               cap="Eve dönüş ve tamponun etkisi. Rastgele arıza: saniyede İHA başına 0,0001 olasılık."))
S.append(p("Eve dönüş pil tükenmesinden kaynaklanan düşmeleri ortadan kaldırır; tamponla birlikte ulaşan afetzede oranı yaklaşık 0,1'den 0,98–1,00'a çıkar. Rastgele arızada kayıp sürer."))
S.append(h3("7.5 Dedektörün havadan görüntüde çalışmaması"))
S.append(fig("c6", "Dedektörün AP50 değeri: yer düzeyi ön eğitim, HERIDAL ince ayarı ve döşemeli (parçalı) çıkarım karşılaştırması.", 80))
S.append(p("Kişi ağ girişinde çok küçük kalıyor (medyan yükseklik INRIA'da 280 px, HERIDAL kesitlerinde 59 px). HERIDAL ince ayarı ve döşeme birlikte AP50'yi 0,03'ten 0,815'e çıkarıyor (3 tohum). INRIA/E-FPDS ön eğitiminin havada yardımı görülmedi."))

# ---------------------------------------------------------------- 8
S.append(h2("8. Dayanıklılık ve ek deneyler"))
S.append(h3("8.1 Doygun kanal"))
DV = [("EIAK", "<b>EİAK</b>"), ("AODV", "AODV"), ("OLSR", "OLSR"), ("Melez+GB", "Melez + geri basınç"), ("LECAR-A", "LECAR-esinli A"), ("AO-AOMDV", "AO-AOMDV-esinli"), ("GPSR", "GPSR")]
S.append(cmp_table(K, "doygun", FOUR, DV, "EIAK", "delivery_ratio", 3, "Yöntem", cap="Doygun kanalda teslim oranı (paket 7 denemeden sonra düşer). + / −: satırdaki yöntem EİAK'tan anlamlı yüksek / düşük."))
S.append(cmp_table(K, "doygun", FOUR, DV, "EIAK", "mean_latency_s", 0, "Yöntem", cap="Doygun kanalda gecikme (s). + / −: satırdaki yöntem EİAK'tan anlamlı kısa / uzun."))
S.append(p(f"<b>EİAK'ın en zayıf olduğu koşul budur.</b> Zincirde yol tabanlı yöntemler {m3(K,'doygun','chain_hetero','AODV')} teslim ederken EİAK {m3(K,'doygun','chain_hetero','EIAK')}'de kalır. Neden ayrıca sınandı: EİAK yol yokken paketi ileri verdiğinde zayıf bağlarda yeniden deneme sınırı dolar ve paket düşer (koşu başına {mean(KB,'doygun_tani','chain_hetero','EIAK','chan_drops'):.0f} düşme). Yol yoksa hep bekleyen sürüm düşmeyi {mean(KB,'doygun_tani','chain_hetero','kapi_hep','chan_drops'):.0f}'e indirir ve {m3(KB,'doygun_tani','chain_hetero','kapi_hep')} teslim eder; bedeli gecikmedir ({m3(KB,'doygun_tani','chain_hetero','kapi_hep','mean_latency_s',0)} s). 12 ve 20 İHA'lı örgüde ise EİAK ve LECAR-esinli A en yüksek teslimi verir."))
S.append(h3("8.2 Kanal şiddeti"))
CHS = [("chain_hetero", "Zincir"), ("mesh_40", "40 afetz."), ("U12", "12 İHA")]
S.append(table(["Yöntem"] + [f"{l}: hafif / orta / ağır" for _, l in CHS],
               [[n] + [" / ".join(m3(KC,'kanal',s,f'{v}|{ch}','delivery_ratio',2) for ch in ["hafif", "orta", "agir"]) for s, _ in CHS] for v, n in [("EIAK", "<b>EİAK</b>"), ("AODV", "AODV"), ("Melez+GB", "Melez + geri basınç"), ("LECAR-A", "LECAR-esinli A")]],
               cap="Kanal varsayımı hafifletilip ağırlaştırıldığında teslim oranı."))
S.append("__KANAL__")
S.append(h3("8.3 Konum hatası"))
S.append(table(["Konum hatası (m)", "Örgü, filtreli: afetzede / teslim", "Zincir, filtreli: afetzede / teslim", "Örgü, filtresiz: teslim", "Zincir, filtresiz: teslim"],
               [[str(sg), f"{m3(KC,'gps','mesh_hetero',f'{sg}|filtre','found_victims',2)} / {m3(KC,'gps','mesh_hetero',f'{sg}|filtre','delivery_ratio',2)}",
                 f"{m3(KC,'gps','chain_hetero',f'{sg}|filtre','found_victims',2)} / {m3(KC,'gps','chain_hetero',f'{sg}|filtre','delivery_ratio',2)}",
                 m3(KC,'gps','mesh_hetero',f'{sg}|ham','delivery_ratio',2), m3(KC,'gps','chain_hetero',f'{sg}|ham','delivery_ratio',2)] for sg in [0, 5, 10, 15, 25]],
               cap="Tespit konumundaki hatanın (standart sapma) etkisi."))
S.append("__GPS__")
S.append(h3("8.4 Enerji ve sinyal arama"))
WM = [("none", "Arama yok"), ("1s", "1 s'de bir (kullanılan)"), ("5hz", "Saniyede 5 kez"), ("adaptive", "Uyarlamalı (30 s veya 5 s)")]
S.append(table(["Kopuk İHA'nın yoklama biçimi", "Örgü: gecikme (s) / telsiz enerjisi (Wh)", "Zincir: gecikme (s) / telsiz enerjisi (Wh)"],
               [[n] + [f"{m3(K,'arama',s,v,'mean_latency_s',0)} / {m3(K,'arama',s,v,'rf_energy_wh',3)}" for s in ["mesh_hetero", "chain_hetero"]] for v, n in WM],
               cap="Sinyal arama sıklığının gecikme ve telsiz enerjisine etkisi."))
S.append(p(f"Toplam enerjiyi uçuş itkisi belirler (koşu başına yaklaşık {mean(K,'arama','mesh_hetero','1s','total_energy_wh'):.0f} Wh). Uyarlamalı arama telsiz enerjisini yaklaşık %{100*(1-mean(K,'arama','mesh_hetero','adaptive','rf_energy_wh')/mean(K,'arama','mesh_hetero','1s','rf_energy_wh')):.0f} azaltır, ama bu toplamın binde birinden azdır. Enerji tasarrufu veya ağ ömrü uzaması iddia edilemez."))
# ---------------------------------------------------------------- 9, 10
S.append(h2("9. Olumsuz sonuçlar"))
S.append(table(["Ne", "Gözlem", "Teknik neden"], [
    ["Filtresiz çalışma", "Binlerce paket taşar", "Her yanlış alarm bir paket"],
    ["EİAK, doygun kanal, zincir", f"Teslim {m3(K,'doygun','chain_hetero','EIAK')} (AODV {m3(K,'doygun','chain_hetero','AODV')})", "Yol yokken ileri verilen paket yeniden deneme sınırında düşüyor"],
    ["Puandaki pil terimi", "Orta kanalda büyük sürüde gecikmeyi uzatıyor; doygun kanalda küçük yarar", "Nedeni sınanmadı"],
    ["Yol tabanlı yöntemler, zincir (orta kanal)", "Gecikme 700 s üstü", "Çoğu anda tam yol yok; paket İHA inene kadar bekliyor"],
    ["ABC ve MOPSO", "AODV'den üstün değil", "Küçük ağda en kısa yol zaten en iyiye yakın; hesap maliyeti yüzlerce kat"],
    ["INRIA/E-FPDS ön eğitimi", "Havada katkı yok", "Ölçek ve görünüm farkı (nedensel olarak sınanmadı)"],
    ["Sıfır veri kaybı", "Sağlanamadı", "Düşen İHA'nın tamponu ve dolu tampon kayıpları"]], cap="Olumsuz sonuç veren durumlar."))

S.append(h2("10. Neleri savunabiliriz, neleri savunamayız", page=False))
S.append("__IDDIA__")
S.append(h3("Sınırlılıklar ve açık işler"))
S.append(ul(
    "NS-3 / IEEE 802.11 doğrulaması yoktur. Kanal soyutlaması sıralamaları destekler, mutlak değerleri değil.",
    "Hareket iki boyutludur, hedefler sabittir, ağ karşılaştırmalarında en çok 30 İHA vardır.",
    "Gömülü kartta tam görüntü işleme süresi ölçülmemiştir; yanlış alarm sonuçları buna bağlıdır.",
    "Gerçek ardışık video yoktur: yanlış alarmların kareler arası davranışı yalnız duyarlılık taramasıyla ele alındı.",
    "Bağlantı bilgisi protokolü simülatörde sınandı; gerçek protokol yığınında uygulanmadı.",
    "Literatürden güçlü bir <i>bütün sistemle</i> (filtre + yönlendirme) karşılaştırma yapılmadı; literatür taraması sistematik değildir.",
    "Dedektör 3 tohumla ölçüldü.",
    "Açık işler: pil ağırlığını kanal yüküne göre ayarlamayı sınamak; doygun kanalda bağlantı kapısını kanal yüküne göre değiştirmek; kartta hız ölçümü; NS-3 doğrulaması."))

# ------------------------------------------------------------------ özet, bulgu, iddia (sayılar tablolardan)
exec((Path(__file__).parent / "report_text.py").read_text(encoding="utf-8"))
body = "".join(S)
for k, v in [("__OZET__", OZET), ("__BULGU__", BULGU), ("__IDDIA__", IDDIA), ("__ZORFA__", ZORFA), ("__KANAL__", KANAL), ("__GPS__", GPS)]:
    body = body.replace(k, v)

(FIG / "report_body.html").write_text(body, encoding="utf-8")
import html2docx
html2docx.build(body, OUT, FIG)
print(OUT, OUT.stat().st_size, "bayt")
