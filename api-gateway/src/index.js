const express = require('express');
const { createProxyMiddleware } = require('http-proxy-middleware');
const cors = require('cors');
const dotenv = require('dotenv');

dotenv.config();

const app = express();
const port = process.env.PORT || 8080;

app.use(cors());

app.use('/api/articles', createProxyMiddleware({
  target: process.env.ARTICLE_SERVICE_URL,
  changeOrigin: true,
  pathRewrite: (path, req) => req.originalUrl,
}));

app.get('/health', (req, res) => {
  res.status(200).json({
    service: 'API Gateway',
    status: 'Up',
    uptime: process.uptime()
  });
});

app.use((req, res) => {
  res.status(404).json({
    status: 'error',
    message: 'Route tidak ditemukan di API Gateway'
  });
});

app.listen(port, () => {
  console.log(`API Gateway berjalan di port ${port}`);
});
