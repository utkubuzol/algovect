# Deploy rehberi

Üç parça var: Supabase (hazır), API + worker (DigitalOcean App Platform),
dashboard (Vercel). Gizli anahtarların hiçbiri repoda değil; hepsini aşağıdaki
ekranlarda kendin girersin.

## 0. Supabase (hazır)

Proje: `alpaca-options-saas` (ref `vcfveqjvsuhgfgtkpkhw`). `supabase/migrations/`
altındaki 0001-0004 uygulanmış durumda.

Panelden yapılacaklar:
- **Project Settings > API**: `service_role` anahtarını kopyala (DigitalOcean'a girilecek).
- **Authentication > Providers > Email**: beta için "Confirm email" açık kalabilir.
- **Authentication > Settings**: "Leaked password protection"ı aç (güvenlik uyarısı bu).
- **Authentication > URL Configuration**: Site URL'e Vercel adresini ekle.

## 1. DigitalOcean: API + worker

1. https://cloud.digitalocean.com/apps > **Create App** > GitHub > `utkubuzol/algovect`, branch `main`.
2. "Edit App Spec" ekranında `.do/app.yaml` içeriğini yapıştır (ya da `doctl apps create --spec .do/app.yaml`).
3. **Settings > App-Level Environment Variables** ekranında şunları gir, "Encrypt" işaretli:
   - `SUPABASE_SERVICE_ROLE_KEY`
   - `APP_SECRET_KEY`: kendi bilgisayarında üret:
     `python -c "from cryptography.fernet import Fernet;print(Fernet.generate_key().decode())"`
     (Eski alpaca-options-agent'ta şifrelenmiş kullanıcı anahtarları varsa, aynı anahtarı kullan.)
   - `TELEGRAM_BOT_TOKEN` (yeni / rotate edilmiş bot token)
   - `SUPABASE_JWT_SECRET` yalnızca proje eski HS256 anahtarını kullanıyorsa; boş kalabilir.
4. Deploy bitince `https://<app>.ondigitalocean.app/health` → `{"ok": true, "service": "algovect-api"}`.
5. Worker sayısı 1 kalmalı (scheduler iki kopya çalışırsa aynı stratejiyi iki kez çalıştırır).

Boyut: iki adet `apps-s-1vcpu-1gb` (pandas/scipy için 0.5 GB dar kalabilir). Güncel fiyatı DigitalOcean ekranında görürsün.

## 2. Vercel: dashboard

1. https://vercel.com/new > `utkubuzol/algovect` import.
2. **Root Directory**: `apps/web` (framework otomatik Next.js).
3. **Environment Variables** (hepsi tarayıcıya açık değerler, gizli değil):
   - `NEXT_PUBLIC_SUPABASE_URL` = `https://vcfveqjvsuhgfgtkpkhw.supabase.co`
   - `NEXT_PUBLIC_SUPABASE_ANON_KEY` = `sb_publishable_yRGHWe-u1-OOC9TWWS94QQ_4ejnWKgy`
   - `NEXT_PUBLIC_API_URL` = DigitalOcean adresi (`https://<app>.ondigitalocean.app`)
4. Deploy.

## 3. CORS ve domain

- DigitalOcean'da `FRONTEND_ORIGINS` değerine Vercel adresini (ve sonra `https://algovect.com`) ekle.
  `*.vercel.app` önizleme adresleri zaten izinli.
- algovect.com'u Vercel'e bağlamak için: Vercel > Project > Settings > Domains.

## 4. Duman testi

1. Siteye kaydol, **Settings**'te Alpaca **paper** anahtarlarını gir, "Test connection".
2. `GET /api/risk` → varsayılan limitler ve `kill_switch: false`.
3. Bir paper strateji aç; ertesi gün `GET /api/risk/reconciliations` ilk mutabakat satırını göstermeli.

## Notlar

- Canlı hesap yok: Alpaca adaptörü ve router `paper=False`'u reddeder.
- Mutabakat, hesabın yalnızca Algovect router'ı üzerinden işlem yaptığını varsayar.
  Elle açılan veya eski opsiyon ajanının açtığı pozisyonlar "mismatch" olarak görünür; bu bilinçli.
