const fs = require('fs');
const path = require('path');

function validateArticleMessage(payload) {
  const schemaPath = path.join(__dirname, 'article-submitted.json');
  const schemaRaw = fs.readFileSync(schemaPath, 'utf8');
  const schema = JSON.parse(schemaRaw);

  for (const key of schema.required) {
    if (!(key in payload)) {
      throw new Error(`Validasi Gagal: Atribut wajib '${key}' tidak ditemukan dalam payload.`);
    }
  }

  if (typeof payload.article_id !== 'integer' && typeof payload.article_id !== 'number') {
    throw new Error("Validasi Gagal: 'article_id' harus berjenis angka/integer.");
  }

  if (typeof payload.sender_id !== 'integer' && typeof payload.sender_id !== 'number') {
    throw new Error("Validasi Gagal: 'sender_id' harus berjenis angka/integer.");
  }

  if (typeof payload.receiver_id !== 'integer' && typeof payload.receiver_id !== 'number') {
    throw new Error("Validasi Gagal: 'receiver_id' harus berjenis angka/integer.");
  }

  if (typeof payload.created_at !== 'string' || isNaN(Date.parse(payload.created_at))) {
    throw new Error("Validasi Gagal: 'created_at' harus berupa string format ISO date-time yang valid.");
  }

  return true;
}

module.exports = { validateArticleMessage };
