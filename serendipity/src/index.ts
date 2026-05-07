// ============================================================
// Serendipity Server — Entry Point
// ============================================================
// "The engineering that makes two lives intersect."

import express from 'express';
import cors from 'cors';
import cookieParser from 'cookie-parser';
import path from 'path';
import { config } from './config/env';
import { errorHandler } from './middleware/error.middleware';

// Routes
import authRoutes from './routes/auth.routes';
import roomRoutes from './routes/room.routes';
import uploadRoutes from './routes/upload.routes';
import crossingRoutes from './routes/crossing.routes';
import healthRoutes from './routes/health.routes';

const app = express();

// --- Middleware ---
app.use(cors({
  origin: config.frontendUrl,
  credentials: true,
}));
app.use(express.json({ limit: '1mb' }));
app.use(express.urlencoded({ extended: true }));
app.use(cookieParser());

// --- Static Frontend ---
// Serve the test frontend from /frontend
app.use(express.static(path.join(__dirname, '..', 'frontend')));

// --- API Routes ---
app.use('/auth', authRoutes);
app.use('/rooms', roomRoutes);
app.use('/upload', uploadRoutes);
app.use('/crossings', crossingRoutes);
app.use('/health', healthRoutes);

// --- Root redirect to frontend ---
app.get('/', (req, res, next) => {
  // If this is an API call or token callback, let it through
  if (req.query.token) {
    // Serve the frontend index.html for token pickup
    res.sendFile(path.join(__dirname, '..', 'frontend', 'index.html'));
  } else {
    next();
  }
});

// --- Error Handler (must be last) ---
app.use(errorHandler);

// --- Start Server ---
app.listen(config.port, () => {
  console.log('');
  console.log('  ╔═══════════════════════════════════════════╗');
  console.log('  ║                                           ║');
  console.log('  ║   ✨ Serendipity Backend v1.0             ║');
  console.log('  ║   "The engineering that makes two         ║');
  console.log('  ║    lives intersect."                       ║');
  console.log('  ║                                           ║');
  console.log(`  ║   🌐 http://localhost:${config.port}               ║`);
  console.log(`  ║   📊 /health                              ║`);
  console.log(`  ║   🔐 /auth/google                         ║`);
  console.log('  ║                                           ║');
  console.log(`  ║   ENV: ${config.isDev ? 'development' : 'production'}                      ║`);
  console.log(`  ║   Redis: ${config.hasRedis ? '✅ connected' : '❌ sync mode'}                  ║`);
  console.log(`  ║   Mapbox: ${config.hasMapbox ? '✅ enabled' : '❌ disabled'}                  ║`);
  console.log('  ║                                           ║');
  console.log('  ╚═══════════════════════════════════════════╝');
  console.log('');
});

export default app;
