/Convert BCD timestamp to microseconds since epoch/,/return None/ {
  /Convert BCD timestamp to microseconds since epoch/c\
                # Convert BCD timestamp to microseconds since midnight\
                # PCO provides 'second' as FLOAT with microsecond precision (e.g., 46.247640)\
                # CRITICAL FIX: Direct conversion to avoid datetime float rounding errors
  /try:/,/return timestamp_us/ {
    /import datetime/d
    /year = timestamp_bcd.get/d
    /month = timestamp_bcd.get/d
    /day = timestamp_bcd.get/d
    /Split into integer seconds/d
    /second_int = int/d
    /microsecond = int/d
    /Create datetime object/d
    /dt = datetime.datetime/d
    /Convert to microseconds since epoch/d
    /timestamp_us = int\(dt.timestamp/d
    /return timestamp_us/{
      i\
\
                    # Convert to total microseconds since midnight\
                    # PRODUCTION-QUALITY: Direct conversion, NO datetime intermediate step\
                    timestamp_us = (\
                        hour * 3600 * 1_000_000 +           # hours to microseconds\
                        minute * 60 * 1_000_000 +           # minutes to microseconds\
                        int(second_float * 1_000_000)       # seconds (with fraction) to microseconds\
                    )\
\
                    return timestamp_us
      d
    }
  }
  /logger.error.*Error converting PCO timestamp/a\
                    logger.error(f"BCD content: {timestamp_bcd}")
}
