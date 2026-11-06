/**
 * Global Configuration for VedaRAG Frontend
 *
 * Centralized place for backend API server configuration.
 * You can change the IP/host in only ONE place:
 *
 * 1. Through Environment Variables (recommended for dev & deployment):
 *    Set `VITE_API_BASE_URL` or `VITE_API_HOST` in `frontend/.env`.
 *
 * 2. Or directly in this file:
 *    Update `DEFAULT_API_HOST` or `DEFAULT_API_PORT` below.
 */

export const DEFAULT_API_HOST =
  import.meta.env.VITE_API_HOST || '10.29.192.128';

export const DEFAULT_API_PORT =
  import.meta.env.VITE_API_PORT || '8000';

export const DEFAULT_API_BASE_URL: string =
  import.meta.env.VITE_API_BASE_URL || `http://${DEFAULT_API_HOST}:${DEFAULT_API_PORT}`;
