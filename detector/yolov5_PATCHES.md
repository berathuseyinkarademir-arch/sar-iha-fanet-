# YOLOv5 v7.0 üzerinde yapılan değişiklikler (yalnızca uyumluluk)
Kaynak: https://github.com/ultralytics/yolov5/archive/refs/tags/v7.0.zip (orijinal).
Ortam: PyTorch 2.6.0 + numpy 2.2.6. Algoritmik hiçbir değişiklik yoktur.

1. torch.load(..., weights_only=False): PyTorch 2.6 varsayılanı weights_only=True olduğu için v7.0 checkpoint'leri yüklenemiyordu.
   Yüklenen dosyalar yalnızca resmî v7.0 ağırlıkları ve bizim eğittiğimiz checkpoint'lerdir (güvenilir kaynak).
   - models/experimental.py (attempt_load)
   - train.py (ağırlık yükleme ve resume)
   - utils/general.py (strip_optimizer)
