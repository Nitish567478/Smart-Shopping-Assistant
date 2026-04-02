const express = require('express');
const axios = require('axios');
const cors = require('cors');

const app = express();
const PORT = 3000;

app.use(express.json());
app.use(cors({
  origin: '*',
  methods: ['GET', 'POST'],
  allowedHeaders: ['Content-Type']
}));

app.get('/', (req, res) => {
  res.json({
    status: 'Node.js Backend Running',
    port: PORT,
    pythonEndpoint: 'http://localhost:8000/chat'
  });
});

app.post('/chat', async (req, res) => {
  try {
    console.log('Received:', req.body.message);

    const response = await axios.post(
      'http://localhost:8000/chat',
      { message: req.body.message },
      { timeout: 15000 }
    );

    res.json({ reply: response.data.reply || 'No reply received from Python backend.' });
  } catch (error) {
    console.error('Python backend error:', error.message);

    if (error.code === 'ECONNREFUSED') {
      return res.json({
        reply: 'Python backend is not running. Start the Python server on port 8000 and try again.'
      });
    }

    if (error.response) {
      return res.json({
        reply:
          error.response.data.reply ||
          error.response.data.detail ||
          'The assistant could not complete that request right now.'
      });
    }

    return res.json({
      reply: 'Service temporarily unavailable. Please check if both backends are running.'
    });
  }
});

app.use((req, res) => {
  res.status(404).json({ reply: 'Endpoint not found. Use POST /chat' });
});

app.listen(PORT, '0.0.0.0', () => {
  console.log(`Node.js Backend running on http://localhost:${PORT}`);
});

