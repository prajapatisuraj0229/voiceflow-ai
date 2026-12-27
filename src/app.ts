import express, { Request, Response, NextFunction } from 'express';
import cors from 'cors';
import { config } from './config';
import { logger } from './utils/logger';
import { requestLogger } from './middleware/logging.middleware';
import { errorHandler } from './middleware/error.middleware';
import router from './routes';
import { prisma } from './database/prisma';
import { NotFoundError } from './utils/errors';

const app = express();

// 1. Request logging middleware using Pino
app.use(requestLogger);

// 2. Global CORS setup
app.use(cors());

// 3. Body parsers
app.use(express.json());
app.use(express.urlencoded({ extended: true }));

// 4. Application Routes
app.use('/', router);

// 5. Catch-all route for unregistered resources (404)
app.use((_req: Request, _res: Response, next: NextFunction) => {
  next(new NotFoundError('The requested route does not exist.'));
});

// 6. Global Error Handler Middleware
app.use(errorHandler);

// Start the server
const server = app.listen(config.PORT, () => {
  logger.info(
    { port: config.PORT, env: config.NODE_ENV },
    '🚀 IVR calling prototype server started successfully'
  );
});

// Graceful Shutdown hooks
const gracefulShutdown = async (signal: string) => {
  logger.info({ signal }, `Received shutdown signal. Commencing graceful termination...`);

  // Close HTTP server to stop receiving new requests
  server.close(async () => {
    logger.info('HTTP server closed.');

    // Disconnect Prisma client connection cleanly
    try {
      await prisma.$disconnect();
      logger.info('Database client disconnected cleanly.');
      process.exit(0);
    } catch (error) {
      logger.error({ error }, 'Failed to disconnect database client');
      process.exit(1);
    }
  });

  // Force close after 10 seconds
  setTimeout(() => {
    logger.error('Graceful shutdown timed out. Force exiting...');
    process.exit(1);
  }, 10000);
};

process.on('SIGTERM', () => gracefulShutdown('SIGTERM'));
process.on('SIGINT', () => gracefulShutdown('SIGINT'));

export default app;
