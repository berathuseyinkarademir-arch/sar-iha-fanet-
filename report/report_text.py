OZET_EIAK = box("<b>EİAK nedir?</b> EİAK, literatürde bilinen mekanizmaları tek bir komşu seçim kuralında birleştirir: pil, ilerleme ve tampona göre puanlama, geri basınç, eski paketi atma, yol yoksa sakla veya taşı ve bağlantı geçmişine göre kip seçimi. Diğer protokolleri (AODV, LECAR vb.) içinde çalıştırmaz; onlardaki fikirleri kullanır. Parçaların hiçbiri tek tek yeni değildir ve her biri aynı ölçüde işe yaramamıştır: sonucu belirleyen geri basınç ve bağlantı kapısıdır; pil teriminin etkisi kanal yüküne bağlıdır ve küçüktür. Çalışmanın katkısı, hangi mekanizmanın hangi koşulda işe yaradığını arama-kurtarma FANET'inde aynı düzenekte ölçmektir.")

OZET = OZET_EIAK + h3("Yönlendirme (bütün yöntemler aynı koşulda, 30 tohum, orta kanal)") + ul(
    f"<b>EİAK yedi senaryonun hepsinde paketlerin en az {g(ME, 'U30')} oranını teslim eder.</b> Orta kanalda hiçbir yöntem teslim oranında EİAK'tan anlamlı yüksek değildir.",
    f"<b>AODV'ye göre:</b> 12, 20 ve 30 İHA'da teslim daha yüksektir (EİAK / AODV: {g(ME, 'U12')} / {g('AODV', 'U12')}; {g(ME, 'U20w')} / {g('AODV', 'U20w')}; {g(ME, 'U30')} / {g('AODV', 'U30')}). Trafik yedi senaryonun hepsinde daha azdır (30 İHA: {g(ME, 'U30', 'total_kb', 0)} / {g('AODV', 'U30', 'total_kb', 0)} KB). Zincirde gecikme {g(ME, 'chain_hetero', 'mean_latency_s', 0)} s, AODV'de {g('AODV', 'chain_hetero', 'mean_latency_s', 0)} s. AODV daha iyi ayarıyla (yol ömrü 3 s) farkı daraltır, ancak büyük sürüde teslimi yine daha düşüktür (Bölüm 4.5).",
    f"<b>EİAK en iyi yöntem değildir.</b> LECAR-esinli (A okunuşu) aynı teslimi yedi senaryonun hepsinde daha az trafikle verir (30 İHA: {g('LECAR-A', 'U30', 'total_kb', 0)} / {g(ME, 'U30', 'total_kb', 0)} KB).",
    f"<b>Hız isteniyorsa</b> paketi hemen taşıyan yöntemler öndedir: zincirde Melez + geri basınç {g('Melez+GB', 'chain_hetero', 'mean_latency_s', 0)} s, EİAK {g(ME, 'chain_hetero', 'mean_latency_s', 0)} s; buna karşılık büyük sürüde çok daha fazla trafik üretir.",
    f"<b>Doygun kanalda zincirde EİAK geride kalır</b> (teslim {num(mean(K,'doygun','chain_hetero','EIAK','delivery_ratio'))}, AODV {num(mean(K,'doygun','chain_hetero','AODV','delivery_ratio'))}).",
    "<b>Bileşenler:</b> geri basınç büyük sürüde teslimi belirgin artırır; bağlantı kapısı örgüde gecikmeyi kısaltır; pil terimi orta kanalda büyük sürüde gecikmeyi uzatır, doygun kanalda teslimi biraz artırır.",
    "<b>Bağlantı bilgisi:</b> saniyede bir yayılan durum mesajıyla, %60 kayıpta bile teslim oranı korunur; 5 s periyot büyük sürüde yetmez.",
) + h3("Darboğazlar ve diğer bulgular") + ul(
    f"<b>Yanlış alarm seli (koşullu):</b> teyit ve tekilleştirme üretilen paketi yaklaşık {mean(K,'filtre','mesh_hetero','yok_1','packets_created'):.0f}'den {mean(K,'filtre','mesh_hetero','var_1','packets_created'):.0f}'e indirir, teslimi {num(mean(K,'filtre','mesh_hetero','yok_1','delivery_ratio'))}'den {num(mean(K,'filtre','mesh_hetero','var_1','delivery_ratio'))}'a çıkarır. Kazanç, kartın görüntü işleme hızına bağlıdır (Bölüm 7.2).",
    f"<b>Görüntü yerine koordinat:</b> merkezi video yapılarında ulaşan afetzede en çok {num(mean(K,'merkez','mesh_hetero','merkezi_tamponlu','found_victims'))}, kartta tespitte {num(mean(K,'merkez','mesh_hetero','kartta','found_victims'))}.",
    "<b>Eve dönüş + tampon</b> pil tükenmesine bağlı veri kaybını önler.",
    "<b>Dedektör:</b> HERIDAL ince ayarı ve döşemeli çıkarım AP50'yi 0,03'ten 0,815'e çıkarır.")

BULGU = h3("5.6 Tablolardan çıkan sonuçlar") + ul(
    "<b>Teslim:</b> EİAK, LECAR-esinli A ile yedi senaryonun hepsinde aynı düzeydedir; diğer yöntemlere karşı hiçbir senaryoda anlamlı geride değildir.",
    "<b>Yol tabanlı yöntemler</b> (AODV, OLSR, MOPSO, ABC, AO-AOMDV) zincirde 700 saniyenin üzerinde bekler, çünkü tam yol nadiren vardır. 6 İHA'da MOPSO ve ABC, AODV ile pratikte aynı sonucu verir.",
    "<b>Geri basıncı olmayan taşıyıcı yöntemler</b> (GPSR, Epidemic, Melez) büyük sürüde dolan tamponlar yüzünden paket kaybeder.",
    "<b>Trafik tek başına okunmamalıdır:</b> GPSR, Epidemic ve Spray-and-Wait daha az bayt üretir ama paketlerin bir kısmını hiç teslim etmez.",
    "<b>Gecikme tek başına okunmamalıdır:</b> yalnız ulaşan paketlerden hesaplanır; teslimi düşük bir yöntem yapay olarak hızlı görünebilir.",
    "<b>Ulaşan afetzede oranı</b> güçlü yöntemleri ayırmaz (hepsi yaklaşık 0,99), çünkü bir afetzede birçok kez görülür.")

IDDIA = table(["İfade", "Koşul"], [
    ["Koordinat iletimi, dar çok sekmeli bağda video akışından çok daha fazla afetzedeyi ulaştırır", "250 kbit/s, simülasyon"],
    ["Yanlış alarm yükü ağı tıkayabilir; teyit ve tekilleştirme bunu büyük ölçüde giderir", "Saniyede bir tam görüntü, kare başına yaklaşık 0,4 alarm"],
    ["EİAK büyük sürüde AODV'den daha çok paketi daha az trafikle teslim eder", "12–30 İHA, orta kanal soyutlaması"],
    ["Geri basınç büyük sürüde tampon kaybını azaltır", "Parça çıkarma deneyi"],
    ["Yol yokken bekle / taşı kararı gecikmeyi ve doygun kanalda teslimi belirler", "Zincir ve örgü karşılaştırması"],
    ["Bağlantı bilgisi durum mesajıyla yayılabilir", "Yaklaşık 1 s periyot; simülasyon"],
    ["Eve dönüş ve tampon veri kaybını azaltır", "Pil tükenmesine karşı; rastgele arızada kayıp sürer"]], cap="Bulguların desteklediği ifadeler ve geçerlilik koşulları.") + table(["İfade", "Neden"], [
    ["EİAK özgün bir yöntemdir", "Parçaların hepsi literatürde var"],
    ["EİAK bütün yöntemlerden üstündür", "LECAR-esinli A aynı teslimi daha az trafikle veriyor; doygun zincirde yol tabanlı yöntemler önde"],
    ["Enerji farkındalığı başarımı genel olarak artırır", "Orta kanalda artırmıyor; yalnız doygun kanalda küçük teslim yararı var"],
    ["EİAK gerçek ağda böyle çalışır", "NS-3 veya uçuş testi yok"],
    ["Enerji tasarrufu veya ağ ömrü uzaması", "Enerjiyi uçuş belirliyor"],
    ["Sıfır veri kaybı", "Dolu tampon ve düşen İHA kayıpları sürüyor"],
    ["Yanlış alarm sorunu çözüldü", "Gerçek ardışık video ve kart hızı ölçülmedi"]], cap="Bulguların desteklemediği ifadeler.")

ZORFA = warn(f"<b>Koşullu sonuç.</b> Zor varsayımlar tek tek eklendiğinde filtre büyük ölçüde işini görür (teslim {num(mean(KC,'fa','mesh_hetero','tekrar','delivery_ratio'))} ve üstü). Üçü birlikte ve alarm oranı iki katına çıktığında teslim {num(mean(KC,'fa','mesh_hetero','ucu2','delivery_ratio'))}'e düşer. Alarm oranı onda bire inerse darboğaz filtresiz bile kaybolur; yani filtrenin gerekliliği dedektörün yanlış alarm oranına bağlıdır.")

KANAL = p("Orta kanal ana varsayımdır. Hafif ve ağır ayarlarda EİAK ve LECAR-esinli A'nın teslimi neredeyse değişmez ve yöntemlerin sırası büyük ölçüde korunur. 12 İHA'da AODV'nin teslimi kanal ağırlaştıkça yükselmektedir; bunun nedeni incelenmedi. Belirgin sıralama değişikliği doygun düzeyde ortaya çıkar (8.1).")

GPS = p(f"Konum hatası, aynı nesnenin yeni bir hedef sanılmasına yol açarak paket sayısını artırır. Örgüde 25 m hatada ulaşan afetzede oranı {num(mean(KC,'gps','mesh_hetero','25|filtre','found_victims'))}'dir; zincirde 10–15 m hatada teslim {num(mean(KC,'gps','chain_hetero','10|filtre','delivery_ratio'))}'e düşer. Filtresiz durumda sonuç konum hatasından bağımsız olarak düşük teslim verir.")
