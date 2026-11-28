# Banana Pi BPI-F3 OpenWrt Otomatik Derleme (GitHub Actions + Telegram)

Bu repo, Banana Pi BPI-F3 (`spacemit/k1`) router'ınız için şifreli NTP (`chrony-nts`), donanım RTC (`i2c-tools`), `AdGuard Home` uyumu (`f2fs`, `ujail`, `ca-bundle`) ve Türkçe LuCI arayüzü içeren güncel OpenWrt `eMMC / sysupgrade` imajlarını otomatik olarak derler ve Telegram'dan bildirir.

Repoda hiçbir PPPoE bilgisi, router şifresi veya özel anahtar bulunmaz.

---

## 1. Telegram Botunu ve Chat ID'yi Hazırlama

1. Telegram'da **`@BotFather`** ile `/newbot` diyerek yeni bir bot oluşturun ve size verdiği **`BOT_TOKEN`** bilgisini kaydedin.
2. Botunuza Telegram'dan bir mesaj gönderin (ör. `Merhaba`), ardından tarayıcıda şu adresi açıp kendi **`chat.id`** numaranızı alın:
   ```text
   https://api.telegram.org/bot<BOT_TOKEN>/getUpdates
   ```
   *(Alternatif olarak `@userinfobot` üzerinden de kendi ID numaranızı öğrenebilirsiniz.)*

---

## 2. GitHub Reposu Oluşturma ve Yetkiler

1. GitHub'da yeni bir repo açın (ör. `openwrt-bpif3-builder`).
   - **Public** repo sınırsız ücretsiz Actions dakikası sunar (repoda gizli veri yoktur).
   - **Private** repo da aylık 2.000 dakika ücretsiz kota ile akıllı kontrol sayesinde rahatça yeter.
2. Repo ayarlarından (**Settings → Secrets and variables → Actions → New repository secret**) şu iki secret'ı ekleyin:
   - `TELEGRAM_BOT_TOKEN`
   - `TELEGRAM_CHAT_ID`
3. Repo ayarlarından (**Settings → Actions → General → Workflow permissions**) **"Read and write permissions"** seçeneğini açıp kaydedin (Release oluşturabilmek için gereklidir).

---

## 3. Bu Klasörü GitHub'a Yükleme

```bash
cd /var/home/akifsevinc/Projeler/openwrt-bpif3-ci
git init -b main
git add .
git commit -m "Initial BPI-F3 OpenWrt CI builder"
git remote add origin https://github.com/<KULLANICI_ADINIZ>/openwrt-bpif3-builder.git
git push -u origin main
```

---

## 4. Kullanım ve Güvenli Yükleme

* **Otomatik çalışma:** Her gece `04:00` (UTC `01:00`) saatinde `scripts/check_updates.py` yalnızca BPI-F3'ü etkileyen çekirdek/güvenlik/paket değişikliklerini ve PR `#23231` durumunu denetler. İlgili değişiklik yoksa ~15 saniyede kapanır.
* **Elle tetikleme:** GitHub'da **Actions → Build BPI-F3 OpenWrt → Run workflow** düğmesiyle dilediğiniz zaman başlatabilirsiniz.
* **Router'a güvenli yükleme:**
  ```sh
  scp openwrt-spacemit-k1-generic-erofs-emmc.img.gz root@192.168.10.1:/tmp/
  ssh root@192.168.10.1 "sysupgrade -T /tmp/openwrt-spacemit-k1-generic-erofs-emmc.img.gz"
  ssh root@192.168.10.1 "sysupgrade /tmp/openwrt-spacemit-k1-generic-erofs-emmc.img.gz"
  ```
  > **Önemli:** `/opt` (`mmcblk0p5` — AdGuard Home) bölümünü ve router ayarlarını korumak için `sysupgrade` sırasında **asla `-p` veya `-n` kullanmayın.**
