const express = require('express');
const router = express.Router();
const db = require('../config/database');
const { publishArticleEvent } = require('../config/rabbitmq');
const { validateArticleMessage } = require('../contracts/validator');

router.post('/', async (req, res) => {
  const { sender_id, receiver_id, content } = req.body;

  if (!sender_id || !receiver_id || !content) {
    return res.status(400).json({
      status: 'error',
      message: 'sender_id, receiver_id, dan content wajib diisi'
    });
  }

  try {
    // 1. Simpan ke Database
    const insertQuery = `
      INSERT INTO articles (sender_id, receiver_id, content) 
      VALUES ($1, $2, $3) 
      RETURNING id, sender_id, receiver_id, status, created_at;
    `;
    const result = await db.query(insertQuery, [sender_id, receiver_id, content]);
    const newArticle = result.rows[0];

    // 2. Susun Payload Message sesuai Kontrak JSON
    const messagePayload = {
      article_id: newArticle.id,
      sender_id: newArticle.sender_id,
      receiver_id: newArticle.receiver_id,
      created_at: newArticle.created_at.toISOString() // Pastikan format ISO 8601
    };

    // 3. Validasi Kontrak (Akan melempar error jika ada tipe data yang salah)
    validateArticleMessage(messagePayload);

    // 4. Publikasikan ke RabbitMQ
    await publishArticleEvent(messagePayload);

    // 5. Kembalikan Respons ke User
    res.status(201).json({
      status: 'success',
      message: 'Artikel berhasil disimpan dan event diterbitkan',
      data: newArticle
    });

  } catch (error) {
    console.error('Terjadi kesalahan pada proses POST artikel:', error);
    res.status(500).json({
      status: 'error',
      message: error.message || 'Terjadi kesalahan pada server'
    });
  }
});

module.exports = router;
