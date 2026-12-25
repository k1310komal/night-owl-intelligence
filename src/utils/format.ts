import analyticsRaw from '../data/zipptoAnalytics.json';
import manifestRaw from '../data/downloadManifest.json';

export type ZipptoAnalytics = typeof analyticsRaw;
export type DownloadItem = (typeof manifestRaw)[number];

export const analyticsData: ZipptoAnalytics = analyticsRaw;
export const downloadManifest: DownloadItem[] = manifestRaw;

export function formatINR(value: number, compact = false): string {
  const sign = value < 0 ? '-' : '';
  const abs = Math.abs(value);
  if (compact) {
    if (abs >= 1e7) return `${sign}₹${(abs / 1e7).toFixed(2)} Cr`;
    if (abs >= 1e5) return `${sign}₹${(abs / 1e5).toFixed(2)} L`;
    if (abs >= 1e3) return `${sign}₹${(abs / 1e3).toFixed(1)} K`;
  }
  return `${sign}₹${abs.toLocaleString('en-IN', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

export function formatINRInt(value: number): string {
  const sign = value < 0 ? '-' : '';
  return `${sign}₹${Math.abs(Math.round(value)).toLocaleString('en-IN')}`;
}

export function formatCount(value: number): string {
  return value.toLocaleString('en-IN');
}

export function formatBytes(bytes: number): string {
  if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  return `${(bytes / 1024).toFixed(0)} KB`;
}
