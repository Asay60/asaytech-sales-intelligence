# ASAYTECH Satış İstihbaratı

B2B müşteri adaylarını kanıta dayalı önceliklendirmek ve rakip karşılaştırma kartı hazırlamak için internetsiz çalışan Python aracı ve isteğe bağlı asistan talimatı. Kullanıcı, ölçütleri ve kaynakların tarihli alıntılarını sağlar. Gizli müşteri verisi kullanmadan demo çalıştırılabilir.

**v0.2.0 | Python 3.11+ | ek kütüphane, API anahtarı veya ücret yok**

```powershell
python -X utf8 -m unittest discover -s tests -v
python -X utf8 salesintel.py demo --out demo
python -X utf8 salesintel.py analyze --input examples/synthetic.json --out demo-tr --lang tr
```

İki dil için yalnızca `demo` komutunu çalıştır. `demo/tr/battlecard.html` veya `demo/en/battlecard.html` dosyasını çevrimdışı aç. Köşeli parantez içindeki kimlikler kaynaklara gider. `analyze` tek dilde çıktı üretir. Her çalıştırmada yeni bir klasör seç.

- `leads.csv` sıralamayı, uyumu, kapsamı ve ölçüt durumlarını gösterir. `lead_id` değeri `report.json` içindeki `leads[].id` ile eşleşir. Boşlukla ayrılan `source_ids` eski kanıtları da içerir. Güncel ve eski kanıtları ölçüt bazında JSON üzerinden kontrol et.
- `actions.csv` her aday için bir iç işlem taslağı içerir. İşlem kimliği aday ve adım kodundan oluşur. Bekletme kararı eksik ölçütleri araştırmaktan önce gelir. Her dış işlem için insan onayı gerekir.
- JSON ve CSV iki dilde de aynıdır. Etiket ve alıntılar özgün dilinde kalır. UTF-8 CSV alanlarını metin olarak içe aktar. Denetim karakterleri boşluğa dönüşür, formül benzeri değerlerin başına tek tırnak eklenir. JSON özgün metni korur.

## Nasıl çalışır?

- Tarihli, kaynak kimliği olan evet/hayır iddialarını alır. Kaynak yoksa bilinmiyor, yalnız eski kaynak varsa eski, karşıt güncel kanıt varsa çelişkili.
- Ölçüt ağırlıkları toplam 100'dür. Uyum puanı evet ağırlıkları, kapsam evet/hayır ağırlıklarıdır. Olasılık ya da satış garantisi değildir.
- Zorunlu koşul açıkça karşılanmıyorsa uygun değil; tüm zorunlu koşullar evet, uyum ≥70 ve kapsam ≥80 ise insan incelemesine hazır; diğer durumda araştırma.
- Rakip karşılaştırmasında bilinmeyen iddiaya eksi puan vermez; kendi ve rakibin açıkça belgelenmiş avantajını ayrı gösterir. Genel kazanan uydurmaz.
- Dış işlem için insan onayı gerekir. Mesaj, e-posta, başvuru veya teklif gönderme özelliği yoktur.
- HTML'de kaynak metni güvenle gösterir, yapılandırılmış JSON ve giriş özeti SHA-256 değerini üretir.

Örnekler tamamıyla kurgusal: Atlas, Birch ve Cedar. [Örnek HTML](examples/demo-report.html). [Girdi sözleşmesi](docs/design.md). Gerçek kaynakların yalnızca adresi değil, iddia ile ilişkisi de insan tarafından doğrulanmalıdır; motor web'de otomatik araştırma yapmaz. Çıktıları ve özel girdi dosyalarını GitHub'a yükleme.

[Hermes/Codex için asistan talimatı](skills/asaytech-sales-intelligence/SKILL.md). Bu talimat bir yetenek dosyasıdır; ilgili çalışma ortamında kurulup test edilmesi gerekir. Motor yapay zekâ çağrısı yapmaz. İsteğe bağlı model maliyeti ayrı değerlendirilir.

Kaynak ilham: Shubham Saboo ve Awesome LLM Apps katkıcılarının [AI Sales Intelligence Agent Team](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/4e7cb56c5d241f000c744a4cbb7246666c8b5f09/advanced_ai_agents/multi_agent_apps/agent_teams/ai_sales_intelligence_agent_team) projesi. Google ADK/Gemini tabanlı orijinal mimariden bağımsız, çevrimdışı ve kanıt odaklı yeni bir uygulamadır. [Atıf](NOTICE) · [Apache-2.0 lisans](LICENSE) · [English](README.md)
