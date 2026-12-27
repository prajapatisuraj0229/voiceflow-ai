import { prisma } from '../database/prisma';
import { logger } from '../utils/logger';

export class HealthService {
  /**
   * Checks database connectivity by executing a simple raw query.
   * Returns true if successful, false otherwise.
   */
  public async checkDatabaseConnection(): Promise<boolean> {
    try {
      // Execute a basic query to verify the PostgreSQL connection is active
      await prisma.$queryRaw`SELECT 1`;
      return true;
    } catch (error) {
      logger.error({ error }, 'Database health check failed');
      return false;
    }
  }
}
