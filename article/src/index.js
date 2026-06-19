const express = require('express');
const dotenv = require('dotenv');
const db = require('./config/database');
const articleRoutes = require('./routes/articleRoutes');
const { connectRabbitMQ } = require('./config/rabbitmq');
const swaggerUi = require('swagger-ui-express');
const YAML = require('yamljs');

dotenv.config();

const app = express();
const port = process.env.PORT || 3000;

app.use(express.json());
app.use(express.urlencoded({ extended: true }));

app.use('/api/articles', articleRoutes);

const swaggerDocument = YAML.load('./src/docs/swagger.yaml');
app.use('/api-docs', swaggerUi.serve, swaggerUi.setup(swaggerDocument));

app.get('/health', async (req, res) => {
  try {
    const dbResult = await db.query('SELECT NOW()');
    res.status(200).json({
      status: 'success',
      message: 'Article Service is running',
      db_time: dbResult.rows[0].now,
      timestamp: new Date().toISOString()
    });
  } catch (error) {
    res.status(500).json({
      status: 'error',
      message: 'Database connection failed',
      error: error.message
    });
  }
});

app.listen(port, async () => {
  console.log(`Article Service listening on port ${port}`);
  
  try {
    await db.query('SELECT 1');
    console.log('Database terhubung dengan sukses via Connection Pool!');
    await connectRabbitMQ();
  } catch (error) {
    console.error('Gagal terhubung ke Database:', error.message);
  }
});
