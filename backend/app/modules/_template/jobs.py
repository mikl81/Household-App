"""ARQ jobs. Key each run by its period (e.g. 'template:2026-W51') so retries are no-ops."""
from arq.cron import CronJob

CRON_JOBS: list[CronJob] = []
JOBS: list = []
