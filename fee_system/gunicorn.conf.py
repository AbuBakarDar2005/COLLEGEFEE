"""
Production Gunicorn Configuration for Govt. Islamia Graduate College Fee System.
Optimized for multi-core container deployments with gthread workers.
"""
import multiprocessing
import os

bind = os.environ.get('GUNICORN_BIND', '0.0.0.0:8000')

# Number of workers: (2 * CPUs) + 1, capped at sensible bounds
default_workers = max(2, (multiprocessing.cpu_count() * 2) + 1)
workers = int(os.environ.get('GUNICORN_WORKERS', min(4, default_workers)))

# Multi-threaded worker class for concurrent I/O (ReportLab PDF generation, Excel, DB queries)
worker_class = 'gthread'
threads = int(os.environ.get('GUNICORN_THREADS', 2))

# Worker lifecycle to prevent memory fragmentation
max_requests = int(os.environ.get('GUNICORN_MAX_REQUESTS', 1000))
max_requests_jitter = int(os.environ.get('GUNICORN_MAX_REQUESTS_JITTER', 50))

# Timeouts (ReportLab batch PDFs may take a few seconds)
timeout = int(os.environ.get('GUNICORN_TIMEOUT', 120))
keepalive = int(os.environ.get('GUNICORN_KEEPALIVE', 5))

# Logging to stdout / stderr
accesslog = '-'
errorlog = '-'
loglevel = os.environ.get('GUNICORN_LOG_LEVEL', 'info')
access_log_format = '%(h)s %(l)s %(u)s %(t)s "%(r)s" %(s)s %(b)s (%(D)s µs)'

# Process naming
proc_name = 'gigccl_fee_system'
