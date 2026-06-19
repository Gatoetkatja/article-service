const amqp = require('amqplib');
const dotenv = require('dotenv');

dotenv.config();

let channel = null;
const EXCHANGE_NAME = 'article_events_exchange';
const EXCHANGE_TYPE = 'fanout';

async function connectRabbitMQ() {
  try {
    const connection = await amqp.connect(process.env.RABBITMQ_URL);
    channel = await connection.createChannel();
    
    // Memastikan Exchange tersedia. { durable: true } agar konfigurasi tidak hilang saat restart
    await channel.assertExchange(EXCHANGE_NAME, EXCHANGE_TYPE, { durable: true });
    
    console.log(`Terhubung ke RabbitMQ dan Exchange '${EXCHANGE_NAME}' siap!`);
  } catch (error) {
    console.error('Gagal terhubung ke RabbitMQ:', error.message);
    process.exit(1); // Matikan aplikasi jika RabbitMQ gagal terhubung
  }
}

async function publishArticleEvent(payload) {
  if (!channel) {
    throw new Error('Channel RabbitMQ belum siap');
  }
  
  // Parameter ke-2 kosong ('') karena Fanout tidak butuh routing key spesifik
  channel.publish(EXCHANGE_NAME, '', Buffer.from(JSON.stringify(payload)));
  console.log(`Pesan diterbitkan ke Exchange ${EXCHANGE_NAME}:`, payload);
}

module.exports = { connectRabbitMQ, publishArticleEvent };
