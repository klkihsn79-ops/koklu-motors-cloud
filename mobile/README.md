# Köklü Motors Mobile

Android ve iOS için React Native + Expo mobil uygulama alanı.

## İlkeler
- Mevcut FastAPI servisi ve Supabase veritabanı ortak veri kaynağıdır.
- Mobil uygulama ayrı `mobile/` klasöründe geliştirilir; mevcut web paneli ve Render giriş noktası değiştirilmez.
- Kimlik doğrulama mevcut `POST /api/login` uç noktasını kullanır.
- JWT cihazda yalnızca güvenli depolamada tutulmalıdır (Expo SecureStore); AsyncStorage veya düz metin dosyası kullanılmamalıdır.
- Yönetici/ortak yetkileri sunucu tarafında uygulanır; mobil arayüz tek başına güvenlik sınırı değildir.
- Alış fiyatı, masraf, ortak cari ve diğer finansal bilgiler public API'ye veya yetkisiz kullanıcıya açılmaz.

## Mevcut API keşfi
İlk doğrulanan uç noktalar:
- `POST /api/login`: kullanıcı adı/şifre ile JWT ve kullanıcı rolü döndürür.
- `GET /api/me`: Bearer token ile oturum kullanıcısını döndürür.
- `GET /api/dashboard`: yönetim özeti.
- `GET /api/vehicles`: oturum açmış kullanıcı için araç listesi.
- `GET /api/vehicles/{vehicle_id}`: araç ve masrafları.
- `POST /api/vehicles`: yönetici araç kaydı.
- `GET/PUT /api/vehicles/{vehicle_id}/profile`: ekspertiz/araç profili.
- `GET /api/public/vehicles`: yalnızca yayınlanmış stok ilanları; mobil yönetim ekranında kullanılmamalıdır.

API kapsamı modül modül doğrulanacak. Eksik uç noktalar mevcut web panelinin davranışı ve veritabanı şeması incelenmeden varsayılmayacak.

## Başlatma
Expo projesi, geliştirme makinesinde güncel Expo SDK ile TypeScript şablonundan oluşturulacaktır:
`npx create-expo-app@latest . --template blank-typescript`

Ardından `expo-secure-store` eklenir. Uygulama API adresi `EXPO_PUBLIC_API_BASE_URL` üzerinden yapılandırılır.
