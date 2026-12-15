"""Shared paths for the offline (read-only) ALS package tools.

ALS_SOURCE  pinned ALS-Refactored checkout (read-only), default D:/ALSRecon/source/ALS-Refactored
ALSR_WORK   where dumps/reports are written,              default D:/ALSRecon/work/offline
"""
import os

SOURCE = os.environ.get('ALS_SOURCE', 'D:/ALSRecon/source/ALS-Refactored')
WORK = os.environ.get('ALSR_WORK', 'D:/ALSRecon/work/offline')
DUMP = os.path.join(WORK, 'dump')
REPORTS = os.path.join(WORK, 'reports')
os.makedirs(DUMP, exist_ok=True)
os.makedirs(os.path.join(REPORTS, 'abp'), exist_ok=True)
