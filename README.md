Proyek microservices ini dikembangkan dengan arsitektur Event-Driven menggunakan RabbitMQ.

## Struktur Direktori
- `/api-gateway`: Pintu masuk tunggal (Reverse Proxy).
- `/article-service`: Backend Core Service & Database Publisher.
- *(Service lain akan menyusul)*

## Aturan Tim
1. Tidak ada commit langsung ke `main` atau `develop`.
2. Semua pekerjaan harus dilakukan di branch `feature/nama-fitur`.
3. Gunakan Pull Request (PR) untuk merge ke `develop`.
