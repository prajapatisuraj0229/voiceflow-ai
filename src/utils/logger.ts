import pino from 'pino';
import { config } from '../config';

export const logger = pino({
  level: config.NODE_ENV === 'development' ? 'debug' : 'info',
  redact: ['req.headers.authorization', 'req.headers.cookie'],
  timestamp: pino.stdTimeFunctions.isoTime,
});
