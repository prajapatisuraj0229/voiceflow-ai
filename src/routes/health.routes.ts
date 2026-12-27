import { Router } from 'express';
import { HealthController } from '../controllers/health.controller';

const router = Router();
const healthController = new HealthController();

// GET /health
router.get('/', healthController.checkHealth);

export default router;
