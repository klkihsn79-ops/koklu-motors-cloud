# Köklü Motors Cloud — ilk test paketi

Mobil ve masaüstü tarayıcılar için FastAPI tabanlı başlangıç uygulaması.

## Render ortam değişkenleri
- `DATABASE_URL`: Supabase PostgreSQL bağlantı URI'si (pooler/session bağlantısı, SSL dahil)
- `APP_SECRET`: en az 32 karakterlik rastgele gizli anahtar
- `BOOTSTRAP_ADMIN_PASSWORD`: ilk IHSAN hesabı şifresi
- `BOOTSTRAP_AKAY_PASSWORD`: ilk AKAY hesabı şifresi
- `BOOTSTRAP_ERKAN_PASSWORD`: ilk ERKAN hesabı şifresi

İlk başlangıçta kullanıcılar yalnızca ilgili BOOTSTRAP_* değişkeni doluysa oluşturulur. Var olan kullanıcı şifreleri tekrar yazılmaz. Gizli anahtarları veya veritabanı parolasını GitHub'a yüklemeyin.

## Önemli sınırlar
Bu ilk test paketi giriş, rol temelli yönetici işlem geçmişi, araç/masraf görüntüleme ve masraf ekleme için başlangıçtır. Araç/masraf aktarımı, ortak cari hesaplarının tam muhasebesi, satış işlemleri, ilan fiyatı düzenleme arayüzü, şifre sıfırlama ve otomatik yedekleme henüz tamamlanmamıştır. Yerel SQLite veritabanını bu aşamada buluta otomatik aktarmayın. Önce Supabase tablolarını ve uygulama bağlantısını test edin.

## Çalıştırma
Render, `render.yaml` dosyasını kullanabilir. Supabase projesinde PostgreSQL bağlantı URI'sini alın ve Render Environment bölümüne ekleyin.
