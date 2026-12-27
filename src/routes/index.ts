import { Router } from 'express';
import healthRoutes from './health.routes';

const router = Router();

// Register routes
router.use('/health', healthRoutes);

export default router;
