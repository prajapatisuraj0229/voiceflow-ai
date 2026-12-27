import { Request, Response, NextFunction } from 'express';
import { HealthService } from '../services/health.service';
import { AppError } from '../utils/errors';

export class HealthController {
  private healthService: HealthService;

  constructor() {
    this.healthService = new HealthService();
  }

  /**
   * GET /health
   * Returns application status, database connectivity status, and service meta information.
   */
  public checkHealth = async (
    _req: Request,
    res: Response,
    next: NextFunction
  ): Promise<void> => {
    try {
      const isDbConnected = await this.healthService.checkDatabaseConnection();

      if (!isDbConnected) {
        throw new AppError('Database connection unhealthy', 503);
      }

      res.status(200).json({
        status: 'ok',
        service: 'ivr-backend',
        version: '1.0.0',
      });
    } catch (error) {
      next(error);
    }
  };
}
