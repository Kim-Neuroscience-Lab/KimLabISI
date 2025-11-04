#!/usr/bin/env python3
"""Fix PCO BCD timestamp extraction in camera/manager.py"""

import re

# Read the file
with open('src/camera/manager.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Find and replace the timestamp conversion code
old_code = r'''                # Convert BCD timestamp to microseconds since epoch
                # PCO provides: hour, minute, second \(with microsecond fraction\), day, month, year
                try:
                    import datetime
                    year = timestamp_bcd\.get\('year', 2025\)
                    month = timestamp_bcd\.get\('month', 1\)
                    day = timestamp_bcd\.get\('day', 1\)
                    hour = timestamp_bcd\.get\('hour', 0\)
                    minute = timestamp_bcd\.get\('minute', 0\)
                    second_float = timestamp_bcd\.get\('second', 0\.0\)

                    # Split into integer seconds and microseconds
                    second_int = int\(second_float\)
                    microsecond = int\(\(second_float - second_int\) \* 1_000_000\)

                    # Create datetime object
                    dt = datetime\.datetime\(year, month, day, hour, minute, second_int, microsecond\)

                    # Convert to microseconds since epoch
                    timestamp_us = int\(dt\.timestamp\(\) \* 1_000_000\)

                    return timestamp_us

                except Exception as e:
                    logger\.error\(f"Error converting PCO timestamp BCD to microseconds: \{e\}"\)
                    return None'''

new_code = '''                # Convert BCD timestamp to microseconds since midnight
                # PCO provides 'second' as FLOAT with microsecond precision (e.g., 46.247640)
                # CRITICAL FIX: Direct conversion to avoid datetime float rounding errors
                try:
                    hour = timestamp_bcd.get('hour', 0)
                    minute = timestamp_bcd.get('minute', 0)
                    second_float = timestamp_bcd.get('second', 0.0)

                    # Convert to total microseconds since midnight
                    # PRODUCTION-QUALITY: Direct conversion, NO datetime intermediate step
                    timestamp_us = (
                        hour * 3600 * 1_000_000 +           # hours to microseconds
                        minute * 60 * 1_000_000 +           # minutes to microseconds
                        int(second_float * 1_000_000)       # seconds (with fraction) to microseconds
                    )

                    return timestamp_us

                except Exception as e:
                    logger.error(f"Error converting PCO timestamp BCD to microseconds: {e}")
                    logger.error(f"BCD content: {timestamp_bcd}")
                    return None'''

# Apply the replacement
new_content = re.sub(old_code, new_code, content, flags=re.MULTILINE)

if new_content != content:
    # Write the fixed file
    with open('src/camera/manager.py', 'w', encoding='utf-8') as f:
        f.write(new_content)
    print("[OK] Fixed PCO BCD timestamp extraction")
    print("  - Removed datetime conversion (float rounding bug)")
    print("  - Direct conversion to microseconds since midnight")
    print("  - Added BCD content logging for error cases")
else:
    print("[ERROR] Pattern not found or already fixed")
