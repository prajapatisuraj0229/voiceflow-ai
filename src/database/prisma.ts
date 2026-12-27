import { PrismaClient, Prisma } from '@prisma/client';
import { logger } from '../utils/logger';

// Prevent multiple instances of Prisma Client in development (due to hot reloading)
const globalForPrisma = globalThis as unknown as { prisma: any };

export const prisma =
  globalForPrisma.prisma ||
  new PrismaClient<Prisma.PrismaClientOptions, 'query' | 'info' | 'warn' | 'error'>({
    log: [
      { emit: 'event', level: 'query' },
      { emit: 'event', level: 'info' },
      { emit: 'event', level: 'warn' },
      { emit: 'event', level: 'error' },
    ],
  });

if (process.env.NODE_ENV !== 'production') globalForPrisma.prisma = prisma;

// Bind Prisma events to the application Pino logger
prisma.$on('query', (e: Prisma.QueryEvent) => {
  logger.debug({ query: e.query, params: e.params, duration: `${e.duration}ms` }, 'Database query executed');
});

prisma.$on('info', (e: Prisma.LogEvent) => {
  logger.info(e.message);
});

prisma.$on('warn', (e: Prisma.LogEvent) => {
  logger.warn(e.message);
});

prisma.$on('error', (e: Prisma.LogEvent) => {
  logger.error(e.message);
});


