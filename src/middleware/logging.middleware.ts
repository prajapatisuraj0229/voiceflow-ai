import pinoHttp from 'pino-http';
import { logger } from '../utils/logger';

export const requestLogger = pinoHttp({
  logger,
  // Custom serializers to control details written in logs
  serializers: {
    req(req) {
      return {
        id: req.id,
        method: req.method,
        url: req.originalUrl || req.url,
        query: req.query,
      };
    },
    res(res) {
      return {
        statusCode: res.statusCode,
      };
    },
  },
  customSuccessMessage(req, res, responseTime) {
    return `${req.method} ${req.originalUrl || req.url} ${res.statusCode} - completed in ${responseTime}ms`;
  },
  customErrorMessage(req, res, err) {
    return `${req.method} ${req.originalUrl || req.url} ${res.statusCode} - failed: ${err.message}`;
  },
});
