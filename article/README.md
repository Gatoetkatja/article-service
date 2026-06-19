# Article Service (Backend Core)

Service ini bertanggung jawab untuk menerima artikel baru, menyimpannya ke database PostgreSQL, dan mempublikasikan payload ke RabbitMQ (Fanout Exchange).

## Stack Teknologi
- Node.js & Express
- PostgreSQL (Connection Pooling)
- RabbitMQ (amqplib)
- Swagger UI

## Prasyarat
- Node.js v18+
- PostgreSQL
- RabbitMQ

## Cara Menjalankan (Lokal tanpa Docker)
1. Salin `.env.example` ke `.env` dan sesuaikan nilainya.
2. Jalankan migrasi database (jalankan `init.sql`).
3. Instal dependencies: `npm install`.
4. Jalankan aplikasi: `npm run dev`.

## Dokumentasi API
Setelah aplikasi berjalan, dokumentasi lengkap OpenAPI/Swagger dapat diakses melalui browser di:
`http://localhost:3000/api-docs`
