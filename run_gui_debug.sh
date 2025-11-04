#!/bin/bash
# Run GUI with debug logging to pinpoint segfault location

cd /Users/Adam/KimLabISI
.venv/bin/python -m isi.main 2>&1 | tee gui_debug.log
