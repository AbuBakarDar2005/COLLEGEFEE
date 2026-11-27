#!/usr/bin/env python
"""
Vercel build script — collects static files into the staticfiles_build directory.
Run automatically by Vercel during deployment.
"""
import os
import subprocess

def handler():
    """Run Django management commands for Vercel build."""
    subprocess.run(
        ["python", "manage.py", "collectstatic", "--noinput"],
        check=True
    )
    subprocess.run(
        ["python", "manage.py", "migrate", "--noinput"],
        check=True
    )

if __name__ == "__main__":
    handler()
