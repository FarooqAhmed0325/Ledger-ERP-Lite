import os
bind = '0.0.0.0:8000'
workers = int(os.getenv('WEB_CONCURRENCY', '3'))
worker_class = 'gthread'
threads = 2
timeout = 60
graceful_timeout = 30
max_requests = 1000
max_requests_jitter = 100
accesslog = '-'
errorlog = '-'
forwarded_allow_ips = ''
