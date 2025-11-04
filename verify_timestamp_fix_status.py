#!/usr/bin/env python3
"""
TIMESTAMP FIX VERIFICATION SCRIPT

This script checks whether the timestamp fixes have been applied to the code.

USAGE:
    python verify_timestamp_fix_status.py
"""

import os
import sys

MANAGER_FILE = r"C:\Program Files\Kim-Neuroscience-Lab\KimLabISI\apps\backend\src\camera\manager.py"

# Patterns to check for
CHECKS = [
    {
        "name": "Duplicate timestamp check in interval tracking",
        "pattern": "capture_timestamp != prev_hw_timestamp_us",
        "line_approx": 1519,
        "critical": True,
        "description": "This prevents 0.00ms interval errors from duplicate timestamps"
    },
    {
        "name": "Latest frame from ring buffer (image_index=-1)",
        "pattern": "image(image_index=-1)",
        "line_approx": 642,
        "critical": True,
        "description": "This ensures we get the newest frame, not the oldest"
    },
    {
        "name": "Direct BCD to microseconds conversion",
        "pattern": "int(second_float * 1_000_000)",
        "line_approx": 725,
        "critical": True,
        "description": "This preserves microsecond precision in timestamps"
    },
    {
        "name": "Diagnostic logging in interval tracking",
        "pattern": "TIMESTAMP_INTERVAL",
        "line_approx": 1520,
        "critical": False,
        "description": "This helps diagnose timestamp issues"
    },
    {
        "name": "Duplicate timestamp warning logging",
        "pattern": "DUPLICATE_TIMESTAMP detected",
        "line_approx": 1530,
        "critical": False,
        "description": "This logs when duplicate timestamps are skipped"
    },
]


def main():
    print("=" * 80)
    print("TIMESTAMP FIX VERIFICATION")
    print("=" * 80)
    print()

    # Check if file exists
    if not os.path.exists(MANAGER_FILE):
        print(f"ERROR: File not found: {MANAGER_FILE}")
        return 1

    # Read file
    with open(MANAGER_FILE, 'r', encoding='utf-8') as f:
        lines = f.readlines()
        content = ''.join(lines)

    # Check each pattern
    all_critical_present = True
    print("Checking for required fixes:")
    print()

    for check in CHECKS:
        is_present = check["pattern"] in content
        status = "[PASS]" if is_present else "[FAIL]"
        criticality = "CRITICAL" if check["critical"] else "OPTIONAL"

        print(f"{status} {criticality}: {check['name']}")
        print(f"    Pattern: {check['pattern']}")
        print(f"    Expected near line: {check['line_approx']}")
        print(f"    Purpose: {check['description']}")

        if is_present:
            # Find line number
            for i, line in enumerate(lines, 1):
                if check["pattern"] in line:
                    print(f"    Found at line: {i}")
                    break
        else:
            print(f"    Status: NOT FOUND")
            if check["critical"]:
                all_critical_present = False

        print()

    # Summary
    print("=" * 80)
    print("SUMMARY")
    print("=" * 80)
    print()

    if all_critical_present:
        print("[PASS] ALL CRITICAL FIXES ARE PRESENT")
        print()
        print("The code has the necessary fixes. If you're still seeing errors:")
        print()
        print("1. Make sure the backend application has been RESTARTED")
        print("   (The running process may be using old bytecode)")
        print()
        print("2. Clear Python bytecode cache:")
        print('   cd "C:/Program Files/Kim-Neuroscience-Lab/KimLabISI/apps/backend"')
        print("   find . -name '*.pyc' -delete")
        print("   find . -name '__pycache__' -type d -exec rm -rf {} +")
        print()
        print("3. Check if there are multiple copies of the code running")
        print()
        print("4. If errors persist, the issue may be:")
        print("   - Ring buffer configuration in PCO driver")
        print("   - Camera firmware behavior")
        print("   - Metadata structure different than expected")
        print()
    else:
        print("[FAIL] CRITICAL FIXES ARE MISSING")
        print()
        print("The necessary fixes have NOT been applied to the code.")
        print()
        print("To apply the fixes, run:")
        print("    python apply_timestamp_fix.py")
        print()

    return 0 if all_critical_present else 1


if __name__ == "__main__":
    sys.exit(main())
