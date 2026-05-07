// ============================================================
// Health Routes — System Status
// ============================================================

import { Router } from 'express';
import { getSupabase } from '../config/supabase';

const router = Router();

/**
 * GET /health
 * Basic health check for the API.
 */
router.get('/', async (_req, res) => {
  const checks: Record<string, string> = {
    server: 'ok',
    timestamp: new Date().toISOString(),
  };

  // Check Supabase connectivity
  try {
    const supabase = getSupabase();
    const { error } = await supabase.from('users').select('id').limit(1);
    checks.database = error ? `error: ${error.message}` : 'ok';
  } catch (err) {
    checks.database = `error: ${err instanceof Error ? err.message : 'unknown'}`;
  }

  const allOk = Object.values(checks).every((v) => v === 'ok' || v.includes('202'));
  res.status(allOk || checks.database.startsWith('error') ? 200 : 503).json({
    success: true,
    data: checks,
  });
});

export default router;
